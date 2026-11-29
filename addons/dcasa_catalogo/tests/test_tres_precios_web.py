"""La web (visitante sin sesión) nunca trae el costo ni el precio para revendedores de un producto."""
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestSinCostosEnLaWeb(HttpCase):

    def test_la_tienda_no_trae_el_costo_ni_el_precio_para_revendedores(self):
        categoria = self.env.ref('website_dcasa.public_category_hogar')
        producto = self.env['product.template'].create({
            'name': 'Producto de prueba de tres precios web', 'type': 'consu', 'is_storable': True,
            'sale_ok': True, 'is_published': True, 'list_price': 23.45, 'allow_out_of_stock_order': True,
            'standard_price': 7.1234, 'dcasa_precio_revendedor': 9.8765, 'public_categ_ids': [(6, 0, categoria.ids)]})
        for ruta in ('/shop', '/shop?search=tres+precios', producto.website_url, '/shop/cart', '/'):
            html = self.url_open(ruta).text
            for secreto in ('7.1234', '9.8765', 'standard_price', 'precio_revendedor', 'revendedor'):
                self.assertNotIn(secreto, html, f'{ruta} trae {secreto}')
        pagina = self.url_open(producto.website_url).text
        self.assertIn('23.45', pagina, 'el precio de venta sí se ve (comprobación de que la página es la del producto)')
