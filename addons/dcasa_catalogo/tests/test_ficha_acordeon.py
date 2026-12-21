"""La ficha (pedido del dueño, 2026-12-21): primero «Agregar al carrito», después la descripción y los detalles en un
acordeón que se abre y se cierra, y al final la tarjeta de entrega. Nada repetido: un solo botón de comprar en la
ficha, una sola descripción y las características una sola vez."""
from odoo.addons.dcasa_catalogo.catalogo import atributo_con_valores
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestFichaAcordeon(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        atributo, valores = atributo_con_valores(cls.env, 'Contenido de la ficha de prueba', ['30 ml'])
        atributo.create_variant = 'no_variant'
        cls.producto = cls.env['product.template'].create({
            'name': 'Serum acordeon de prueba', 'list_price': 19.95, 'is_published': True,
            'description_ecommerce': '<p>Texto largo de la descripcion de prueba.</p>',
            'attribute_line_ids': [(0, 0, {'attribute_id': atributo.id,
                                           'value_ids': [(6, 0, [v.id for v in valores.values()])]})]})

    def test_orden_carrito_acordeon_entrega(self):
        html = self.url_open(self.producto.website_url).text
        carrito = html.index('id="add_to_cart"')
        acordeon = html.index('o_dcasa_ficha_acordeon')
        entrega = html.index('o_dcasa_sellos')
        self.assertLess(carrito, acordeon, 'el botón de comprar va antes de la descripción')
        self.assertLess(acordeon, entrega, 'la descripción y los detalles van antes de la tarjeta de entrega')
        self.assertLess(html.index('<summary>Descripción</summary>'), html.index('<summary>Detalles</summary>'))
        self.assertLess(html.index('Contenido de la ficha de prueba'), entrega, 'los detalles quedan en el acordeón')

    def test_nada_repetido(self):
        html = self.url_open(self.producto.website_url).text
        self.assertEqual(html.count('id="add_to_cart"'), 1)
        self.assertEqual(html.count('Texto largo de la descripcion de prueba.'), 1, 'la descripción sale una vez')
        self.assertEqual(html.count('o_dcasa_ficha_descripcion'), 1)
        self.assertEqual(html.count('o_dcasa_ficha_acordeon"'), 1)

    def test_sin_descripcion_ni_detalles_no_hay_acordeon(self):
        solo = self.env['product.template'].create({'name': 'Producto sin texto', 'list_price': 5,
                                                     'is_published': True})
        html = self.url_open(solo.website_url).text
        self.assertNotIn('o_dcasa_ficha_acordeon', html)
        self.assertIn('o_dcasa_sellos', html)
