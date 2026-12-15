"""El dinero que cobra el chofer: abono por la web + saldo en efectivo al entregar (ITBMS y envío dentro del saldo), la
rendición que lo pasa a Caja y la devolución de un cobro del chofer (primero se corrige el libro, después se reembolsa).
Cifras de prueba: 1 × $100 + ITBMS 7 % + envío $5 = $112 con $20 de abono."""
from odoo.addons.dcasa_pedidos.tests.comun_acciones import AccionesComun
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestCobroDelChofer(AccionesComun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cuenta = cls.env['account.account'].create({
            'code': 'ZZ2201', 'name': 'Envíos por pagar (prueba)', 'account_type': 'liability_current'})
        cuenta_itbms = cls.env['account.account'].create({
            'code': 'ZZ2202', 'name': 'ITBMS por pagar (prueba)', 'account_type': 'liability_current'})
        for rep in (cls.itbms.invoice_repartition_line_ids | cls.itbms.refund_repartition_line_ids).filtered(
                lambda r: r.repartition_type == 'tax'):
            rep.account_id = cuenta_itbms
        cls.transp = cls.env['dcasa.transportista'].create({'name': 'Chofer cobro prueba', 'tipo': 'externo'})
        cls.cuenta_itbms = cuenta_itbms

    def libro(self, orden):
        movs = self.env['dcasa.efectivo.movimiento'].sudo().search([('order_id', '=', orden.id)])
        cobrado = sum(movs.filtered(lambda m: m.tipo == 'cobrado').mapped('monto'))
        entregado = sum(movs.filtered(lambda m: m.tipo == 'entregado').mapped('monto'))
        return round(cobrado, 2), round(entregado, 2)

    def saldo(self, cuenta):
        return round(sum(self.env['account.move.line'].search([
            ('account_id', '=', cuenta.id), ('parent_state', '=', 'posted')]).mapped('balance')), 2)

    def abono_y_saldo_con_chofer(self):
        orden = self.abono_elegido()
        self.assertEqual(orden.amount_total, 112.0)
        self.pagar_con_yappy(orden, 20.0)
        orden.with_user(self.equipo).action_dcasa_confirmar_contra_entrega()
        self.salida(orden).dcasa_transportista_id = self.transp
        self.despachar(self.salida(orden))
        return orden

    def test_abono_mas_saldo_en_efectivo_cuadra_con_itbms_y_envio(self):
        self.company._dcasa_envio_por_pagar_poner(
            self.cuenta, self.env['res.partner'].create({'name': 'Chofer de siempre'}),
            self.env['account.journal'].search([('type', '=', 'cash'), ('company_id', '=', self.company.id)], limit=1))
        orden = self.abono_y_saldo_con_chofer()
        Mov = self.env['dcasa.efectivo.movimiento'].with_user(self.caja)
        self.assertEqual(orden._dcasa_debia_en_efectivo(), 92.0, 'el chofer cobra el saldo: total menos el abono')
        Mov._registrar(self.salida(orden), 'cobrado', 92.0)
        self.assertEqual(self.libro(orden), (92.0, 0.0), 'el chofer tiene 92 por rendir')
        factura = self.facturar(orden)
        self.assertAlmostEqual(factura.amount_total, 112.0, places=2)
        self.assertAlmostEqual(factura.dcasa_envio_signed, 5.0, places=2)
        self.assertEqual(round(factura.amount_tax, 2), 7.0)
        self.assertEqual(self.saldo(self.cuenta), -5.0, 'el envío del saldo y del abono es del chofer, no es venta')
        # El abono de la web ya está aplicado; el saldo se aplica cuando el chofer rinde.
        antes = factura.amount_residual
        Mov._registrar(self.salida(orden), 'entregado', 92.0)
        self.pagar(factura, antes)
        self.assertEqual(factura.payment_state, 'paid')
        pagos = self.env['account.payment'].search([('payment_type', '=', 'inbound'),
                                                    ('partner_id', '=', orden.partner_id.id)])
        self.assertAlmostEqual(sum(pagos.mapped('amount')), 112.0, places=2, msg='abono + saldo = total, sin duplicar')
        self.assertEqual(self.libro(orden), (92.0, 92.0))
        cuadre = {ln['codigo']: ln for ln in self.env['dcasa.cuadre']._cuadre(factura.date, factura.date)}
        self.assertTrue(cuadre['asientos']['ok'])
        self.assertTrue(cuadre['clientes']['ok'])
        self.assertTrue(cuadre['rendir']['ok'])

    def test_devolver_un_cobro_del_chofer_primero_corrige_el_libro(self):
        orden = self.abono_y_saldo_con_chofer()
        Mov = self.env['dcasa.efectivo.movimiento'].with_user(self.caja)
        cobro = Mov._registrar(self.salida(orden), 'cobrado', 92.0)
        factura = self.facturar(orden)
        self.pagar(factura, factura.amount_residual)
        asistente = self.reembolsar(orden, motivo='Se devolvió completo')
        with self.assertRaises(UserError):
            asistente.action_confirmar()                       # con efectivo del chofer anotado no se reembolsa
        self.env['dcasa.efectivo.movimiento'].with_user(self.caja).browse(cobro.id).action_corregir('El cliente lo '
                                                                                                    'devolvió')
        self.assertEqual(self.libro(orden), (0.0, 0.0), 'el chofer ya no tiene nada por rendir')
        self.reembolsar(orden, motivo='Se devolvió completo').action_confirmar()
        nota = self.notas(orden)
        self.assertAlmostEqual(sum(nota.mapped('amount_total')), 112.0, places=2)
        docs = orden.invoice_ids | nota
        self.env.flush_all()
        self.assertAlmostEqual(self.por_cobrar_del_cliente(orden), sum(docs.mapped('amount_residual_signed')), places=2)
