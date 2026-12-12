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
from odoo.exceptions import AccessError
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
        self.assertEqual(claves, ['midapty-9001', 'midapty-9002', 'midapty-9003', 'midapty-9004', 'midapty-9006'])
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

    def test_variantes_con_dos_atributos_son_dos_atributos(self):
        catalogo, resumen = convertir_origen({'productos': [{
            'producto_id': 2, 'nombre': 'Dos de prueba', 'tipo': 'VARIABLE', 'categoria': 'Hogar', 'precio_sugerido': 5,
            'variantes': [{'sku': 'EJ-D1', 'atributos': {'Color': 'Rojo', 'Talla': 'S'}},
                          {'sku': 'EJ-D2', 'atributos': {'Color': 'Rojo', 'Talla': 'M'}}]}]})
        self.assertEqual(catalogo['atributos'], {'Color': ['Rojo'], 'Talla': ['S', 'M']})
        self.assertEqual(catalogo['productos'][0]['atributos_producto'], ['Color', 'Talla'])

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
        self.assertEqual([p['clave'] for p in catalogo['productos']], ['midapty-A/1'])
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
        for clave in ('midapty-9001', 'midapty-9002', 'midapty-9003', 'midapty-9004', 'midapty-9006'):
            producto = self._producto(clave)
            self.assertFalse(producto.is_published, clave)
            self.assertEqual(producto.qty_available, 0, clave)
            self.assertEqual(producto.standard_price, 0, 'el costo queda vacío: ni el costo del proveedor se copia')
        self.assertFalse(self.env['product.product'].with_context(active_test=False).search(
            [('default_code', '=', 'EJ-SIN-PRECIO')]), 'sin precio no se crea')

    def test_los_tres_precios(self):
        self._cargar()
        lampara = self._producto('midapty-9002').product_variant_ids.sorted('default_code')
        self.assertEqual(lampara.mapped('lst_price'), [30.0, 32.0], 'precio de venta = precio_sugerido')
        self.assertEqual(lampara.mapped('dcasa_precio_revendedor'), [14.5, 15.5], 'revendedores = costo_proveedor')
        self.assertEqual(lampara.mapped('standard_price'), [0.0, 0.0], 'el costo queda vacío: lo llena Gerencia')
        self.assertEqual(self._producto('midapty-9001').dcasa_precio_revendedor, 3.0)
        self.assertEqual(self._producto('midapty-9003').dcasa_precio_revendedor, 0.0)
        self.assertEqual(self._producto('midapty-9006').dcasa_precio_revendedor, 9.5)

    def test_categorias_variantes_y_descripcion(self):
        self._cargar()
        crema = self._producto('midapty-9001')
        self.assertEqual(crema.categ_id, self.env.ref('dcasa_catalogo.product_category_belleza'))
        self.assertEqual(crema.public_categ_ids, self.env.ref('website_dcasa.public_category_belleza'))
        self.assertEqual(crema.list_price, 12.5)
        self.assertNotIn('@', crema.description_ecommerce)
        self.assertIn('EJEMPLO', crema.description_ecommerce)
        lampara = self._producto('midapty-9002')
        self.assertEqual(len(lampara.product_variant_ids), 2)
        self.assertEqual(sorted(lampara.product_variant_ids.mapped('default_code')), ['EJ-LAMPARA-B', 'EJ-LAMPARA-N'])
        self.assertEqual(sorted(lampara.product_variant_ids.mapped('lst_price')), [30.0, 32.0])
        self.assertEqual(self._producto('midapty-9004').categ_id, self.env.ref('dcasa_catalogo.product_category_otro'))

    def test_fotos_de_una_carpeta_sin_publicar(self):
        with tempfile.TemporaryDirectory() as carpeta:
            for nombre in ('ej-crema-1.jpg', 'ej-crema-2.jpg', 'ej-lampara.jpg', 'ej-lampara-negra.jpg'):
                with open(os.path.join(carpeta, nombre), 'wb') as archivo:
                    archivo.write(_jpeg())
            resumen = self._cargar(carpeta)
        self.assertEqual(resumen['fotos_puestas'], 2)
        self.assertEqual(resumen['fotos_pendientes'], ['midapty-9003: https://ejemplo.test/no-se-descarga.jpg'],
                         'una dirección web no se descarga: queda pendiente')
        crema = self._producto('midapty-9001')
        self.assertTrue(crema.image_1920)
        self.assertEqual(len(crema.product_template_image_ids), 1)
        negra = self._producto('midapty-9002').product_variant_ids.filtered(lambda v: v.default_code == 'EJ-LAMPARA-N')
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
        self.assertIn('midapty-9001: ej\x00crema.jpg', resumen['fotos_pendientes'])

    def test_repetir_la_carga_no_duplica(self):
        self._cargar()
        self.assertEqual(self._cargar()['creados'], 0)


