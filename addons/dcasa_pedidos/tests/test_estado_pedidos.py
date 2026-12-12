"""El estado simple con pedidos REALES de prueba (contabilidad, pagos, entregas y abono de verdad, sin atajos): un
pedido de 2 × $100 + ITBMS 7 % + $5 de envío = $219.00 (un abono web de 1 unidad: $112.00 con $20 de abono)."""
from odoo import Command, fields
from odoo.addons.dcasa_abono_precio.tests.test_pasarelas import PasarelasComun
from odoo.addons.dcasa_cobro_entrega.tests.common import HttpCobro, Pasarelas
from odoo.tests import HttpCase, TransactionCase, tagged

TOTAL = 219.0


class Comun(PasarelasComun):
    """Ayudas: leer el estado DESDE LA COLUMNA GUARDADA (lo que ven los filtros), facturar, pagar, devolver."""

    def leer(self, orden):
        self.env.flush_all()
        self.env.cr.execute(
            'SELECT dcasa_estado_simple, dcasa_origen_web, dcasa_tiene_abono, dcasa_cobrado, dcasa_por_cobrar, '
            'dcasa_pago_pasarela, dcasa_reembolso_pendiente FROM sale_order WHERE id = %s', [orden.id])
        e, web, abono, cobrado, por_cobrar, pasarela, reembolso = self.env.cr.fetchone()
        self.assertEqual(e, orden.dcasa_estado_simple, 'la columna y el valor calculado dicen lo mismo')
        return {'estado': e, 'web': web, 'abono': abono, 'cobrado': float(cobrado), 'por_cobrar': float(por_cobrar),
                'pasarela': pasarela, 'reembolso_pendiente': reembolso}

    def facturar(self, orden):
        orden.sudo()._create_invoices()
        factura = orden.invoice_ids.filtered(lambda f: f.move_type == 'out_invoice')
        factura.action_post()
        return factura

    def pagar(self, documento, monto=None):
        valores = {} if monto is None else {'amount': monto}
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=documento.ids).create(valores).action_create_payments()

    def nota_de_credito(self, factura, cantidad=None):
        asistente = self.env['account.move.reversal'].with_context(
            active_model='account.move', active_ids=factura.ids).create({
                'journal_id': factura.journal_id.id, 'reason': 'Prueba de reembolso'})
        nota = self.env['account.move'].browse(asistente.refund_moves()['res_id'])
        if cantidad is not None:
            nota.invoice_line_ids.filtered(lambda linea: linea.display_type == 'product')[:1].quantity = cantidad
        nota.action_post()
        return nota

    def devolver(self, entrega, cantidad=None):
        asistente = self.env['stock.return.picking'].with_context(
            active_id=entrega.id, active_model='stock.picking').create({})
        for linea in asistente.product_return_moves:
            linea.quantity = linea.quantity if cantidad is None else cantidad
        devolucion = self.env['stock.picking'].browse(asistente.action_create_returns()['res_id'])
        self.despachar(devolucion)
        return devolucion

    def despachar(self, entrega, **contexto):
        for movimiento in entrega.move_ids:
            movimiento.quantity = movimiento.product_uom_qty if 'cantidad' not in contexto else contexto['cantidad']
        entrega.move_ids.picked = True
        contexto.pop('cantidad', None)
        return entrega.with_context(skip_sms=True, skip_backorder=True, **contexto).button_validate()

    def pagado_por_la_web(self, cantidad=2):
        orden = self.pedido(cantidad=cantidad)
        self.pagar_con_yappy(orden, orden.amount_total)
        return orden


