"""Tilopay y Yappy con abono: el monto cobrado es EXACTAMENTE el congelado; lo raro se rechaza o queda para revisión.
Cifras de PRUEBA: producto $100 + ITBMS 7% + envío; abono de prueba $20 por unidad."""
from odoo import Command
from odoo.addons.dcasa_pago_tilopay.models import tilopay_api as tapi
from odoo.addons.dcasa_pago_tilopay.tests.common import SimuladorTilopay
from odoo.addons.dcasa_pago_tilopay.tests.common import entorno as entorno_tilopay
from odoo.addons.dcasa_pago_yappy.models import yappy_api
from odoo.addons.dcasa_pago_yappy.tests.common import CELULAR, YappyFalso, aviso_de
from odoo.addons.dcasa_pago_yappy.tests.common import entorno as entorno_yappy
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger

from .comun import AbonoComun


class PasarelasComun(AbonoComun):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_abono()
        cls.tilopay = cls.env.ref('dcasa_pago_tilopay.payment_provider_tilopay')
        cls.yappy = cls.env.ref('dcasa_pago_yappy.payment_provider_yappy')

    def setUp(self):
        super().setUp()
        tapi.olvidar_tokens()
        self.addCleanup(tapi.olvidar_tokens)
        tapi.olvidar_movimientos()
        self.addCleanup(tapi.olvidar_movimientos)
        self.addCleanup(entorno_tilopay().start().stop)
        self.addCleanup(entorno_yappy().start().stop)

    def abono_elegido(self, cantidad=1):
        orden = self.pedido(cantidad=cantidad)
        orden._dcasa_abono_elegir('abono', acepta=True)
        return orden

    def tx_tilopay(self, orden, monto):
        return self.env['payment.transaction'].create({
            'provider_id': self.tilopay.id, 'payment_method_id': self.tilopay.payment_method_ids[:1].id,
            'amount': monto, 'currency_id': orden.currency_id.id, 'partner_id': orden.partner_invoice_id.id,
            'operation': 'online_redirect', 'sale_order_ids': [Command.set(orden.ids)]})

    def tx_yappy(self, orden, monto):
        return self.env['payment.transaction'].create({
            'provider_id': self.yappy.id, 'payment_method_id': self.yappy.payment_method_ids[:1].id,
            'amount': monto, 'currency_id': orden.currency_id.id, 'partner_id': orden.partner_invoice_id.id,
            'operation': 'online_direct', 'sale_order_ids': [Command.set(orden.ids)]})

    def pagar_con_tilopay(self, orden, monto, aprobado=None):
        tx = self.tx_tilopay(orden, monto)
        with SimuladorTilopay() as t:
            tx._get_processing_values()
            t.aprobar(tx.dcasa_tilopay_orden, monto if aprobado is None else aprobado)
            tx._dcasa_tilopay_confirmar('retorno')
        tx._post_process()
        return tx

    def pagar_con_yappy(self, orden, monto):
        tx = self.tx_yappy(orden, monto)
        with YappyFalso():
            tx._get_processing_values()
            tx._dcasa_yappy_iniciar(CELULAR)
        aviso, _m = yappy_api.verificar_aviso(yappy_api.credenciales(), aviso_de(tx.dcasa_yappy_orden, 'E'))
        tx._dcasa_yappy_aplicar_aviso(aviso)
        tx._post_process()
        return tx