def _real(**cambios):
    """Producto inventado con la FORMA del archivo real (imágenes como objetos, atributos como lista)."""
    base = {'producto_id': 70001, 'sku': None, 'nombre': 'Camiseta inventada', 'tipo': 'VARIABLE', 'categoria': 'Hogar',
            'descripcion_html': '<p>Texto inventado.</p>', 'precio_sugerido': None, 'costo_proveedor': 4.0,
            'imagenes': [], 'variantes': []}
    base.update(cambios)
    return base


def _variante(vid, sku, atributos, precio=20.0, costo=6.0):
    return {'variante_id': vid, 'sku_variante': sku, 'precio_sugerido': precio, 'costo_proveedor': costo,
            'atributos': [{'nombre': n, 'valor': v} for n, v in atributos]}


def _imagen(archivo, rol='galeria', orden=1, estado='OK'):
    return {'archivo': archivo, 'rol': rol, 'orden': orden, 'estado': estado}


@tagged('post_install', '-at_install')
class TestFormaRealDelOrigen(TransactionCase):
    """Datos inventados con la forma del archivo real: fotos como objetos, opciones como lista, productos sin código."""

    def _origen_real(self):
        return {'productos': [
            # simple SIN código: recibe DRP-<producto_id>
            _real(producto_id=70010, nombre='Simple sin código', tipo='SIMPLE', precio_sugerido=9.5, categoria=None,
                  imagenes=[_imagen('f/2  doble.jpg', 'galeria', 2), _imagen('f/1.jpg', 'principal', 1),
                            _imagen('f/ico.png', 'icono_descripcion', 1), _imagen('f/1.jpg', 'galeria', 3),
                            _imagen('', 'galeria', 4, estado='ERROR')]),
            # dos opciones, falta una combinación (Azul-L), código de variante basura «-0»
            _real(producto_id=70011, nombre='Dos opciones', precio_sugerido=None,
                  imagenes=[_imagen('f/a.jpg', 'principal')],
                  variantes=[_variante(1, '-0', [('COLOR', 'Rojo'), ('TALLAS', 'S')]),
                             _variante(2, '-1', [('color', 'Rojo'), ('TALLAS', 'L')], precio=24.0),
                             _variante(3, '-2', [('COLORES', 'Azul'), ('TALLA', 'S')])]),
            # una opción, con código propio de variante
            _real(producto_id=70012, sku='EJ-REAL', nombre='Una opción', precio_sugerido=7.0,
                  variantes=[_variante(4, 'EJ-REAL-1', [('SABOR', 'Menta')], precio=7.0),
                             _variante(5, 'EJ-REAL-2', [('SABOR', 'Coco')], precio=7.0)]),
            # sin precio de venta en ningún lado
            _real(producto_id=70013, nombre='Sin precio', tipo='SIMPLE', precio_sugerido=None),
        ]}

    def test_conversion(self):
        catalogo, resumen = convertir_origen(self._origen_real())
        claves = [p['clave'] for p in catalogo['productos']]
        self.assertEqual(claves, ['midapty-70010', 'midapty-70011', 'midapty-70012'])
        self.assertEqual(resumen['sin_precio'], ['70013'])
        simple, dos, una = catalogo['productos']
        self.assertEqual(simple['variantes'][0]['codigo'], 'DRP-70010', 'sin código: referencia propia estable')
        self.assertEqual(simple['fotos_origen'], ['f/1.jpg', 'f/2  doble.jpg'], 'principal primero, sin repetir')
        self.assertEqual(resumen['iconos_omitidos'], 1)
        self.assertEqual(resumen['fotos_repetidas'], 1)
        self.assertEqual(resumen['fotos_sin_archivo'], ['70010'])
        self.assertEqual(simple['categoria'], 'otro')
        self.assertEqual(resumen['sin_categoria'], ['70010'])
        self.assertEqual(dos['atributos_producto'], ['Color', 'Talla'], 'COLOR/COLORES y TALLA/TALLAS se unifican')
        self.assertEqual([v['codigo'] for v in dos['variantes']], ['DRP-70011-1', 'DRP-70011-2', 'DRP-70011-3'])
        self.assertEqual(dos['variantes'][0]['valores'], {'Color': 'Rojo', 'Talla': 'S'}, 'el valor, no el número')
        self.assertEqual(resumen['combinacion_faltante'], {'70011': 1})
        self.assertEqual(una['atributo'], 'Sabor')
        self.assertEqual([v['valor'] for v in una['variantes']], ['Menta', 'Coco'])
        self.assertEqual([v['codigo'] for v in una['variantes']], ['EJ-REAL-1', 'EJ-REAL-2'])
        self.assertEqual(catalogo['atributos']['Talla'], ['S', 'L'])

    def test_codigo_repetido_recibe_referencia_propia(self):
        catalogo, resumen = convertir_origen({'productos': [
            _real(producto_id=1, sku='IGUAL', nombre='Uno', tipo='SIMPLE', precio_sugerido=3),
            _real(producto_id=2, sku='IGUAL', nombre='Dos', tipo='SIMPLE', precio_sugerido=3)]})
        self.assertEqual([p['variantes'][0]['codigo'] for p in catalogo['productos']], ['IGUAL', 'DRP-2'])
        self.assertEqual(resumen['codigo_repetido'], ['2: IGUAL'])

    def test_dos_opciones_que_se_repiten_se_juntan(self):
        catalogo, resumen = convertir_origen({'productos': [_real(
            producto_id=3, sku='T-1', nombre='Tinte', precio_sugerido=5,
            variantes=[_variante(1, 'T-1-1', [('TONO', 'A-01'), ('TONE', 'A-01 NEGRO')]),
                       _variante(2, 'T-1-2', [('TONO', 'A-02'), ('TONE', 'A-02 CAFE')])])]})
        self.assertEqual(catalogo['productos'][0]['atributo'], 'Tono')
        self.assertEqual(catalogo['atributos'], {'Tono': ['A-01 / A-01 NEGRO', 'A-02 / A-02 CAFE']})
        self.assertEqual(resumen['opciones_unidas'], ['3'])
        self.assertEqual(resumen['combinacion_faltante'], {})

    def test_precio_que_no_depende_de_una_opcion_no_se_adivina(self):
        _, resumen = convertir_origen({'productos': [_real(
            producto_id=4, sku='P-1', nombre='Raro', precio_sugerido=5,
            variantes=[_variante(1, 'P-1-1', [('COLOR', 'A'), ('TALLA', 'S')], precio=10),
                       _variante(2, 'P-1-2', [('COLOR', 'A'), ('TALLA', 'L')], precio=11),
                       _variante(3, 'P-1-3', [('COLOR', 'B'), ('TALLA', 'S')], precio=12),
                       _variante(4, 'P-1-4', [('COLOR', 'B'), ('TALLA', 'L')], precio=10)])]})
        self.assertEqual(resumen['precio_no_representable'], ['4'])

    def test_carga_en_odoo_dos_opciones_combinacion_faltante_no_vendible(self):
        from odoo.addons.dcasa_catalogo.origen import cargar_origen
        with tempfile.TemporaryDirectory() as carpeta:
            os.makedirs(os.path.join(carpeta, 'f'))
            for nombre in ('1.jpg', '2  doble.jpg', 'a.jpg'):
                with open(os.path.join(carpeta, 'f', nombre), 'wb') as archivo:
                    archivo.write(_jpeg())
            resumen = cargar_origen(self.env, self._origen_real(), carpeta, publicar=True)
        self.assertEqual(resumen['creados'], 3)
        self.assertEqual((resumen['fotos_puestas'], resumen['fotos_galeria'], resumen['publicados']), (2, 1, 2))
        dos = self.env.ref(f'dcasa_catalogo.{xmlid_de("midapty-70011")}')
        todas = dos.with_context(active_test=False).product_variant_ids
        self.assertEqual(len(todas), 4, 'Odoo arma las 4 combinaciones de 2 colores por 2 tallas')
        self.assertEqual(len(dos.product_variant_ids), 3, 'la que el origen no trae queda archivada')
        faltante = todas - dos.product_variant_ids
        self.assertEqual(faltante.mapped('active'), [False])
        self.assertFalse(faltante.default_code)
        self.assertTrue(dos.is_published)
        valores = {v.default_code: set(v.product_template_attribute_value_ids.mapped('name'))
                   for v in dos.product_variant_ids}
        self.assertEqual(valores['DRP-70011-1'], {'Rojo', 'S'})
        precios = {v.default_code: v.lst_price for v in dos.product_variant_ids}
        self.assertEqual(precios, {'DRP-70011-1': 20.0, 'DRP-70011-2': 24.0, 'DRP-70011-3': 20.0})
        self.assertEqual(dos.product_variant_ids.mapped('standard_price'), [0.0] * 3, 'el costo queda vacío')
        simple = self.env.ref(f'dcasa_catalogo.{xmlid_de("midapty-70010")}')
        self.assertEqual(simple.default_code, 'DRP-70010')
        self.assertTrue(simple.image_1920)
        self.assertEqual(len(simple.product_template_image_ids), 1)

    def test_precio_revendedor_no_lo_ve_quien_no_ve_costos(self):
        from odoo.addons.dcasa_catalogo.origen import cargar_origen
        cargar_origen(self.env, self._origen_real(), None)
        simple = self.env.ref(f'dcasa_catalogo.{xmlid_de("midapty-70012")}')
        variantes = simple.product_variant_ids
        self.assertEqual(variantes.mapped('dcasa_precio_revendedor'), [6.0, 6.0])
        usuario = self.env['res.users'].create({
            'name': 'Sin costos', 'login': 'sin_costos_origen',
            'group_ids': [(6, 0, self.env.ref('base.group_user').ids)]})
        self.assertFalse(usuario.has_group('dcasa_base.group_gerencia'))
        self.assertEqual(variantes.with_user(usuario).read(['lst_price'])[0]['lst_price'], 7.0)
        for campo in ('dcasa_precio_revendedor', 'standard_price'):
            with self.assertRaises(AccessError, msg=campo):
                variantes.with_user(usuario).read([campo])


