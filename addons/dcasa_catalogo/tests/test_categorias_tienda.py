"""Las categorías de la tienda (categorias_tienda.py): cada producto en la suya, sin tocar nada más, y con vuelta."""
import json

from odoo.addons.dcasa_catalogo import categorias_tienda
from odoo.addons.dcasa_catalogo.catalogo import CATEGORIA_WEB, categoria_web, xmlid_de
from odoo.addons.dcasa_catalogo.origen import convertir_origen
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestCategoriasTienda(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.belleza = categoria_web(cls.env, 'belleza')
        cls.crema = cls._producto('CREMA FACIAL CN FILTRO SOLAR', '6109')
        cls.faja = cls._producto('FAJA PANTI DE CONTROL ALTO PTY52367', '10134')
        cls.ajeno = cls._producto('Producto que no está en la lista')

    @classmethod
    def _producto(cls, nombre, referencia=None, categorias=None):
        producto = cls.env['product.template'].create({
            'name': nombre, 'list_price': 29.0, 'is_published': True, 'is_storable': True,
            'categ_id': cls.env.ref('dcasa_catalogo.product_category_belleza').id,
            'public_categ_ids': [(6, 0, (categorias or cls.belleza).ids)]})
        if referencia:
            cls.env['ir.model.data'].create({
                'module': 'dcasa_catalogo', 'name': xmlid_de(f'midapty-{referencia}'), 'model': 'product.template',
                'res_id': producto.id})
        return producto

    def test_la_lista_no_repite_productos_y_sus_categorias_existen(self):
        lista = categorias_tienda._lista()
        ids = [referencia for productos in lista.values() for referencia in productos]
        self.assertEqual(len(ids), len(set(ids)))
        for clave in lista:
            self.assertIn(clave, CATEGORIA_WEB)
            self.assertTrue(categoria_web(self.env, clave))
        nombres = [categorias_tienda._normal(n) for productos in lista.values() for n in productos.values()]
        self.assertEqual(len(nombres), len(set(nombres)), 'por nombre también se reconoce uno solo')

    def test_ordena_sin_tocar_nada_mas(self):
        interna = self.crema.categ_id
        self.assertEqual(categorias_tienda.ordenar(self.env), 2)
        self.assertEqual(self.crema.public_categ_ids, categoria_web(self.env, 'piel'))
        self.assertEqual(self.faja.public_categ_ids, categoria_web(self.env, 'fajas'))
        self.assertEqual(self.ajeno.public_categ_ids, self.belleza, 'lo que no está en la lista se queda')
        self.assertEqual((self.crema.categ_id, self.crema.list_price, self.crema.is_published), (interna, 29.0, True))
        en_belleza = self.env['product.template'].search([('public_categ_ids', 'child_of', self.belleza.id)])
        self.assertIn(self.crema, en_belleza, 'la piel sigue dentro de Belleza')
        self.assertNotIn(self.faja, en_belleza)
        self.assertEqual(categorias_tienda.ordenar(self.env), 0, 'repetirlo no cambia nada')

    def test_el_creado_a_mano_se_reconoce_por_su_nombre(self):
        suelto = self._producto('Masajeador  de rodilla digital YS-10')
        categorias_tienda.ordenar(self.env)
        self.assertEqual(suelto.public_categ_ids, categoria_web(self.env, 'salud'))

    def test_lo_que_una_persona_puso_a_mano_no_se_toca(self):
        propia = self.env['product.public.category'].create({'name': 'Regalos'})
        self.crema.public_categ_ids = propia
        self.faja.public_categ_ids = self.belleza | propia
        self.assertEqual(categorias_tienda.ordenar(self.env), 0)
        self.assertEqual(self.crema.public_categ_ids, propia)
        self.assertEqual(self.faja.public_categ_ids, self.belleza | propia)

    def test_se_puede_devolver(self):
        categorias_tienda.ordenar(self.env)
        guardado = json.loads(self.env['ir.config_parameter'].sudo().get_param(categorias_tienda.PARAMETRO_ANTES))
        self.assertEqual(guardado[str(self.crema.id)], self.belleza.ids)
        self.assertEqual(categorias_tienda.devolver(self.env), 2)
        self.assertEqual(self.crema.public_categ_ids | self.faja.public_categ_ids, self.belleza)

    def test_una_guia_de_tallas_de_belleza_sigue_saliendo_en_las_fajas(self):
        if 'dcasa.guia.talla' not in self.env:
            self.skipTest('sin dcasa_ficha_venta')
        guia = self.env['dcasa.guia.talla'].create({
            'name': 'Fajas', 'tabla': 'Talla|Cintura\nS|60', 'categoria_ids': [(6, 0, self.belleza.ids)]})
        categorias_tienda.ordenar(self.env)
        self.assertIn(self.belleza, guia.categoria_ids)
        self.assertIn(categoria_web(self.env, 'fajas'), guia.categoria_ids)
        self.assertNotIn(categoria_web(self.env, 'piel'), guia.categoria_ids, 'ya está dentro de Belleza')

    def test_una_carga_nueva_ya_entra_ordenada(self):
        catalogo, _resumen = convertir_origen({'productos': [
            {'producto_id': 6109, 'nombre': 'Crema', 'tipo': 'SIMPLE', 'categoria': 'Belleza', 'precio_sugerido': 9},
            {'producto_id': 1, 'nombre': 'Otra', 'tipo': 'SIMPLE', 'categoria': 'Belleza', 'precio_sugerido': 9}]})
        self.assertEqual([p.get('categoria_tienda') for p in catalogo['productos']], ['piel', None])
        self.assertEqual({p['categoria'] for p in catalogo['productos']}, {'belleza'}, 'la interna no cambia')

    def test_pedir_algo_para_la_piel_no_trae_ropa(self):
        """Lo que pasó en la tienda el 2026-12-31: «cuidado de la piel» en el chat mostró sostenes."""
        Herramientas = self.env['brian.herramientas'] if 'brian.herramientas' in self.env else None
        if Herramientas is None or not hasattr(Herramientas, '_juan_buscar_productos'):
            self.skipTest('sin dcasa_conversaciones')
        self.assertEqual(self._nombres(Herramientas._juan_buscar_productos('cuidado de la piel')), set())
        categorias_tienda.ordenar(self.env)
        for pedido in ({'consulta': 'cuidado de la piel'}, {'consulta': 'piel'}):
            nombres = self._nombres(Herramientas._juan_buscar_productos(**pedido))
            self.assertIn('crema facial cn filtro solar', nombres)
            self.assertNotIn('faja panti de control alto pty52367', nombres)

    def test_un_brasier_color_piel_no_le_gana_a_las_cremas(self):
        Herramientas = self.env['brian.herramientas'] if 'brian.herramientas' in self.env else None
        if Herramientas is None or not hasattr(Herramientas, '_j_puntuados'):
            self.skipTest('sin dcasa_conversaciones')
        brasier = self._producto('AAA BRASIER DE PRUEBA', categorias=categoria_web(self.env, 'brasieres'))
        categorias_tienda.ordenar(self.env)
        candidatos = [(p, p.name, '', f'{p.public_categ_ids.display_name} {color}')
                      for p, color in ((brasier, 'PIEL'), (self.crema, ''))]
        self.assertEqual(Herramientas._j_puntuados('piel', candidatos), [self.crema, brasier])
        self.assertEqual(Herramientas._j_puntuados('sostenes', candidatos), [brasier], 'también por como lo piden')

    @staticmethod
    def _nombres(resultado):
        return {p['nombre'].lower() for p in resultado['productos']}