@tagged('post_install', '-at_install')
class TestTilopayConAbono(PasarelasComun, TransactionCase):

    def test_abono_con_tilopay_cobra_exactamente_el_abono_y_deja_abono_recibido(self):
        orden = self.abono_elegido()
        total = orden.amount_total
        tx = self.tx_tilopay(orden, 20.0)
        with SimuladorTilopay() as t:
            tx._get_processing_values()
            self.assertEqual(t.rutas(tapi.RUTA_PAGO)[0][1]['amount'], '20.00')
            t.aprobar(tx.dcasa_tilopay_orden, 20.0)
            tx._dcasa_tilopay_confirmar('retorno')
        tx._post_process()
        self.assertEqual(tx.state, 'done')
        self.assertEqual(orden.state, 'sale')
        self.assertTrue(orden.dcasa_abono_recibido_el)
        self.assertTrue(orden.dcasa_contra_entrega)
        self.assertTrue(orden.dcasa_contra_entrega_por_confirmar)
        self.assertEqual(orden._dcasa_por_cobrar(), round(total - 20.0, 2), 'el saldo se cobra al entregar')
        self.assertEqual(orden.dcasa_abono_estado_texto, 'Abono recibido')
        self.assertIn('Abono recibido', ' '.join(orden.message_ids.mapped(lambda m: str(m.body))))

    def test_el_total_con_abono_elegido_no_cuadra(self):
        orden = self.abono_elegido()
        tx = self.tx_tilopay(orden, orden.amount_total)
        with SimuladorTilopay(), self.assertRaises(ValidationError) as cm:
            tx._get_processing_values()
        self.assertIn('el monto a pagar ya no es el mismo', str(cm.exception))

    def test_un_centavo_de_mas_o_de_menos_se_rechaza(self):
        orden = self.abono_elegido()
        for monto in (19.99, 20.01):
            with self.subTest(monto=monto), SimuladorTilopay(), self.assertRaises(ValidationError):
                self.tx_tilopay(orden, monto)._get_processing_values()

    def test_sin_abono_elegido_un_monto_parcial_se_rechaza(self):
        orden = self.pedido(cantidad=1)
        with SimuladorTilopay(), self.assertRaises(ValidationError):
            self.tx_tilopay(orden, 20.0)._get_processing_values()

    def test_pago_completo_sigue_igual(self):
        orden = self.pedido(cantidad=1)
        tx = self.pagar_con_tilopay(orden, orden.amount_total)
        self.assertEqual((tx.state, orden.state), ('done', 'sale'))
        self.assertFalse(orden.dcasa_abono_recibido_el)
        self.assertEqual(orden._dcasa_por_cobrar(), 0.0)

    def test_el_carrito_cambia_antes_de_abrir_la_pagina_no_cobra(self):
        orden = self.abono_elegido()
        orden.order_line[:1].product_uom_qty = 2
        with SimuladorTilopay() as t, self.assertRaises(ValidationError):
            self.tx_tilopay(orden, 20.0)._get_processing_values()
        self.assertEqual(t.rutas(tapi.RUTA_PAGO), [], 'ni una llamada a Tilopay: no se cobró nada')

    @mute_logger('odoo.addons.dcasa_pago_tilopay.models.payment_transaction')
    def test_el_carrito_cambia_mientras_paga_no_confirma_el_pedido(self):
        orden = self.abono_elegido()
        tx = self.tx_tilopay(orden, 20.0)
        with SimuladorTilopay() as t:
            tx._get_processing_values()
            orden.order_line[:1].product_uom_qty = 3          # cambió el pedido con la página de pago abierta
            t.aprobar(tx.dcasa_tilopay_orden, 20.0)
            tx._dcasa_tilopay_confirmar('retorno')
        tx._post_process()
        self.assertNotEqual(orden.state, 'sale', 'un cobro de otro monto NUNCA confirma el pedido solo')
        self.assertFalse(orden.dcasa_abono_recibido_el)

    @mute_logger('odoo.addons.dcasa_pago_tilopay.models.payment_transaction')
    def test_tilopay_cobra_otro_monto_que_el_pedido_no_confirma(self):
        orden = self.abono_elegido()
        tx = self.tx_tilopay(orden, 20.0)
        with SimuladorTilopay() as t:
            tx._get_processing_values()
            t.aprobar(tx.dcasa_tilopay_orden, 5.0)           # la pasarela dice $5.00
            tx._dcasa_tilopay_confirmar('retorno')
        tx._post_process()
        self.assertNotEqual(orden.state, 'sale')
        self.assertFalse(orden.dcasa_abono_recibido_el)

    def test_saldo_por_pasarela_despues_del_abono(self):
        orden = self.abono_elegido()
        self.pagar_con_tilopay(orden, 20.0)
        saldo = round(orden.amount_total - 20.0, 2)
        self.assertEqual(orden._dcasa_monto_a_cobrar_ahora(), saldo)
        tx = self.tx_tilopay(orden, saldo)
        with SimuladorTilopay():
            tx._get_processing_values()                      # no lanza: el saldo cuadra
        with SimuladorTilopay(), self.assertRaises(ValidationError):
            self.tx_tilopay(orden, orden.amount_total)._get_processing_values()

    @mute_logger('odoo.addons.dcasa_pago_tilopay.models.payment_transaction')
    def test_carrera_dos_pagos_de_abono_no_cuentan_dos_veces(self):
        orden = self.abono_elegido()
        tx1, tx2 = self.tx_tilopay(orden, 20.0), self.tx_tilopay(orden, 20.0)
        with SimuladorTilopay() as t:
            tx1._get_processing_values()
            tx2._get_processing_values()
            t.aprobar(tx1.dcasa_tilopay_orden, 20.0)
            t.aprobar(tx2.dcasa_tilopay_orden, 20.0)
            tx1._dcasa_tilopay_confirmar('retorno')
            tx2._dcasa_tilopay_confirmar('retorno')
        tx1._post_process()
        tx2._post_process()
        self.assertTrue(orden.dcasa_abono_recibido_el)
        # El primero es el abono; el segundo ($20 de nuevo cuando ya solo cuadra el saldo) NO se da por bueno: queda en
        # «error» para que una persona lo revise y lo devuelva.
        self.assertEqual((tx1.state, tx2.state), ('done', 'error'))
        self.assertEqual(orden._dcasa_abono_pagado_por_otros(), 20.0)

    def test_cobro_repetido_de_la_misma_transaccion_no_duplica(self):
        orden = self.abono_elegido()
        tx = self.pagar_con_tilopay(orden, 20.0)
        recibido = orden.dcasa_abono_recibido_el
        tx._post_process()
        with SimuladorTilopay() as t:
            t.aprobar(tx.dcasa_tilopay_orden, 20.0)
            tx._dcasa_tilopay_confirmar('aviso')
        self.assertEqual(orden.dcasa_abono_recibido_el, recibido)
        self.assertEqual(len(orden.transaction_ids.filtered(lambda x: x.state == 'done')), 1)
        self.assertEqual(len(orden.activity_ids.filtered(lambda a: 'Abono recibido' in (a.summary or ''))), 1)

    @mute_logger('odoo.addons.dcasa_pago_tilopay.models.payment_transaction')
    def test_pedido_cancelado_con_cobro_que_llega_no_se_confirma(self):
        orden = self.abono_elegido()
        tx = self.tx_tilopay(orden, 20.0)
        with SimuladorTilopay() as t:
            tx._get_processing_values()
            orden._action_cancel()
            t.aprobar(tx.dcasa_tilopay_orden, 20.0)
            tx._dcasa_tilopay_confirmar('retorno')
        tx._post_process()
        self.assertEqual(orden.state, 'cancel')

    def test_cancelar_con_abono_recibido_deja_nota_y_tarea(self):
        orden = self.abono_elegido()
        self.pagar_con_tilopay(orden, 20.0)
        orden._action_cancel()
        notas = ' '.join(orden.message_ids.mapped(lambda m: str(m.body)))
        self.assertIn('NO devuelve el abono solo', notas)
        self.assertTrue(orden.activity_ids.filtered(lambda a: 'anulado con abono' in (a.summary or '')))

    def test_con_abono_solo_se_ofrecen_tilopay_y_yappy(self):
        orden = self.abono_elegido()
        codigos = set(self.ofrecidos(orden).mapped('code'))
        self.assertTrue(codigos <= {'tilopay', 'yappy'}, codigos)
        self.assertNotIn('custom', codigos)