@tagged('post_install', '-at_install')
class TestRevisarPrecio(TransactionCase):
    """Variante con precio sugerido menor o igual a su costo: se carga archivada y se lista; no se inventa otro."""

    def _origen(self):
        return {'productos': [_real(
            producto_id=80001, sku='EJ-FAJA', nombre='Faja inventada', precio_sugerido=None,
            variantes=[_variante(1, 'EJ-FAJA-1', [('COLOR', 'NUDE'), ('TALLA', 'S')], precio=25.0, costo=10.0),
                       _variante(2, 'EJ-FAJA-2', [('COLOR', 'NUDE'), ('TALLA', 'L')], precio=25.0, costo=10.0),
                       _variante(3, 'EJ-FAJA-3', [('COLOR', 'PAQ X2'), ('TALLA', 'S')], precio=12.0, costo=18.0),
                       _variante(4, 'EJ-FAJA-4', [('COLOR', 'PAQ X2'), ('TALLA', 'L')], precio=18.0, costo=18.0)]),
            _real(producto_id=80002, sku='EJ-PAQ', nombre='Paquetes inventados', precio_sugerido=None,
                  variantes=[_variante(5, 'EJ-PAQ-1', [('PAQ', 'X 30 UNIDADES')], precio=9.0, costo=4.0),
                             _variante(6, 'EJ-PAQ-2', [('PAQ', 'X 60 UNIDADES')], precio=15.0, costo=7.0),
                             _variante(7, 'EJ-PAQ-3', [('PAQ', 'X 90 UNIDADES')], precio=20.0, costo=11.0)])]}

    def test_conversion_lista_y_marca(self):
        catalogo, resumen = convertir_origen(self._origen())
        self.assertEqual(resumen['revisar_precio'], ['EJ-FAJA-3', 'EJ-FAJA-4'])
        marcadas = [v['codigo'] for p in catalogo['productos'] for v in p['variantes'] if v.get('archivada')]
        self.assertEqual(marcadas, ['EJ-FAJA-3', 'EJ-FAJA-4'])

    def test_carga_la_variante_a_perdida_queda_no_vendible_y_el_resto_con_su_precio(self):
        from odoo.addons.dcasa_catalogo.origen import cargar_origen
        cargar_origen(self.env, self._origen(), None)
        faja = self.env.ref(f'dcasa_catalogo.{xmlid_de("midapty-80001")}')
        self.assertEqual(sorted(faja.product_variant_ids.mapped('default_code')), ['EJ-FAJA-1', 'EJ-FAJA-2'])
        archivadas = faja.with_context(active_test=False).product_variant_ids.filtered(lambda v: not v.active)
        self.assertEqual(sorted(archivadas.mapped('default_code')), ['EJ-FAJA-3', 'EJ-FAJA-4'],
                         'no vendibles: quedan en la lista «Revisar precio»')
        self.assertEqual(faja.product_variant_ids.mapped('lst_price'), [25.0, 25.0])
        self.assertEqual(faja.list_price, 25.0, 'el precio «desde» no sale de la variante a pérdida')
        paquetes = self.env.ref(f'dcasa_catalogo.{xmlid_de("midapty-80002")}')
        precios = {v.default_code: v.lst_price for v in paquetes.product_variant_ids}
        self.assertEqual(precios, {'EJ-PAQ-1': 9.0, 'EJ-PAQ-2': 15.0, 'EJ-PAQ-3': 20.0}, 'cada variante, su precio')
        costos = {v.default_code: v.dcasa_precio_revendedor for v in paquetes.product_variant_ids}
        self.assertEqual(costos, {'EJ-PAQ-1': 4.0, 'EJ-PAQ-2': 7.0, 'EJ-PAQ-3': 11.0}, 'cada variante, su costo')


