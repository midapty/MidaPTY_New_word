"""Un kit publicado se ve en la tienda y entra al carrito con sus piezas al precio del kit."""
from odoo import Command
from odoo.addons.website_dcasa.tests.http_flush import HttpConFlush
from odoo.tests import tagged


@tagged('post_install', '-at_install')
class TestKitEnLaTienda(HttpConFlush):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        base = {'type': 'consu', 'is_storable': True, 'sale_ok': True, 'is_published': True,
                'taxes_id': [Command.clear()]}
        cls.champu = cls.env['product.product'].create({**base, 'name': 'Champú Kit Web', 'list_price': 12.0})
        cls.crema = cls.env['product.product'].create({**base, 'name': 'Crema Kit Web', 'list_price': 9.0})
        ubicacion = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1).lot_stock_id
        for producto in (cls.champu, cls.crema):
            cls.env['stock.quant']._update_available_quantity(producto, ubicacion, 10)
        asistente = cls.env['dcasa.crear.kit'].create({'nombre': 'Kit Web Zeta', 'precio': 18.0, 'linea_ids': [
            Command.create({'product_id': cls.champu.id, 'cantidad': 1}),
            Command.create({'product_id': cls.crema.id, 'cantidad': 1})]})
        cls.kit = cls.env['product.template'].browse(asistente.action_crear()['res_id'])
        cls.kit.write({'is_published': True, 'taxes_id': [Command.clear()]})

    def test_la_ficha_del_kit_abre(self):
        respuesta = self.url_open(self.kit.website_url)
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('Kit Web Zeta', respuesta.text.title())

    def test_el_kit_entra_al_carrito_con_sus_piezas_y_su_precio(self):
        enlazados = [{'product_template_id': c.combo_item_ids.product_id.product_tmpl_id.id,
                      'product_id': c.combo_item_ids.product_id.id, 'combo_item_id': c.combo_item_ids.id,
                      'quantity': 1, 'parent_product_template_id': self.kit.id,
                      'product_custom_attribute_values': [], 'no_variant_attribute_value_ids': []}
                     for c in self.kit.combo_ids]
        self.make_jsonrpc_request('/shop/cart/add', {
            'product_template_id': self.kit.id, 'product_id': self.kit.product_variant_id.id, 'quantity': 1,
            'linked_products': enlazados})
        orden = self.env['sale.order'].search([('website_id', '=', self.website.id)], order='id desc', limit=1)
        self.assertEqual(set(orden.order_line.product_id.ids),
                         {self.kit.product_variant_id.id, self.champu.id, self.crema.id})
        self.assertAlmostEqual(orden.amount_total, 18.0, places=2)