@tagged('post_install', '-at_install')
class TestYappyConAbono(PasarelasComun, TransactionCase):

    def test_abono_con_yappy_cobra_el_abono_y_queda_abono_recibido(self):
        orden = self.abono_elegido()
        tx = self.tx_yappy(orden, 20.0)
        with YappyFalso() as y:
            tx._get_processing_values()
            tx._dcasa_yappy_iniciar(CELULAR)
            self.assertEqual(y.ultima_orden()['total'], '20.00')
        aviso, _m = yappy_api.verificar_aviso(yappy_api.credenciales(), aviso_de(tx.dcasa_yappy_orden, 'E'))
        tx._dcasa_yappy_aplicar_aviso(aviso)
        tx._post_process()
        self.assertEqual((tx.state, orden.state), ('done', 'sale'))
        self.assertTrue(orden.dcasa_abono_recibido_el)
        self.assertEqual(orden._dcasa_por_cobrar(), round(orden.amount_total - 20.0, 2))

    def test_yappy_rechaza_el_total_y_un_centavo_de_mas(self):
        orden = self.abono_elegido()
        for monto in (orden.amount_total, 20.01, 19.99):
            with self.subTest(monto=monto), YappyFalso() as y, self.assertRaises(ValidationError):
                self.tx_yappy(orden, monto)._get_processing_values()
            self.assertEqual(y.rutas(), [])

    def test_yappy_sin_abono_elegido_rechaza_un_monto_parcial(self):
        orden = self.pedido(cantidad=1)
        with YappyFalso(), self.assertRaises(ValidationError):
            self.tx_yappy(orden, 20.0)._get_processing_values()

    def test_yappy_pago_completo_sigue_igual(self):
        orden = self.pedido(cantidad=1)
        tx = self.pagar_con_yappy(orden, orden.amount_total)
        self.assertEqual((tx.state, orden.state), ('done', 'sale'))

    def test_chofer_solo_despues_de_que_una_persona_confirma(self):
        orden = self.abono_elegido()
        self.pagar_con_yappy(orden, 20.0)
        Entrega = self.env['dcasa.chofer.entrega']
        self.assertFalse(orden._dcasa_abono_libera_al_chofer(), 'sin persona que confirme no sale')
        self.assertFalse(Entrega._pedido_liberado_por_pago(orden, 'otro'))
        self.assertTrue(Entrega._pedido_liberado_por_pago(orden, 'pagada'), 'pagado completo sigue saliendo')
        orden.with_user(self.equipo).action_dcasa_confirmar_contra_entrega()
        self.assertTrue(orden._dcasa_abono_libera_al_chofer())
        self.assertTrue(Entrega._pedido_liberado_por_pago(orden, 'otro'))


