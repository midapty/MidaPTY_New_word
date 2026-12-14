# ruff: noqa: E501
"""«Devolver o cambiar»: la devolución con su dinero, el cambio de producto, el plazo de la dueña, los permisos y que
TODO cuadre en contabilidad (nota de crédito, pagos, existencias, ventas sin envío)."""
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, TransactionCase, tagged

from .comun import TOTAL, SencillezComun


@tagged('post_install', '-at_install')
class TestDevolver(SencillezComun, TransactionCase):

    def pagada_y_entregada(self):
        orden, factura = self.facturada(pagada=True)
        self.entregada(orden)
        return orden, factura

    def test_devolver_una_unidad_con_dinero_cuadra_todo(self):
        orden, factura = self.pagada_y_entregada()
        cliente = orden.partner_id
        stock0 = self.stock_de(self.producto)
        ventas0 = self.ventas_netas(cliente)
        self.assertEqual(ventas0, 200.0, 'las ventas no cuentan el envío ($5)')
        w = self.devolver_wizard(orden, productos={self.producto: 1.0})
        self.assertEqual((w.total_nota, w.dinero, w.se_devuelve), (107.0, 107.0, 107.0))
        self.assertFalse(w.bloqueo)
        self.assertIn('Reembolso pendiente', w.resumen)
        w.action_confirmar()
        nota = self.notas(orden)
        fila = orden.dcasa_reembolso_ids
        self.assertEqual((nota.amount_total, nota.state, fila.estado, fila.monto_dinero), (107.0, 'posted', 'por_devolver', 107.0))
        self.assertEqual(orden.dcasa_reembolso_por_hacer, 107.0)
        self.assertEqual(self.stock_de(self.producto), stock0 + 1.0, 'el producto volvió a la bodega')
        self.assertEqual(self.ventas_netas(cliente), 100.0, 'baja la venta de lo devuelto y el envío no se mueve')
        self.assertEqual(factura.dcasa_envio_signed, 5.0)
        self.assertEqual(nota.dcasa_envio_signed, 0.0, 'la nota no lleva envío')
        self.assertIn('Devolución', self.mensajes(orden))
        # Gerencia da el dinero por devuelto y todo queda en cero.
        self.asistente('dcasa.pedido.devuelto', self.gerencia, orden, diario_id=self.efectivo.id,
                       referencia='R-1').action_confirmar()
        self.assertEqual((fila.estado, orden.dcasa_reembolso_por_hacer, nota.amount_residual), ('devuelto', 0.0, 0.0))
        self.assertEqual(self.por_cobrar_del_cliente(orden), 0.0)
        self.assertEqual(self.dinero_neto(), TOTAL - 107.0)
        self.assertEqual(self.cuadre(), [])

    def test_devolver_todo_no_devuelve_el_envio_si_la_duena_no_lo_pide(self):
        orden, factura = self.pagada_y_entregada()
        w = self.devolver_wizard(orden, productos='todo')
        self.assertNotIn('Envío', ' '.join(w.linea_ids.mapped('linea_id.name')), 'el envío no es una línea a devolver')
        self.assertEqual(w.total_nota, 214.0)
        w.action_confirmar()
        self.assertEqual(self.notas(orden).amount_total, 214.0)
        self.assertEqual(self.ventas_netas(orden.partner_id), 0.0)
        self.assertEqual(self.cuadre(), [])

    def test_si_la_duena_lo_pide_se_devuelve_tambien_el_envio(self):
        orden, factura = self.pagada_y_entregada()
        self.env['dcasa.devolucion.politica']._de_la_empresa().reembolsar_envio = True
        w = self.devolver_wizard(orden, productos='todo')
        self.assertEqual(w.total_nota, TOTAL)
        w.action_confirmar()
        self.assertEqual(self.notas(orden).amount_total, TOTAL)
        self.assertEqual(self.cuadre(), [])

    def test_sin_pagar_la_nota_solo_baja_lo_que_debia(self):
        orden, factura = self.facturada()
        w = self.devolver_wizard(orden, productos={self.producto: 1.0})
        self.assertEqual((w.dinero, w.se_devuelve), (0.0, 0.0))
        w.action_confirmar()
        self.assertEqual(factura.amount_residual, TOTAL - 107.0)
        self.assertEqual(orden.dcasa_reembolso_ids.estado, 'sin_dinero')
        self.assertEqual(self.dinero_neto(), 0.0)
        self.assertEqual(self.cuadre(), [])

    def test_el_dinero_ahora_pide_referencia_y_queda_devuelto(self):
        orden, factura = self.pagada_y_entregada()
        w = self.devolver_wizard(orden, productos={self.producto: 1.0}, dinero_cuando='ahora')
        self.assertIn('referencia', w.bloqueo)
        with self.assertRaises(UserError):
            w.action_confirmar()
        w.write({'diario_id': self.efectivo.id, 'referencia': 'Recibo 55'})
        w.action_confirmar()
        fila = orden.dcasa_reembolso_ids
        self.assertEqual((fila.estado, orden.dcasa_reembolso_por_hacer), ('devuelto', 0.0))
        self.assertEqual(self.dinero_neto(), TOTAL - 107.0)
        self.assertEqual(self.cuadre(), [])

    def test_producto_danado_no_vuelve_pero_hay_que_confirmarlo(self):
        orden, factura = self.pagada_y_entregada()
        stock0 = self.stock_de(self.producto)
        danado = self.env.ref('dcasa_sencillez.motivo_danado')
        w = self.devolver_wizard(orden, productos={self.producto: 1.0}, motivo_id=danado.id)
        w._onchange_motivo_id()
        self.assertFalse(w.devolver_stock, 'el motivo «danado» propone que no vuelve')
        self.assertIn('NO vuelve', w.bloqueo)
        w.sin_devolver_ok = True
        self.assertFalse(w.bloqueo)
        w.action_confirmar()
        self.assertEqual(self.stock_de(self.producto), stock0, 'no volvió a la bodega')
        self.assertEqual(self.cuadre(), [])

    def test_no_se_devuelve_mas_de_lo_que_se_compro_ni_dos_veces(self):
        orden, factura = self.pagada_y_entregada()
        self.devolver_wizard(orden, productos={self.producto: 1.0}).action_confirmar()
        de_mas = self.devolver_wizard(orden)
        de_mas.linea_ids.filtered(lambda ln: ln.producto_id == self.producto).write({'devolver': True, 'cantidad': 2.0})
        with self.assertRaises(UserError):
            de_mas.action_confirmar()
        w = self.devolver_wizard(orden, productos={self.producto: 1.0})
        w.action_confirmar()
        with self.assertRaisesRegex(UserError, 'ya se hizo'):
            w.action_confirmar()
        self.assertEqual(self.notas(orden).mapped('amount_total'), [107.0, 107.0])
        self.assertTrue(self.devolver_wizard(orden).bloqueo, 'ya no queda nada por devolver')
        self.assertEqual(self.cuadre(), [])

    # --- El cambio --------------------------------------------------------------------------------------------

    def test_cambio_parejo_el_pago_pasa_de_un_pedido_al_otro(self):
        orden, factura = self.pagada_y_entregada()
        cliente = orden.partner_id
        w = self.cambio_wizard(orden, {self.producto: 1.0}, {self.otro: 2.0})
        self.assertEqual((w.total_nota, w.total_cambio, w.paga_mas, w.se_devuelve), (107.0, 107.0, 0.0, 0.0))
        w.action_confirmar()
        nuevo = orden.dcasa_cambio_ids
        self.assertEqual(len(nuevo), 1)
        self.assertEqual((nuevo.state, nuevo.amount_total, nuevo.dcasa_cambio_origen_id), ('sale', 107.0, orden))
        factura_nueva = nuevo.invoice_ids
        self.assertEqual((factura_nueva.state, factura_nueva.amount_residual, factura_nueva.payment_state), ('posted', 0.0, 'paid'))
        nota = self.notas(orden)
        self.assertEqual((nota.amount_total, nota.amount_residual, nota.dcasa_cambio_de_id), (107.0, 0.0, orden))
        self.assertEqual(orden.dcasa_reembolso_ids.estado, 'sin_dinero')
        self.assertEqual(orden.dcasa_reembolso_por_hacer, 0.0)
        # El pedido nuevo NO queda «por cobrar»: lo cubrió lo que ya se había pagado.
        self.assertEqual((nuevo.dcasa_por_cobrar, nuevo.dcasa_cobrado), (0.0, 107.0))
        # Ni entró ni salió dinero nuevo: solo lo del primer pago.
        self.assertEqual(self.dinero_neto(), TOTAL)
        self.assertEqual(self.por_cobrar_del_cliente(orden), 0.0)
        # Ventas: 200 de antes − 100 devueltos + 100 del cambio; el envío ($5) sigue aparte.
        self.assertEqual(self.ventas_netas(cliente), 200.0)
        self.assertEqual(self.stock_de(self.otro), 8.0, 'se reservó lo nuevo')
        self.assertEqual(self.cuadre(), [])

    def test_cambio_por_algo_mas_caro_el_cliente_paga_la_diferencia(self):
        orden, factura = self.pagada_y_entregada()
        w = self.cambio_wizard(orden, {self.producto: 1.0}, {self.producto: 2.0})
        self.assertEqual((w.total_cambio, w.paga_mas, w.se_devuelve), (214.0, 107.0, 0.0))
        w.action_confirmar()
        nuevo = orden.dcasa_cambio_ids
        factura_nueva = nuevo.invoice_ids
        self.assertEqual(factura_nueva.amount_residual, 107.0)
        self.assertEqual((nuevo.dcasa_por_cobrar, nuevo.dcasa_cobrado), (107.0, 107.0))
        self.pagar(factura_nueva)
        self.assertEqual((factura_nueva.payment_state, nuevo.dcasa_por_cobrar), ('paid', 0.0))
        self.assertEqual(self.dinero_neto(), TOTAL + 107.0)
        self.assertEqual(self.por_cobrar_del_cliente(orden), 0.0)
        self.assertEqual(self.cuadre(), [])

    def test_cambio_por_algo_mas_barato_lo_que_sobra_queda_como_reembolso_pendiente(self):
        orden, factura = self.pagada_y_entregada()
        w = self.cambio_wizard(orden, {self.producto: 1.0}, {self.otro: 1.0})
        self.assertEqual((w.total_cambio, w.paga_mas, w.se_devuelve), (53.5, 0.0, 53.5))
        w.action_confirmar()
        fila = orden.dcasa_reembolso_ids
        self.assertEqual((fila.estado, fila.monto_dinero), ('por_devolver', 53.5))
        self.assertEqual(orden.dcasa_reembolso_por_hacer, 53.5)
        nuevo = orden.dcasa_cambio_ids
        self.assertEqual((nuevo.dcasa_por_cobrar, nuevo.invoice_ids.payment_state), (0.0, 'paid'))
        self.asistente('dcasa.pedido.devuelto', self.gerencia, orden, diario_id=self.efectivo.id,
                       referencia='R-2').action_confirmar()
        self.assertEqual(orden.dcasa_reembolso_por_hacer, 0.0)
        self.assertEqual(self.dinero_neto(), TOTAL - 53.5)
        self.assertEqual(self.por_cobrar_del_cliente(orden), 0.0)
        self.assertEqual(self.cuadre(), [])

    def test_cambio_de_una_factura_sin_pagar_cobra_el_pedido_nuevo_completo(self):
        orden, factura = self.facturada()
        self.entregada(orden)
        w = self.cambio_wizard(orden, {self.producto: 1.0}, {self.otro: 2.0})
        self.assertEqual((w.dinero, w.paga_mas), (0.0, 107.0))
        w.action_confirmar()
        nuevo = orden.dcasa_cambio_ids
        self.assertEqual(nuevo.invoice_ids.amount_residual, 107.0)
        self.assertEqual(factura.amount_residual, TOTAL - 107.0, 'la nota bajó lo que debía de la factura vieja')
        self.assertEqual(self.cuadre(), [])

    def test_cambio_pide_el_producto_nuevo(self):
        orden, factura = self.pagada_y_entregada()
        w = self.devolver_wizard(orden, productos={self.producto: 1.0}, resultado='cambio')
        self.assertIn('producto que el cliente se lleva', w.bloqueo)

    # --- Permisos, plazo y avisos --------------------------------------------------------------------------------

    def test_solo_gerencia_confirma_el_equipo_le_pide(self):
        orden, factura = self.pagada_y_entregada()
        for usuario in (self.vendedora, self.caja):
            w = self.devolver_wizard(orden, usuario=usuario, productos={self.producto: 1.0})
            self.assertFalse(w.puede_confirmar)
            with self.assertRaises(AccessError):
                w.action_confirmar()
        w = self.devolver_wizard(orden, usuario=self.vendedora, productos={self.producto: 1.0})
        w.action_pedir_a_gerencia()
        self.assertIn('Se pidió devolver o cambiar', self.mensajes(orden))
        actividades = orden.activity_ids.filtered(lambda a: a.summary == 'Devolver, cambiar o anular')
        self.assertTrue(actividades, 'Gerencia recibe el aviso')
        self.assertFalse(self.notas(orden), 'no se hizo nada contable')

    def test_los_botones_se_abren_desde_el_pedido_y_la_factura(self):
        orden, factura = self.pagada_y_entregada()
        accion = orden.with_user(self.vendedora).action_dcasa_devolver_cambiar()
        self.assertEqual((accion['res_model'], accion['context']['default_order_id']), ('dcasa.devolver.cambiar', orden.id))
        accion = factura.with_user(self.gerencia).action_dcasa_devolver_cambiar()
        w = self.env['dcasa.devolver.cambiar'].with_user(self.gerencia).with_context(**accion['context']).create({})
        self.assertEqual((w.order_id, w.factura_id), (orden, factura), 'desde la factura se encuentra el pedido')

    def test_plazo_vacio_no_frena_ni_avisa(self):
        orden, factura = self.pagada_y_entregada()
        self.salida(orden).sudo().date_done = fields.Datetime.now() - timedelta(days=400)
        w = self.devolver_wizard(orden, productos={self.producto: 1.0})
        self.assertFalse(w.bloqueo)
        self.assertNotIn('plazo', w.resumen)
        politica = self.env['dcasa.devolucion.politica']._de_la_empresa()
        self.assertEqual((politica.plazo_dias, politica.reembolsar_envio, politica.texto), (0, False, ''))

    def test_plazo_de_la_duena_avisa_o_bloquea(self):
        orden, factura = self.pagada_y_entregada()
        self.salida(orden).sudo().date_done = fields.Datetime.now() - timedelta(days=10)
        politica = self.env['dcasa.devolucion.politica']._de_la_empresa()
        politica.write({'plazo_dias': 5, 'plazo_modo': 'avisar'})
        w = self.devolver_wizard(orden, productos={self.producto: 1.0})
        self.assertFalse(w.bloqueo)
        self.assertIn('pasó el plazo', w.resumen)
        politica.plazo_modo = 'bloquear'
        w = self.devolver_wizard(orden, productos={self.producto: 1.0})
        self.assertIn('pasó el plazo', w.bloqueo)
        with self.assertRaises(UserError):
            w.action_confirmar()
        politica.plazo_dias = 30
        self.assertFalse(self.devolver_wizard(orden, productos={self.producto: 1.0}).bloqueo)

    def test_los_motivos_de_fabrica_son_una_propuesta(self):
        motivos = self.env['dcasa.devolucion.motivo'].search([])
        self.assertGreaterEqual(len(motivos), 4)
        self.assertTrue(all(motivos.filtered('es_propuesta')))
        self.assertTrue(self.env.ref('dcasa_sencillez.motivo_otro').pide_detalle)

    def test_pedido_sin_factura_manda_a_anular(self):
        orden = self.mostrador()
        w = self.devolver_wizard(orden)
        self.assertIn('Anular o corregir', w.bloqueo)


@tagged('post_install', '-at_install')
class TestDevolverComoElNavegador(SencillezComun, TransactionCase):

    def test_la_pantalla_guarda_y_devuelve_con_lo_que_manda_el_navegador(self):
        """Solo viajan los campos que la lista trae: la línea de la factura no puede faltar."""
        orden, factura = self.facturada(pagada=True)
        self.entregada(orden)
        contexto = dict(default_order_id=orden.id)
        with Form(self.env['dcasa.devolver.cambiar'].with_user(self.gerencia).with_context(**contexto)) as pantalla:
            pantalla.motivo_id = self.motivo
            self.assertTrue(pantalla.linea_ids._records)
            with pantalla.linea_ids.edit(0) as linea:
                linea.devolver = True
        asistente = pantalla.save()
        self.assertTrue(all(ln.linea_id for ln in asistente.linea_ids))
        self.assertTrue(any(ln.cantidad > 0 for ln in asistente.linea_ids), 'marcar «devuelve» pone la cantidad')
