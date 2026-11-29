"""El cargador del catálogo de origen (origen.py): sin publicar, sin existencias, sin costo, sin correos, con fotos.

Solo con el archivo de EJEMPLO inventado (scripts/ejemplo_origen_tommalo.json): el catálogo real no está en el repo.
"""
import io
import json
import os
import tempfile

from PIL import Image

from odoo.addons.dcasa_catalogo.catalogo import xmlid_de
from odoo.addons.dcasa_catalogo.origen import (
    clave_de_categoria,
    convertir_origen,
    limpiar_descripcion,
)
from odoo.tests import TransactionCase, tagged

EJEMPLO = os.path.join(os.path.dirname(__file__), '..', '..', '..', 'scripts', 'ejemplo_origen_tommalo.json')


def _origen():
    with open(EJEMPLO, encoding='utf-8') as archivo:
        return json.load(archivo)


def _jpeg():
    salida = io.BytesIO()
    Image.new('RGB', (40, 40), (200, 200, 205)).save(salida, 'JPEG')
    return salida.getvalue()


@tagged('post_install', '-at_install')
class TestConvertirOrigen(TransactionCase):

    def test_categorias(self):
        for texto, clave in (('Belleza', 'belleza'), ('HOGAR', 'hogar'), (' salud ', 'salud'), ('Otro', 'otro'),
                             ('Belleza/Cabello', 'belleza'), ('', 'otro'), (None, 'otro'), ('Juguetes', 'otro')):
            self.assertEqual(clave_de_categoria(texto), clave, texto)

    def test_descripcion_sin_correos(self):
        html = limpiar_descripcion(_origen()['productos'][0]['descripcion_html'])
        self.assertNotIn('@', html)
        self.assertNotIn('mailto', html)
        self.assertIn('EJEMPLO', html)
        self.assertFalse(limpiar_descripcion(None))
        self.assertFalse(limpiar_descripcion('<p> </p>'))

    def test_conversion_sin_existencias_ni_costo(self):
        catalogo, resumen = convertir_origen(_origen())
        claves = [p['clave'] for p in catalogo['productos']]
        self.assertEqual(claves, ['tommalo-9001', 'tommalo-9002', 'tommalo-9003', 'tommalo-9004', 'tommalo-9006'])
        self.assertEqual(resumen['sin_precio'], ['9005'], 'sin precio no se crea ni se inventa una cifra')
        self.assertEqual(resumen['sin_categoria'], ['9004'])
        self.assertEqual(resumen['correos_quitados'], 1)
        lampara = catalogo['productos'][1]
        self.assertEqual(lampara['atributo'], 'Color')
        self.assertEqual(catalogo['atributos'], {'Color': ['Blanca', 'Negra']})
        self.assertEqual([v['precio'] for v in lampara['variantes']], [30.0, 32.0])
        self.assertEqual(catalogo['productos'][3]['categoria'], 'otro')
        revendedor = {v['codigo']: v['precio_revendedor'] for p in catalogo['productos'] for v in p['variantes']}
        self.assertEqual(revendedor, {'EJ-CREMA': 3.0, 'EJ-LAMPARA-B': 14.5, 'EJ-LAMPARA-N': 15.5,
                                      'EJ-VITAMINAS': None, 'EJ-SIN-CATEGORIA': None, 'EJ-RANGO': 9.5})
        self.assertEqual(resumen['revendedor_sin_valor_unico'], ['9003'], 'un rango 6-9 no se adivina')
        for producto in catalogo['productos']:
            self.assertNotIn('stock_total', producto)
            for variante in producto['variantes']:
                for prohibido in ('existencias', 'costo', 'stock', 'standard_price'):
                    self.assertNotIn(prohibido, variante)

    def test_variable_con_una_sola_variante_es_simple(self):
        catalogo, _ = convertir_origen({'productos': [{
            'producto_id': 1, 'sku': 'EJ-UNO', 'nombre': 'Uno de prueba', 'tipo': 'VARIABLE', 'categoria': 'Hogar',
            'precio_sugerido': 5, 'variantes': [{'sku': 'EJ-UNO', 'atributos': {'Color': 'Azul'}}]}]})
        self.assertNotIn('atributo', catalogo['productos'][0])

    def test_variantes_con_dos_atributos_van_juntas(self):
        catalogo, _ = convertir_origen({'productos': [{
            'producto_id': 2, 'nombre': 'Dos de prueba', 'tipo': 'VARIABLE', 'categoria': 'Hogar', 'precio_sugerido': 5,
            'variantes': [{'sku': 'EJ-D1', 'atributos': {'Color': 'Rojo', 'Talla': 'S'}},
                          {'sku': 'EJ-D2', 'atributos': {'Color': 'Rojo', 'Talla': 'M'}}]}]})
        self.assertEqual(catalogo['atributos'], {'Opción': ['Rojo / S', 'Rojo / M']})

    def test_variantes_repetidas_se_rechazan(self):
        with self.assertRaises(ValueError):
            convertir_origen({'productos': [{
                'producto_id': 3, 'nombre': 'Repetido de prueba', 'tipo': 'VARIABLE', 'categoria': 'Hogar',
                'precio_sugerido': 5,
                'variantes': [{'sku': 'EJ-R1', 'atributos': {'Color': 'Rojo'}},
                              {'sku': 'EJ-R2', 'atributos': {'Color': 'Rojo'}}]}]})

    def test_un_precio_infinito_o_nan_no_es_un_precio(self):
        for texto in ('inf', '-inf', 'nan', 'Infinity', float('inf'), float('nan'), 1e999):
            catalogo, resumen = convertir_origen({'productos': [{
                'producto_id': 5, 'sku': 'EJ-INF', 'nombre': 'Infinito de prueba', 'tipo': 'SIMPLE',
                'categoria': 'Hogar', 'precio_sugerido': texto, 'costo_proveedor': texto, 'variantes': []}]})
            self.assertEqual(catalogo['productos'], [], f'{texto!r}: no se crea un producto con precio inventado')
            self.assertEqual(resumen['sin_precio'], ['5'], repr(texto))

    def test_dos_claves_con_el_mismo_xmlid_se_avisan(self):
        producto = {'nombre': 'Gemelo de prueba', 'tipo': 'SIMPLE', 'categoria': 'Hogar', 'precio_sugerido': 5,
                    'variantes': []}
        catalogo, resumen = convertir_origen({'productos': [
            {**producto, 'producto_id': 'A/1', 'sku': 'EJ-G1'}, {**producto, 'producto_id': 'a-1', 'sku': 'EJ-G2'}]})
        self.assertEqual([p['clave'] for p in catalogo['productos']], ['tommalo-A/1'])
        self.assertEqual(resumen['clave_repetida'], ['a-1 (igual que A/1)'], 'se avisa, no se omite en silencio')