@tagged('post_install', '-at_install')
class TestMediosQueSeNombran(PasarelasComun, TransactionCase):
    """No se le ofrece tarjeta al cliente si no hay un proveedor de tarjeta encendido (el dueño, 2026-12-31)."""

    def test_solo_nombra_lo_que_esta_encendido(self):
        orden = self.abono_elegido()
        self.assertEqual(orden._dcasa_abono_medios(orden.company_id), 'tarjeta o Yappy')
        self.tilopay.state = 'disabled'
        self.assertEqual(orden._dcasa_abono_medios(orden.company_id), 'Yappy')
        transferencia = self.env['payment.provider'].search(
            [('code', 'not in', ('tilopay', 'yappy')), ('state', '!=', 'disabled')], limit=1)
        if transferencia:
            tx = self.env['payment.transaction'].create({
                'provider_id': transferencia.id, 'payment_method_id': transferencia.payment_method_ids[:1].id,
                'amount': orden.dcasa_abono_monto, 'currency_id': orden.currency_id.id,
                'partner_id': orden.partner_invoice_id.id, 'operation': 'online_redirect',
                'sale_order_ids': [Command.set(orden.ids)]})
            with self.assertRaisesRegex(ValidationError, 'solo con Yappy'):
                tx._get_processing_values()
        self.tilopay.state = 'test'
        self.yappy.is_published = False
        self.assertEqual(orden._dcasa_abono_medios(orden.company_id), 'tarjeta')

