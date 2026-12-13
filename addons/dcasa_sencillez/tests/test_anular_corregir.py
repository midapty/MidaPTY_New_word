# ruff: noqa: E501
"""«Anular o corregir»: el camino lo elige el estado real de la venta (cancelar, devolver todo) y, si se pide, queda lista
una cotización nueva para rehacerla. Todo cuadra en contabilidad."""
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from .comun import TOTAL, SencillezComun


@tagged('post_install', '-at_install')
class TestAnular(SencillezComun, TransactionCase):

    def test_cotizacion_se_cancela_sin_mas(self):
        orden = self.pedido()
        w = self.anular_wizard(orden)
        self.assertEqual((w.camino, w.bloqueo), ('cancelar', ''))
        w.action_confirmar()
        self.assertEqual(orden.state, 'cancel')
        self.assertIn('Pedido cancelado', self.mensajes(orden))

    def test_pide_contar_que_paso(self):
        orden = self.mostrador()
        w = self.anular_wizard(orden, nota='')
        self.assertIn('Cuéntanos qué pasó', w.bloqueo)
        with self.assertRaises(UserError):
            w.action_confirmar()

    def test_con_factura_publicada_y_pago_sin_entrega_anula_con_nota_y_reembolso_pendiente(self):
        orden, factura = self.facturada(pagada=True)
        w = self.anular_wizard(orden)
        self.assertEqual(w.camino, 'cancelar')
        self.assertTrue(w.necesita_dinero)
        w.action_confirmar()
        self.assertEqual(orden.state, 'cancel')
        nota = self.notas(orden)
        self.assertEqual((nota.amount_total, nota.state), (TOTAL, 'posted'))
        self.assertEqual(orden.dcasa_reembolso_por_hacer, TOTAL)
        self.assertEqual(self.ventas_netas(orden.partner_id), 0.0)
        self.asistente('dcasa.pedido.devuelto', self.gerencia, orden, diario_id=self.efectivo.id,
                       referencia='R-3').action_confirmar()
        self.assertEqual(self.dinero_neto(), 0.0)
        self.assertEqual(self.por_cobrar_del_cliente(orden), 0.0)
        self.assertEqual(self.cuadre(), [])

    def test_con_la_venta_ya_entregada_se_devuelve_todo_con_envio_y_producto(self):
        orden, factura = self.facturada(pagada=True)
        self.entregada(orden)
        stock0 = self.stock_de(self.producto)
        w = self.anular_wizard(orden)
        self.assertEqual(w.camino, 'devolver')
        self.assertIn('se entregó', w.resumen)
        w.action_confirmar()
        nota = self.notas(orden)
        self.assertEqual(nota.amount_total, TOTAL, 'al anular se devuelve TODO, el envío también')
        self.assertEqual(self.stock_de(self.producto), stock0 + 2.0)
        self.assertEqual(orden.dcasa_reembolso_por_hacer, TOTAL)
        self.assertEqual(self.ventas_netas(orden.partner_id), 0.0)
        self.assertEqual(self.cuadre(), [])

    def test_rehacer_deja_una_cotizacion_nueva_con_lo_mismo(self):
        orden, factura = self.facturada(pagada=True)
        w = self.anular_wizard(orden, rehacer=True, que_pasa='equivocacion')
        self.assertIn('cotización nueva', w.resumen)
        accion = w.action_confirmar()
        nueva = self.env['sale.order'].browse(accion['res_id'])
        self.assertEqual((nueva.state, nueva.partner_id), ('draft', orden.partner_id))
        self.assertEqual(nueva.order_line.filtered(lambda ln: ln.product_id == self.producto).product_uom_qty, 2.0)
        self.assertEqual(orden.state, 'cancel')

    def test_el_equipo_no_anula_con_dinero_pide_a_gerencia(self):
        orden, factura = self.facturada(pagada=True)
        w = self.anular_wizard(orden, usuario=self.vendedora)
        self.assertIn('Gerencia', w.bloqueo)
        with self.assertRaises(UserError):
            w.action_confirmar()
        w.action_pedir_a_gerencia()
        self.assertIn('Se pidió anular o corregir', self.mensajes(orden))
        self.assertTrue(orden.activity_ids.filtered(lambda a: a.summary == 'Devolver, cambiar o anular'))
        self.assertEqual(orden.state, 'sale', 'no se tocó nada')

    def test_una_venta_ya_anulada_no_se_anula_dos_veces(self):
        orden = self.pedido()
        self.anular_wizard(orden).action_confirmar()
        self.assertIn('ya está anulada', self.anular_wizard(orden).bloqueo)
