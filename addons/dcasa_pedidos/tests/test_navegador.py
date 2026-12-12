"""El recorrido en el navegador (Chrome de verdad): lista, búsqueda única, formulario con tarjetas, línea de tiempo y
la columna «Variante» (static/tests/tours/pedido_pantalla.js)."""
from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged

from .test_estado_pedidos import Comun


@tagged('post_install', '-at_install')
class TestNavegadorPedidos(Comun, HttpCase):

    def test_la_pantalla_pedido_con_clics_de_verdad(self):
        color = self.env['product.attribute'].create({
            'name': 'Color', 'value_ids': [Command.create({'name': 'Rojo'}), Command.create({'name': 'Azul'})]})
        plantilla = self.env['product.template'].create({
            'name': 'Blusa tour', 'type': 'consu', 'is_storable': True, 'list_price': 50.0,
            'attribute_line_ids': [Command.create({'attribute_id': color.id,
                                                   'value_ids': [Command.set(color.value_ids.ids)]})]})
        rojo = plantilla.product_variant_ids.filtered(
            lambda p: p.product_template_attribute_value_ids.name == 'Rojo')
        cliente = self.env['res.partner'].create({'name': 'Cliente del recorrido', 'phone': '+507 6123-9876'})
        orden = self.env['sale.order'].create({
            'partner_id': cliente.id, 'website_id': False,
            'order_line': [Command.create({'product_id': rojo.id, 'product_uom_qty': 2})]})
        orden.action_confirm()
        factura = self.facturar(orden)
        self.pagar(factura)
        self.despachar(self.salida(orden))
        self.assertEqual(orden.dcasa_estado_simple, 'entregado')
        # El estado del recorrido dice «Pagado»: la mercancía salió y todo está cobrado, así que el estado simple es
        # «Entregado»; la insignia de PAGO de las tarjetas es la que dice «Pagado».
        new_test_user(self.env, login='ped_b_tour', name='Gerencia recorrido', password='ped_b_tour',
                      groups='base.group_user,dcasa_base.group_gerencia')
        self.env.flush_all()
        self.start_tour('/odoo/action-dcasa_pedidos.action_dcasa_pedidos', 'dcasa_pedidos_lista_y_pantalla',
                        login='ped_b_tour', timeout=180)