@tagged('post_install', '-at_install')
class TestEstadoPedidos(Comun, TransactionCase):

    def test_cotizacion(self):
        orden = self.pedido()
        self.assertEqual(orden.amount_total, TOTAL)
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['web'], r['abono'], r['cobrado'], r['por_cobrar']),
                         ('por_pagar', True, False, 0.0, TOTAL))

    def test_pago_completo_por_la_web_y_entrega(self):
        orden = self.pagado_por_la_web()
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['cobrado'], r['por_cobrar'], r['pasarela'], r['web']),
                         ('por_enviar', TOTAL, 0.0, True, True))
        self.assertEqual(orden.dcasa_cobrado, orden._dcasa_ya_cobrado(), 'igual que «Cobrar al entregar»')
        self.despachar(self.salida(orden))
        self.assertEqual(self.leer(orden)['estado'], 'entregado')

    def test_contra_entrega_confirmar_despachar_y_cobrar(self):
        orden = self.pedido_confirmado()
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['cobrado'], r['por_cobrar']), ('por_pagar', 0.0, TOTAL), 'por confirmar')
        orden.with_user(self.equipo).action_dcasa_confirmar_contra_entrega()
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['por_cobrar']), ('por_enviar', TOTAL))
        self.assertEqual(r['por_cobrar'], orden.dcasa_cobrar_al_entregar, 'es lo que cobra el chofer')
        self.despachar(self.salida(orden))
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['por_cobrar']), ('entregado', TOTAL), 'entregado, falta cobrar')
        # Caja registra el cobro: factura y pago de verdad.
        self.pagar(self.facturar(orden))
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['cobrado'], r['por_cobrar']), ('entregado', TOTAL, 0.0))
        self.assertEqual(orden.dcasa_cobrar_al_entregar, 0.0)

    def test_abono_web_recibido_confirmado_y_entregado(self):
        orden = self.abono_elegido()
        total = orden.amount_total
        self.assertEqual(total, 112.0)
        self.assertEqual(self.leer(orden)['estado'], 'por_pagar', 'abono elegido, sin pagar')
        self.pagar_con_yappy(orden, 20.0)
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['abono'], r['cobrado'], r['por_cobrar'], r['pasarela']),
                         ('abono', True, 20.0, 92.0, True))
        orden.with_user(self.equipo).action_dcasa_confirmar_contra_entrega()
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['abono'], r['por_cobrar']), ('por_enviar', True, 92.0))
        self.assertEqual(r['por_cobrar'], orden.dcasa_cobrar_al_entregar)
        self.despachar(self.salida(orden))
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['abono'], r['por_cobrar']), ('entregado', True, 92.0))

    def test_abono_de_factura_en_mostrador(self):
        orden = self.pedido()
        orden.website_id = False
        orden.action_confirm()
        factura = self.facturar(orden)
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['web'], r['por_cobrar']), ('por_pagar', False, TOTAL))
        self.pagar(factura, 120.0)
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['abono'], r['cobrado'], r['por_cobrar'], r['pasarela']),
                         ('abono', True, 120.0, 99.0, False))
        self.assertEqual(factura.payment_state, 'partial')
        self.pagar(factura, 99.0)
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['abono'], r['cobrado'], r['por_cobrar']), ('por_enviar', False, TOTAL, 0.0))
        self.despachar(self.salida(orden))
        self.assertEqual(self.leer(orden)['estado'], 'entregado')

    def test_cancelado(self):
        orden = self.pedido()
        orden.action_confirm()
        orden._action_cancel()
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['por_cobrar']), ('cancelado', 0.0))

    def test_cancelado_con_cobro_sigue_mostrando_el_dinero(self):
        orden = self.pagado_por_la_web()
        orden._action_cancel()
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['cobrado'], r['por_cobrar']), ('cancelado', TOTAL, 0.0))

    def test_factura_cancelada_con_pago_sin_aplicar_no_cuenta(self):
        orden = self.pedido()
        orden.website_id = False
        orden.action_confirm()
        factura = self.facturar(orden)
        self.pagar(factura)
        self.assertEqual(self.leer(orden)['estado'], 'por_enviar')
        factura.button_draft()
        factura.button_cancel()
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['cobrado'], r['por_cobrar']), ('por_pagar', 0.0, TOTAL))

    # --- Reembolsos -------------------------------------------------------------------------------------------------

    def test_nota_de_credito_completa_es_reembolsado_y_queda_pendiente_hasta_pagarla(self):
        orden = self.pedido()
        orden.website_id = False
        orden.action_confirm()
        factura = self.facturar(orden)
        self.pagar(factura)
        nota = self.nota_de_credito(factura)
        self.assertEqual(nota.amount_total, TOTAL)
        self.assertIn(nota, orden.invoice_ids | factura.reversal_move_ids)
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['cobrado'], r['por_cobrar'], r['reembolso_pendiente']),
                         ('reembolsado', 0.0, 0.0, True))
        self.pagar(nota)
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['reembolso_pendiente']), ('reembolsado', False))

    def test_nota_de_credito_parcial_no_es_reembolsado(self):
        orden = self.pedido()
        orden.website_id = False
        orden.action_confirm()
        factura = self.facturar(orden)
        self.pagar(factura)
        nota = self.nota_de_credito(factura, cantidad=1)
        self.assertEqual(nota.amount_total, 112.0, '1 unidad con ITBMS ($107) + el envío ($5)')
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['cobrado'], r['por_cobrar'], r['abono'], r['reembolso_pendiente']),
                         ('por_enviar', 107.0, 0.0, False, True))

    def test_nota_de_credito_aplicada_a_una_factura_sin_pago_no_cuenta_como_cobro(self):
        orden = self.pedido()
        orden.website_id = False
        orden.action_confirm()
        factura = self.facturar(orden)
        self.nota_de_credito(factura)
        # La nota se concilia con la factura abierta: la factura queda «pagada» y no entró un centavo.
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['cobrado']), ('por_pagar', 0.0))

    def test_devolucion_de_la_pasarela_completa_es_reembolsado(self):
        orden = self.pagado_por_la_web()
        tx = orden.transaction_ids.filtered(lambda t: t.state == 'done')
        hija = tx._create_child_transaction(TOTAL, is_refund=True)
        hija._set_done()
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['cobrado'], r['por_cobrar']), ('reembolsado', 0.0, 0.0))

    def test_devolucion_parcial_de_la_pasarela_sigue_su_camino(self):
        orden = self.pagado_por_la_web()
        tx = orden.transaction_ids.filtered(lambda t: t.state == 'done')
        tx._create_child_transaction(19.0, is_refund=True)._set_done()
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['cobrado'], r['por_cobrar']), ('por_enviar', 200.0, 0.0))

    # --- Entrega ---------------------------------------------------------------------------------------------------

    def test_entrega_parcial_con_segunda_salida(self):
        orden = self.pagado_por_la_web()
        self.despachar(self.salida(orden), cantidad=1)
        salidas = self.salida(orden)
        self.assertEqual(len(salidas), 2, 'quedó una segunda salida por la unidad que falta')
        self.assertEqual(self.leer(orden)['estado'], 'parcial')
        self.despachar(salidas.filtered(lambda s: s.state != 'done'))
        self.assertEqual(self.leer(orden)['estado'], 'entregado')

    def test_entrega_cerrada_con_menos_de_lo_pedido_es_parcial(self):
        orden = self.pagado_por_la_web()
        salida = self.salida(orden)
        self.despachar(salida, cantidad=1, picking_ids_not_to_backorder=salida.ids)
        self.assertEqual(len(self.salida(orden)), 1)
        self.assertEqual(self.leer(orden)['estado'], 'parcial')

    def test_devolucion_completa_es_devuelto_y_parcial_sigue_entregado(self):
        orden = self.pagado_por_la_web()
        salida = self.salida(orden)
        self.despachar(salida)
        self.devolver(salida, cantidad=1)
        self.assertEqual(self.leer(orden)['estado'], 'entregado', 'volvió 1 de 2')
        self.devolver(salida, cantidad=1)
        r = self.leer(orden)
        self.assertEqual((r['estado'], r['cobrado']), ('devuelto', TOTAL), 'volvió todo y el dinero sigue')

    def test_en_camino_cuando_el_chofer_toma_el_pedido(self):
        orden = self.pagado_por_la_web()
        salida = self.salida(orden)
        chofer = self.env['dcasa.chofer'].sudo().create({'name': 'Chofer de prueba', 'celular': '6000-1111'})
        Entrega = self.env['dcasa.chofer.entrega'].sudo()
        entrega = Entrega.search([('order_id', '=', orden.id)], limit=1) or Entrega.create({
            'picking_id': salida.id, 'order_id': orden.id, 'company_id': orden.company_id.id})
        self.assertEqual(self.leer(orden)['estado'], 'por_enviar')
        entrega.write({'estado': 'tomada', 'chofer_id': chofer.id, 'tomada_el': fields.Datetime.now()})
        self.assertEqual(self.leer(orden)['estado'], 'en_camino')
        self.despachar(salida)
        self.assertEqual(self.leer(orden)['estado'], 'en_camino', 'salió, pero el chofer aún no marca la llegada')
        entrega.write({'estado': 'entregada'})
        self.assertEqual(self.leer(orden)['estado'], 'entregado')

    def test_una_orden_nueva_nace_con_estado(self):
        """El campo guardado nunca queda vacío: ni al crear una orden ni al confirmarla."""
        orden = self.env['sale.order'].create({'partner_id': self.cliente.id})
        self.assertEqual(self.leer(orden)['estado'], 'por_pagar')

    def test_las_lineas_nuevas_cambian_el_total_y_lo_que_falta(self):
        orden = self.pedido(cantidad=1)
        self.assertEqual(self.leer(orden)['por_cobrar'], 112.0)
        orden.write({'order_line': [Command.create({'product_id': self.producto.id, 'product_uom_qty': 1})]})
        self.assertEqual(self.leer(orden)['por_cobrar'], 219.0)


