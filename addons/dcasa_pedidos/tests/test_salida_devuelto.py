"""«Salió / Devuelto» en el pedido: sale de la entrega (stock.picking) y no mueve nada."""
from odoo import Command
from odoo.addons.dcasa_choferes.tests.common import ChoferesComun
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestSalidaDevuelto(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        almacen = cls.env.ref('stock.warehouse0')
        cls.producto = cls.env['product.product'].create({
            'name': 'Zz producto salida de prueba', 'type': 'consu', 'is_storable': True, 'list_price': 10.0})
        cls.env['stock.quant']._update_available_quantity(cls.producto, almacen.lot_stock_id, 10)
        cls.pedido = cls.env['sale.order'].create({
            'partner_id': cls.env['res.partner'].create({'name': 'CLIENTE DE PRUEBA SALIDA'}).id,
            'order_line': [Command.create({'product_id': cls.producto.id, 'product_uom_qty': 4, 'price_unit': 10.0})]})
        cls.pedido.action_confirm()
        cls.entrega = cls.pedido.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')

    def _sacar(self):
        self.entrega.move_ids.quantity = 4
        self.entrega.move_ids.picked = True
        self.entrega.button_validate()

    def _devolver(self, cuantas):
        asistente = self.env['stock.return.picking'].with_context(
            active_id=self.entrega.id, active_model='stock.picking').create({'picking_id': self.entrega.id})
        asistente.product_return_moves.quantity = cuantas
        devolucion = self.env['stock.picking'].browse(asistente.action_create_returns()['res_id'])
        devolucion.move_ids.quantity = cuantas
        devolucion.move_ids.picked = True
        devolucion.button_validate()
        return devolucion

    def test_sin_salir_no_hay_marca(self):
        self.assertFalse(self.entrega.dcasa_salida)
        self.assertFalse(self.pedido.dcasa_salida)
        self.assertFalse(self.pedido.dcasa_salio_el)

    def test_salio_devuelto_en_parte_y_devuelto(self):
        self._sacar()
        self.assertEqual(self.pedido.dcasa_salida, 'salio')
        self.assertEqual(self.pedido.dcasa_salio_el, self.entrega.date_done)
        self._devolver(1)
        self.assertEqual((self.entrega.dcasa_salida, self.pedido.dcasa_salida), ('devuelto_parcial',) * 2)
        self._devolver(3)
        self.assertEqual((self.entrega.dcasa_salida, self.pedido.dcasa_salida), ('devuelto',) * 2)

    def test_la_devolucion_misma_no_lleva_marca(self):
        self._sacar()
        devolucion = self._devolver(4)
        self.assertEqual(devolucion.state, 'done')
        self.assertFalse(devolucion.dcasa_salida)


@tagged('post_install', '-at_install')
class TestSalidaDevueltoChofer(ChoferesComun):

    def test_el_chofer_que_devolvio_marca_el_pedido_hasta_que_vuelve_al_stock(self):
        entrega = self.disponible()
        entrega._tomar(self.luis)
        salida = self.entrega_envio
        for movimiento in salida.move_ids:
            movimiento.quantity = movimiento.product_uom_qty
            movimiento.picked = True
        salida.button_validate()
        self.assertEqual(self.pedido_envio.dcasa_salida, 'salio')
        self.assertFalse(self.pedido_envio.dcasa_devuelta_por_chofer)
        entrega._marcar(self.luis, 'devuelta', nota='Nadie recibió el pedido')
        self.assertTrue(self.pedido_envio.dcasa_devuelta_por_chofer)
        self.assertEqual(self.pedido_envio.dcasa_salida, 'salio', 'el stock no se mueve solo')
        self.env['dcasa.bodega'].with_user(self.bodeguero).devolver(
            salida.id, [{'id': m.id, 'cantidad': m.quantity} for m in salida.move_ids])
        self.assertFalse(self.pedido_envio.dcasa_devuelta_por_chofer)
        self.assertEqual(self.pedido_envio.dcasa_salida, 'devuelto')