_REAL = os.path.join(os.path.dirname(__file__), '..', '..', '..', 'fuentes', 'catalogo_tommalo',
                     'CATALOGO_COMPLETO.json')


@tagged('post_install', '-at_install')
class TestArchivoReal(TransactionCase):
    """Lee la estructura del archivo REAL (si está en el repositorio) sin imprimir precios ni datos del proveedor."""

    def test_el_archivo_real_se_traduce_completo(self):
        if not os.path.isfile(_REAL):
            self.skipTest('fuentes/catalogo_tommalo no está en esta copia')
        with open(_REAL, encoding='utf-8') as archivo:
            origen = json.load(archivo)
        productos = origen['productos']
        catalogo, resumen = convertir_origen(origen)
        self.assertEqual(len(catalogo['productos']) + len(resumen['sin_precio']), len(productos),
                         'ningún producto se pierde en silencio')
        sin_codigo = [p for p in productos if not p.get('sku')]
        self.assertTrue(sin_codigo)
        codigos = [v['codigo'] for p in catalogo['productos'] for v in p['variantes']]
        self.assertEqual(len(codigos), len(set(codigos)), 'ningún código se repite')
        self.assertFalse([c for c in codigos if c.startswith('-')])
        propias = [c for c in codigos if c.startswith('DRP-')]
        self.assertGreaterEqual(len(propias), len(sin_codigo))
        # Ninguna opción sale como un número de variante, y las de dos opciones traen los dos nombres.
        for producto in catalogo['productos']:
            for variante in producto['variantes']:
                for valor in (variante.get('valores') or {'v': variante.get('valor') or 'x'}).values():
                    self.assertFalse(str(valor).isdigit() and len(str(valor)) > 3, producto['clave'])
        fotos = sum(len(p['fotos_origen']) for p in catalogo['productos'])
        self.assertGreater(fotos, 900)
        base = os.path.dirname(_REAL)
        faltan = [r for p in catalogo['productos'] for r in p['fotos_origen']
                  if not os.path.isfile(os.path.join(base, r))]
        self.assertEqual(faltan, [], 'todas las rutas de fotos existen en la carpeta')
        self.assertTrue(all(isinstance(c['precio'], float) and c['precio'] > 0
                            for p in catalogo['productos'] for c in p['variantes']))
        self.assertEqual(resumen['precio_no_representable'], [], 'todo precio de variante se puede igualar')
