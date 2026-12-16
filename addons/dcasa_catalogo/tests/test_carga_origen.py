"""La carga del catálogo de origen por partes (origen.cargar_parte y models/carga_origen.py).

Solo con el archivo de EJEMPLO inventado (scripts/ejemplo_origen_tommalo.json): el catálogo real no está en el repo.
"""
import io
import json
import os
import shutil
import tempfile
from unittest.mock import patch

from PIL import Image

from odoo.addons.dcasa_catalogo.catalogo import xmlid_de
from odoo.addons.dcasa_catalogo.models import carga_origen
from odoo.addons.dcasa_catalogo.origen import cargar_parte, convertir_origen, nuevo_resumen_de_carga
from odoo.tests import TransactionCase, tagged

EJEMPLO = os.path.join(os.path.dirname(__file__), '..', '..', '..', 'scripts', 'ejemplo_origen_tommalo.json')
FOTOS = ('ej-crema-1.jpg', 'ej-crema-2.jpg', 'ej-lampara.jpg', 'ej-lampara-negra.jpg')


def _origen():
    with open(EJEMPLO, encoding='utf-8') as archivo:
        return json.load(archivo)


def _jpeg(color):
    salida = io.BytesIO()
    Image.new('RGB', (40, 40), color).save(salida, 'JPEG')
    return salida.getvalue()


def _carpeta_con_fotos(carpeta):
    for n, nombre in enumerate(FOTOS):
        with open(os.path.join(carpeta, nombre), 'wb') as archivo:
            archivo.write(_jpeg((200, 40 * n, 205)))


class _Base(TransactionCase):

    def _producto(self, clave):
        return self.env.ref(f'dcasa_catalogo.{xmlid_de(clave)}', raise_if_not_found=False)

    def _fotos(self):
        """``{clave: (tiene principal, fotos de galería)}`` de los productos del ejemplo."""
        return {clave: (bool(p.image_1920), len(p.product_template_image_ids))
                for clave in (f'midapty-900{n}' for n in range(1, 7)) if (p := self._producto(clave))}


@tagged('post_install', '-at_install')
class TestCargarPorPartes(_Base):

    def _cargar_todo(self, carpeta, cuantos=2, publicar=True):
        catalogo, _conversion = convertir_origen(_origen())
        resumen = nuevo_resumen_de_carga()
        desde = 0
        while hechos := cargar_parte(self.env, catalogo, carpeta, resumen, desde, cuantos, publicar=publicar):
            desde += hechos
        return catalogo, resumen

    def test_por_trozos_entra_todo_con_fotos_y_publicado(self):
        with tempfile.TemporaryDirectory() as carpeta:
            _carpeta_con_fotos(carpeta)
            catalogo, resumen = self._cargar_todo(carpeta)
        self.assertEqual(resumen['creados'], len(catalogo['productos']))
        self.assertEqual(resumen['fotos_puestas'], 2)
        self.assertEqual(resumen['fotos_galeria'], 1)
        self.assertEqual(resumen['publicados'], 2, 'se publica el que recibe su foto principal')
        crema, vitaminas = self._producto('midapty-9001'), self._producto('midapty-9003')
        self.assertTrue(crema.is_published)
        self.assertFalse(vitaminas.is_published, 'sin foto no se publica')
        self.assertFalse(crema.product_variant_id.standard_price, 'el costo no se inventa: queda vacío')
        self.assertEqual(crema.product_variant_id.qty_available, 0, 'sin existencias')

    def test_repetir_la_carga_no_duplica_productos_ni_fotos(self):
        with tempfile.TemporaryDirectory() as carpeta:
            _carpeta_con_fotos(carpeta)
            self._cargar_todo(carpeta)
            antes = self._fotos()
            productos = self.env['product.template'].with_context(active_test=False).search_count([])
            _catalogo, resumen = self._cargar_todo(carpeta, cuantos=4)
        self.assertEqual(resumen['creados'], 0)
        self.assertEqual((resumen['fotos_puestas'], resumen['fotos_galeria'], resumen['publicados']), (0, 0, 0))
        self.assertEqual(self._fotos(), antes)
        self.assertEqual(self._fotos()['midapty-9002'], (True, 0),
                         'un producto de una sola foto no recibe esa misma foto otra vez como galería')
        self.assertEqual(self.env['product.template'].with_context(active_test=False).search_count([]), productos)

    def test_un_trozo_fuera_del_catalogo_no_hace_nada(self):
        catalogo, _conversion = convertir_origen(_origen())
        self.assertEqual(cargar_parte(self.env, catalogo, None, nuevo_resumen_de_carga(), 99, 5), 0)