@tagged('post_install', '-at_install')
class TestCargarOrigen(TransactionCase):

    def _cargar(self, carpeta=None):
        from odoo.addons.dcasa_catalogo.origen import cargar_origen
        return cargar_origen(self.env, _origen(), carpeta)

    def _producto(self, clave):
        return self.env.ref(f'dcasa_catalogo.{xmlid_de(clave)}')

    def test_entran_sin_publicar_sin_existencias_y_sin_costo(self):
        resumen = self._cargar()
        self.assertEqual(resumen['creados'], 5)
        for clave in ('tommalo-9001', 'tommalo-9002', 'tommalo-9003', 'tommalo-9004', 'tommalo-9006'):
            producto = self._producto(clave)
            self.assertFalse(producto.is_published, clave)
            self.assertEqual(producto.qty_available, 0, clave)
            self.assertEqual(producto.standard_price, 0, 'el costo queda vacío: ni el costo del proveedor se copia')
        self.assertFalse(self.env['product.product'].with_context(active_test=False).search(
            [('default_code', '=', 'EJ-SIN-PRECIO')]), 'sin precio no se crea')

    def test_los_tres_precios(self):
        self._cargar()
        lampara = self._producto('tommalo-9002').product_variant_ids.sorted('default_code')
        self.assertEqual(lampara.mapped('lst_price'), [30.0, 32.0], 'precio de venta = precio_sugerido')
        self.assertEqual(lampara.mapped('dcasa_precio_revendedor'), [14.5, 15.5], 'revendedores = costo_proveedor')
        self.assertEqual(lampara.mapped('standard_price'), [0.0, 0.0], 'el costo queda vacío: lo llena Gerencia')
        self.assertEqual(self._producto('tommalo-9001').dcasa_precio_revendedor, 3.0)
        self.assertEqual(self._producto('tommalo-9003').dcasa_precio_revendedor, 0.0)
        self.assertEqual(self._producto('tommalo-9006').dcasa_precio_revendedor, 9.5)

    def test_categorias_variantes_y_descripcion(self):
        self._cargar()
        crema = self._producto('tommalo-9001')
        self.assertEqual(crema.categ_id, self.env.ref('dcasa_catalogo.product_category_belleza'))
        self.assertEqual(crema.public_categ_ids, self.env.ref('website_dcasa.public_category_belleza'))
        self.assertEqual(crema.list_price, 12.5)
        self.assertNotIn('@', crema.description_ecommerce)
        self.assertIn('EJEMPLO', crema.description_ecommerce)
        lampara = self._producto('tommalo-9002')
        self.assertEqual(len(lampara.product_variant_ids), 2)
        self.assertEqual(sorted(lampara.product_variant_ids.mapped('default_code')), ['EJ-LAMPARA-B', 'EJ-LAMPARA-N'])
        self.assertEqual(sorted(lampara.product_variant_ids.mapped('lst_price')), [30.0, 32.0])
        self.assertEqual(self._producto('tommalo-9004').categ_id, self.env.ref('dcasa_catalogo.product_category_otro'))

    def test_fotos_de_una_carpeta_sin_publicar(self):
        with tempfile.TemporaryDirectory() as carpeta:
            for nombre in ('ej-crema-1.jpg', 'ej-crema-2.jpg', 'ej-lampara.jpg', 'ej-lampara-negra.jpg'):
                with open(os.path.join(carpeta, nombre), 'wb') as archivo:
                    archivo.write(_jpeg())
            resumen = self._cargar(carpeta)
        self.assertEqual(resumen['fotos_puestas'], 2)
        self.assertEqual(resumen['fotos_pendientes'], ['tommalo-9003: https://ejemplo.test/no-se-descarga.jpg'],
                         'una dirección web no se descarga: queda pendiente')
        crema = self._producto('tommalo-9001')
        self.assertTrue(crema.image_1920)
        self.assertEqual(len(crema.product_template_image_ids), 1)
        negra = self._producto('tommalo-9002').product_variant_ids.filtered(lambda v: v.default_code == 'EJ-LAMPARA-N')
        self.assertTrue(negra.image_variant_1920)
        self.assertFalse(crema.is_published, 'tener foto no publica: se publica desde Odoo')

    def test_una_foto_fuera_de_la_carpeta_no_se_lee(self):
        from odoo.addons.dcasa_catalogo.origen import _bytes_de_foto
        with tempfile.TemporaryDirectory() as carpeta:
            self.assertIsNone(_bytes_de_foto(carpeta, '../../etc/passwd'))
            self.assertIsNone(_bytes_de_foto(carpeta, 'no-existe.jpg'))

    def test_una_foto_con_nombre_raro_queda_pendiente_sin_fallar(self):
        from odoo.addons.dcasa_catalogo.origen import _bytes_de_foto, cargar_origen
        with tempfile.TemporaryDirectory() as carpeta:
            self.assertIsNone(_bytes_de_foto(carpeta, 'ej\x00crema.jpg'))
            self.assertIsNone(_bytes_de_foto(carpeta, 'x' * 5000))
            origen = _origen()
            origen['productos'][0]['imagenes'] = ['ej\x00crema.jpg']
            resumen = cargar_origen(self.env, origen, carpeta)
        self.assertIn('tommalo-9001: ej\x00crema.jpg', resumen['fotos_pendientes'])

    def test_repetir_la_carga_no_duplica(self):
        self._cargar()
        self.assertEqual(self._cargar()['creados'], 0)
