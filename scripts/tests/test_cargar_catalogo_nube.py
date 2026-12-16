"""El descargador del catálogo (scripts/cargar_catalogo_nube.py): el paquete, su huella y lo que nunca imprime."""
import importlib.util
import io
import json
import tarfile
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location('cargar_catalogo_nube', RAIZ / 'scripts/cargar_catalogo_nube.py')
nube = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(nube)


def _origen():
    return {
        'proveedor': {'correo': 'alguien@ejemplo.test'},
        'productos': [{
            'producto_id': 1, 'sku': 'A-1', 'nombre': 'Producto inventado', 'tipo': 'SIMPLE', 'categoria': 'Hogar',
            'descripcion_html': '<p>Texto</p>', 'precio_sugerido': 10.0, 'costo_proveedor': 4.0, 'costo_min': 4.0,
            'costo_max': 4.0, 'url_ficha': 'https://ejemplo.test/ficha', 'proveedor': 'ALGUIEN', 'stock_total': 99,
            'imagenes': [{'archivo': 'fotos/a.jpg', 'rol': 'principal', 'orden': 1, 'estado': 'OK', 'url': 'x'},
                         {'archivo': 'fotos/no-esta.jpg', 'rol': 'galeria', 'orden': 2, 'estado': 'OK'},
                         {'archivo': '../fuera.jpg', 'rol': 'galeria', 'orden': 3, 'estado': 'OK'},
                         'https://ejemplo.test/no-se-baja.jpg'],
            'variantes': [{'variante_id': 7, 'sku_variante': 'A-1-R', 'precio_sugerido': 10.0, 'costo_proveedor': 4.0,
                           'atributos': [{'nombre': 'COLOR', 'valor': 'ROJO'}], 'imagen': None, 'stock': 5,
                           'external_id': 'zzz'}],
        }],
    }


class _Carpetas(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)
        self.catalogo = self.raiz / 'catalogo'
        (self.catalogo / 'fotos').mkdir(parents=True)
        (self.catalogo / nube.NOMBRE_JSON).write_text(json.dumps(_origen()), encoding='utf-8')
        (self.catalogo / 'fotos/a.jpg').write_bytes(b'foto-a')
        (self.raiz / 'fuera.jpg').write_bytes(b'no debe viajar')
        self.salida = self.raiz / 'almacen' / nube.NOMBRE_PAQUETE

    def _empaquetar(self):
        with redirect_stdout(io.StringIO()):
            return nube.empaquetar(self.catalogo, self.salida)


class TestEmpaquetar(_Carpetas):

    def test_el_json_viaja_reducido_a_lo_que_la_carga_lee(self):
        reducido = nube.reducir_origen(_origen())
        self.assertEqual(set(reducido), {'productos'})
        producto = reducido['productos'][0]
        self.assertEqual(set(producto), {*nube.CAMPOS_PRODUCTO, 'imagenes', 'variantes'})
        self.assertEqual(set(producto['imagenes'][0]), set(nube.CAMPOS_IMAGEN))
        self.assertNotIn('external_id', producto['variantes'][0])
        texto = json.dumps(reducido)
        for dato in ('alguien@ejemplo.test', 'ficha', 'ALGUIEN', 'stock'):
            self.assertNotIn(dato, texto)

    def test_la_carga_lee_del_json_solo_campos_que_viajan(self):
        """Si origen.py empieza a leer un campo nuevo del JSON, hay que sumarlo a la lista del paquete."""
        import re
        fuente = (RAIZ / 'addons/dcasa_catalogo/origen.py').read_text(encoding='utf-8')
        leidos = set(re.findall(r"\b(?:item|v|variante|unica|fuente|imagen|a)\.get\(\s*['\"](\w+)['\"]", fuente))
        permitidos = {*nube.CAMPOS_PRODUCTO, *nube.CAMPOS_VARIANTE, *nube.CAMPOS_IMAGEN, 'imagenes', 'variantes',
                      'valor', 'archivada', 'codigo', 'foto_origen'}
        self.assertFalse(leidos - permitidos, f'campos que la carga lee y el paquete no lleva: {leidos - permitidos}')

    def test_el_paquete_trae_el_json_y_solo_las_fotos_de_la_carpeta(self):
        hecho = self._empaquetar()
        self.assertEqual((hecho['productos'], hecho['fotos'], hecho['fotos_que_faltan']), (1, 1, 2))
        with tarfile.open(self.salida) as paquete:
            self.assertEqual(sorted(paquete.getnames()), [nube.NOMBRE_JSON, 'fotos/a.jpg'])
        huella = Path(f'{self.salida}.sha256').read_text(encoding='utf-8').strip()
        self.assertEqual(huella, nube.huella_de(self.salida))
        self.assertEqual(huella, hecho['huella'])

    def test_el_mismo_catalogo_da_siempre_la_misma_huella(self):
        primera = self._empaquetar()['huella']
        with redirect_stdout(io.StringIO()):
            segunda = nube.empaquetar(self.catalogo, self.raiz / 'otro-nombre.tar.gz')['huella']
        self.assertEqual(segunda, primera)

    def test_empaquetar_solo_imprime_conteos(self):
        salida = io.StringIO()
        with redirect_stdout(salida):
            self.assertEqual(nube.main(['empaquetar', str(self.catalogo), str(self.salida)], {}), 0)
        self.assertIn('1 productos, 1 fotos', salida.getvalue())
        for dato in ('10.0', '4.0', 'ejemplo.test'):
            self.assertNotIn(dato, salida.getvalue())