@tagged('post_install', '-at_install')
class TestCobroDelChofer(HttpCobro, HttpCase):
    """El cobro del chofer con Yappy (pasarela de mentira, sin dinero real): el estado lo ve como dinero cobrado."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_cobro()

    def test_cobro_con_yappy_del_chofer(self):
        self.encender()
        orden = self.asignar()
        self.como(self.uno)
        self.env.flush_all()
        self.env.cr.execute('SELECT dcasa_estado_simple, dcasa_cobrado, dcasa_por_cobrar FROM sale_order WHERE id=%s',
                            [orden.id])
        self.assertEqual(self.env.cr.fetchone(), ('por_enviar', 0, TOTAL))
        with Pasarelas():
            cobro = self.abrir_cobro(orden, 'yappy')
            self.aviso_yappy(cobro.transaction_id, 'E')
            self.env.invalidate_all()
            self.assertEqual(cobro.estado, 'pagado')
        self.env.flush_all()
        self.env.cr.execute(
            'SELECT dcasa_estado_simple, dcasa_cobrado, dcasa_por_cobrar, dcasa_pago_pasarela '
            'FROM sale_order WHERE id=%s',
            [orden.id])
        estado, cobrado, por_cobrar, pasarela = self.env.cr.fetchone()
        self.assertEqual((estado, float(cobrado), float(por_cobrar), pasarela), ('por_enviar', TOTAL, 0.0, True))