@tagged('post_install', '-at_install')
class TestCargaDesdeLaCarpeta(_Base):
    """La carga dentro del servidor: lee la carpeta que deja el descargador, carga por trozos y la borra al terminar.

    En el servidor la hace un hilo (``_cron_cargar`` lo arranca); aquí se llama a mano y sin confirmar."""

    def setUp(self):
        super().setUp()
        self.carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta, True)
        shutil.copyfile(EJEMPLO, os.path.join(self.carpeta, carga_origen.NOMBRE_JSON))
        _carpeta_con_fotos(self.carpeta)
        entorno = patch.dict(os.environ, {'DCASA_CATALOGO_ORIGEN_DIR': self.carpeta})
        entorno.start()
        self.addCleanup(entorno.stop)
        self.addCleanup(carga_origen._CONVERTIDO.clear)
        carga_origen._CONVERTIDO.clear()
        self.Carga = self.env['dcasa.catalogo.carga.origen']

    def _marcar(self, paquete='a' * 64, pedido='pedido-1'):
        for nombre, valor in (('PAQUETE', paquete), ('PEDIDO', pedido)):
            with open(os.path.join(self.carpeta, nombre), 'w', encoding='utf-8') as archivo:
                archivo.write(valor + '\n')

    def _cargar(self, vueltas=None):
        return self.Carga._cargar_pendiente(confirmar=False, vueltas=vueltas)

    def test_sin_la_marca_del_paquete_no_toca_nada(self):
        self.assertFalse(self.Carga._pendiente())
        self.assertFalse(self._cargar())
        self.assertFalse(self._producto('midapty-9001'))
        self.assertTrue(os.path.isdir(self.carpeta), 'un paquete a medio bajar no se borra ni se carga')

    def test_carga_completa_deja_conteos_y_borra_la_carpeta(self):
        self._marcar()
        with patch.object(carga_origen, 'PRODUCTOS_POR_VUELTA', 2):
            a_medias = self._cargar(vueltas=1)
            self.assertEqual((a_medias['estado'], a_medias['siguiente']), ('en_curso', 2))
            self.assertTrue(self._producto('midapty-9002'))
            self.assertFalse(self._producto('midapty-9003'), 'cada vuelta carga solo su trozo')
            estado = self._cargar()
        self.assertEqual(estado['estado'], 'completo')
        self.assertEqual(estado['siguiente'], estado['total'])
        resumen = estado['resumen']
        self.assertEqual((resumen['creados'], resumen['fotos_puestas'], resumen['fotos_galeria']),
                         (estado['total'], 2, 1))
        self.assertEqual(resumen['publicados'], 2)
        self.assertEqual(resumen['fotos_pendientes'], 1, 'la dirección web del ejemplo no se descarga')
        self.assertFalse(os.path.exists(self.carpeta), 'el paquete (trae precios para revendedores) no se queda')
        self.assertFalse(self.Carga._pendiente())
        guardado = self.env['ir.config_parameter'].sudo().get_param(carga_origen.PARAM_ESTADO)
        for precio in ('14.5', '15.5', '30.0', '32.0'):
            self.assertNotIn(precio, guardado, 'el estado guarda conteos y referencias, nunca precios')

    def test_un_pedido_nuevo_del_mismo_paquete_sigue_donde_quedo(self):
        self._marcar()
        with patch.object(carga_origen, 'PRODUCTOS_POR_VUELTA', 2):
            self._cargar(vueltas=1)
            self._marcar(pedido='pedido-2')
            estado = self._cargar(vueltas=1)
        self.assertEqual((estado['pedido'], estado['siguiente']), ('pedido-2', 4))
        self.assertEqual(estado['resumen']['creados'], 4, 'los conteos se acumulan entre pedidos del mismo paquete')

    def test_un_pedido_terminado_no_se_repite_solo(self):
        self._marcar()
        self._cargar()
        os.makedirs(self.carpeta)
        shutil.copyfile(EJEMPLO, os.path.join(self.carpeta, carga_origen.NOMBRE_JSON))
        self._marcar()
        self.assertFalse(self.Carga._pendiente(), 'el mismo pedido ya terminó: no se vuelve a cargar')
        self._marcar(pedido='pedido-2')
        estado = self._cargar()
        self.assertEqual((estado['estado'], estado['resumen']['creados']), ('completo', 0), 'repetir no duplica')

    def test_un_fallo_se_reintenta_y_al_tercero_se_detiene_con_su_motivo(self):
        self._marcar()
        with patch.object(carga_origen, 'cargar_parte', side_effect=ValueError('archivo dañado')), \
                self.assertLogs(carga_origen._logger):
            self.assertEqual(self._cargar(vueltas=1)['estado'], 'en_curso', 'un fallo suelto se reintenta')
            estado = self._cargar()
        self.assertEqual((estado['estado'], estado['intentos']), ('error', carga_origen.INTENTOS_MAXIMOS))
        self.assertIn('archivo dañado', estado['detalle'])
        self.assertTrue(os.path.isdir(self.carpeta), 'con error el paquete se queda para el reintento')
        self.assertFalse(self._producto('midapty-9001'))
        # Otro pedido lo reintenta desde cero intentos.
        self._marcar(pedido='pedido-2')
        self.assertEqual(self._cargar()['estado'], 'completo')

    def test_un_trozo_que_falla_no_deja_nada_a_medias(self):
        self._marcar()
        real = carga_origen.cargar_parte

        def falla_despues_de_crear(*args, **kwargs):
            real(*args, **kwargs)
            raise ValueError('se cortó')

        with patch.object(carga_origen, 'cargar_parte', side_effect=falla_despues_de_crear), \
                self.assertLogs(carga_origen._logger):
            estado = self._cargar(vueltas=1)
        self.assertEqual(estado.get('siguiente', 0), 0)
        self.assertFalse(self._producto('midapty-9001'), 'el trozo que falló se deshizo entero')

    def test_la_accion_planificada_existe_y_en_una_prueba_no_arranca_hilos(self):
        cron = self.env.ref('dcasa_catalogo.cron_carga_origen')
        self.assertTrue(cron.active)
        self.assertEqual(cron.code, 'model._cron_cargar()')
        self._marcar()
        with patch.object(carga_origen.threading, 'Thread') as hilo:
            self.Carga._cron_cargar()
        hilo.assert_not_called()
        self.assertFalse(self._producto('midapty-9001'))