class TestPrepararCarpeta(_Carpetas):

    def setUp(self):
        super().setUp()
        self.huella = self._empaquetar()['huella']
        self.fuente = nube.PaqueteLocal(self.salida.parent)
        self.destino = self.raiz / 'data' / 'catalogo_origen'

    def _preparar(self, huella=None):
        with redirect_stdout(io.StringIO()) as salida:
            nube.preparar_carpeta(self.fuente, huella or self.huella, self.destino)
        return salida.getvalue()

    def test_baja_comprueba_y_deja_la_marca_al_final(self):
        self.assertEqual(self.fuente.huella(), self.huella)
        self._preparar()
        self.assertEqual((self.destino / 'PAQUETE').read_text(encoding='utf-8').strip(), self.huella)
        self.assertEqual((self.destino / 'fotos/a.jpg').read_bytes(), b'foto-a')
        self.assertFalse((self.destino / nube.NOMBRE_PAQUETE).exists(), 'el comprimido no se queda en el disco')
        self.assertFalse(self.destino.with_name('catalogo_origen.bajando').exists())

    def test_el_mismo_paquete_no_se_baja_dos_veces(self):
        self._preparar()
        self.salida.unlink()   # si intentara bajarlo otra vez, fallaría
        self.assertIn('no se baja otra vez', self._preparar())

    def test_un_paquete_que_no_coincide_con_su_huella_no_se_usa(self):
        with self.assertRaisesRegex(nube.Aviso, 'no coincide con su huella'):
            self._preparar('0' * 64)
        self.assertFalse(self.destino.exists())

    def test_un_paquete_con_rutas_hacia_afuera_no_se_desempaqueta(self):
        with tarfile.open(self.salida, 'w:gz') as paquete:
            for nombre in (nube.NOMBRE_JSON, '../../escapa.txt'):
                info = tarfile.TarInfo(nombre)
                info.size = 2
                paquete.addfile(info, io.BytesIO(b'{}'))
        with self.assertRaises(tarfile.TarError):
            self._preparar(nube.huella_de(self.salida))
        self.assertFalse((self.raiz / 'escapa.txt').exists())
        self.assertFalse(self.destino.exists())


class TestSalida(unittest.TestCase):

    def test_la_ultima_linea_dice_el_estado_y_solo_conteos(self):
        estado = {'estado': 'en_curso', 'siguiente': 12, 'total': 183, 'paquete': 'a' * 64, 'pedido': 'p',
                  'resumen': {'creados': 12, 'fotos_puestas': 12}}
        linea = nube.linea_final(estado)
        self.assertTrue(linea.startswith('CATALOGO en_curso {'))
        datos = json.loads(linea.split(' ', 2)[2])
        self.assertEqual(datos['avance'], '12/183')
        self.assertEqual(datos['resumen']['creados'], 12)
        self.assertNotIn('paquete', datos)

    def test_la_ultima_linea_cabe_entera_en_lo_que_guarda_el_borde(self):
        """El borde guarda los últimos 2000 caracteres: con listas largas la línea perdía su principio («CATALOGO»)."""
        largas = {clave: [f'REFERENCIA-LARGA-{n:04d}-{"x" * 40}' for n in range(200)]
                  for clave in ('sin_precio', 'sin_nombre', 'revisar_precio', 'precio_no_representable',
                                'clave_repetida')}
        estado = {'estado': 'error', 'siguiente': 183, 'total': 183, 'detalle': 'ValueError' + 'y' * 500,
                  'existencias_de_prueba': 711,
                  'resumen': {'creados': 183, 'fotos_puestas': 183, 'fotos_galeria': 836, 'publicados': 183,
                              'fotos_pendientes': 0, 'textos_limpiados': 120, 'productos_en_el_origen': 183,
                              'fotos_sin_archivo': 3, 'texto_suelto': 'no viaja', **largas}}
        linea = nube.linea_final(estado, 'm' * 5000)
        self.assertLess(len(linea), 1200)
        datos = json.loads(linea.split(' ', 2)[2])
        self.assertEqual(datos['resumen']['revisar_precio'], 200, 'de las listas sale solo cuántas son')
        self.assertNotIn('REFERENCIA-LARGA', linea)
        self.assertNotIn('texto_suelto', datos['resumen'])

    def test_un_fallo_inesperado_solo_dice_su_clase(self):
        """El texto de una excepción puede traer datos (una dirección, una ruta): hacia fuera no sale."""
        salida = io.StringIO()
        with redirect_stdout(salida), tempfile.NamedTemporaryFile('w', suffix='.conf') as conf, \
                mock.patch.object(nube, 'fuente_del_paquete', side_effect=ValueError('DATO-QUE-NO-SALE')):
            conf.write('[options]\ndb_name = tienda\n')
            conf.flush()
            codigo = nube.main([], {'ODOO_RC': conf.name})
        self.assertEqual(codigo, nube.SALIDA_ERROR)
        self.assertIn('fallo inesperado (ValueError)', salida.getvalue())
        self.assertNotIn('DATO-QUE-NO-SALE', salida.getvalue())

    def test_sin_paquete_no_hace_falta_el_conector_de_la_base(self):
        """El CI corre estas pruebas sin psycopg2: solo se importa justo antes de conectarse."""
        fuente = (RAIZ / 'scripts/cargar_catalogo_nube.py').read_text(encoding='utf-8')
        cuerpo = fuente[fuente.index('def cargar_en_contenedor'):]
        self.assertLess(cuerpo.index('return SALIDA_ERROR'), cuerpo.index('import psycopg2'))
        self.assertNotIn('import psycopg2', fuente[:fuente.index('def cargar_en_contenedor')])

    def test_el_pedido_se_escribe_de_una_vez(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / 'PEDIDO'
            ruta.write_text('viejo\n', encoding='utf-8')
            nube.escribir_entero(ruta, 'nuevo\n')
            self.assertEqual(ruta.read_text(encoding='utf-8'), 'nuevo\n')
            self.assertEqual([p.name for p in Path(carpeta).iterdir()], ['PEDIDO'], 'no queda el temporal')

    def test_sin_paquete_en_el_almacen_dice_que_falta_y_no_toca_la_base(self):
        with tempfile.TemporaryDirectory() as vacia, tempfile.NamedTemporaryFile('w', suffix='.conf') as conf:
            conf.write('[options]\ndb_name = no_existe\n')
            conf.flush()
            salida = io.StringIO()
            with redirect_stdout(salida):
                codigo = nube.main([], {'ODOO_RC': conf.name, 'DCASA_CATALOGO_PAQUETE_LOCAL': vacia})
        self.assertEqual(codigo, nube.SALIDA_ERROR)
        self.assertIn('CATALOGO error', salida.getvalue().splitlines()[-1])
        self.assertIn('no hay ningún paquete', salida.getvalue())

    def test_sin_credenciales_del_almacen_falla_con_motivo_y_sin_valores(self):
        with tempfile.NamedTemporaryFile('w', suffix='.conf') as conf:
            conf.write('[options]\ndb_name = no_existe\n')
            conf.flush()
            salida = io.StringIO()
            with redirect_stdout(salida):
                codigo = nube.main([], {'ODOO_RC': conf.name, 'R2_ACCESS_KEY_ID': 'CLAVE-SECRETA-DE-PRUEBA'})
        self.assertEqual(codigo, nube.SALIDA_ERROR)
        self.assertIn('faltan variables del almacén', salida.getvalue())
        self.assertNotIn('CLAVE-SECRETA-DE-PRUEBA', salida.getvalue())

    def test_la_configuracion_de_odoo_da_la_conexion_y_la_carpeta(self):
        with tempfile.NamedTemporaryFile('w', suffix='.conf') as conf:
            conf.write('[options]\ndb_name = tienda\ndb_host = /var/run/pg\ndb_port = 5433\ndb_user = app\n'
                       'data_dir = /datos\nadmin_passwd = $pbkdf2$%x\n')
            conf.flush()
            conexion, data_dir = nube.leer_configuracion(conf.name)
        self.assertEqual(conexion, {'dbname': 'tienda', 'host': '/var/run/pg', 'port': '5433', 'user': 'app',
                                    'connect_timeout': 10})
        self.assertEqual(data_dir, '/datos')


if __name__ == '__main__':
    unittest.main()
