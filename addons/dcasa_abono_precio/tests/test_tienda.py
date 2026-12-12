"""La ruta de pago de la tienda con un visitante que manda la petición a mano (el navegador no es de confianza)."""
from odoo.addons.dcasa_pago_tilopay.tests.common import SimuladorTilopay
from odoo.addons.dcasa_pago_tilopay.tests.common import entorno as entorno_tilopay
from odoo.addons.dcasa_pago_yappy.tests.common import YappyFalso
from odoo.addons.dcasa_pago_yappy.tests.common import entorno as entorno_yappy
from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, tagged
from odoo.tests.common import JsonRpcException
from odoo.tools import mute_logger

from .comun import AbonoComun


@tagged('post_install', '-at_install')
class TestRutaDePagoConAbono(AbonoComun, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_abono()
        cls.tilopay = cls.env.ref('dcasa_pago_tilopay.payment_provider_tilopay')
        cls.yappy = cls.env.ref('dcasa_pago_yappy.payment_provider_yappy')

    def setUp(self):
        super().setUp()
        self.addCleanup(entorno_tilopay().start().stop)
        self.addCleanup(entorno_yappy().start().stop)

    def ruta(self, orden, proveedor, monto, flow='redirect'):
        self.env.flush_all()
        datos = {
            'access_token': orden.sudo()._portal_ensure_token(), 'provider_id': proveedor.id,
            'payment_method_id': proveedor.payment_method_ids[:1].id, 'token_id': None, 'amount': monto,
            'flow': flow, 'tokenization_requested': False, 'landing_route': '/shop/payment/validate'}
        with mute_logger('odoo.http'):
            return self.make_jsonrpc_request(f'/shop/payment/transaction/{orden.id}', datos)

    def test_abono_exacto_por_tilopay_crea_una_transaccion_de_20(self):
        orden = self.pedido(cantidad=1)
        orden._dcasa_abono_elegir('abono', acepta=True)
        with SimuladorTilopay():
            self.ruta(orden, self.tilopay, 20.0)
        self.assertEqual(orden.transaction_ids.mapped('amount'), [20.0])

    def test_el_visitante_no_puede_cambiar_el_monto_del_abono(self):
        orden = self.pedido(cantidad=1)
        orden._dcasa_abono_elegir('abono', acepta=True)
        for proveedor in (self.tilopay, self.yappy):
            for monto in (0.01, 19.99, 20.01, orden.amount_total, -20.0, 0.0):
                with self.subTest(proveedor=proveedor.code, monto=monto), SimuladorTilopay(), YappyFalso(), \
                        self.assertRaises(JsonRpcException):
                    self.ruta(orden, proveedor, monto)
        self.assertFalse(orden.transaction_ids)

    def test_sin_abono_elegido_el_visitante_no_paga_un_monto_parcial(self):
        orden = self.pedido(cantidad=1)
        for proveedor in (self.tilopay, self.yappy):
            with self.subTest(proveedor=proveedor.code), SimuladorTilopay(), YappyFalso(), \
                    self.assertRaises(JsonRpcException):
                self.ruta(orden, proveedor, 20.0)
        self.assertFalse(orden.transaction_ids)

    def test_con_abono_no_se_acepta_otro_proveedor(self):
        orden = self.pedido(cantidad=1)
        orden._dcasa_abono_elegir('abono', acepta=True)
        with self.assertRaises(JsonRpcException):
            self.ruta(orden, self.proveedor, 20.0, flow='direct')
        self.assertFalse(orden.transaction_ids)

    def test_el_visitante_no_puede_escribir_el_abono_por_rpc(self):
        orden = self.pedido(cantidad=1)
        with self.assertRaises(JsonRpcException), mute_logger('odoo.http'):
            self.make_jsonrpc_request('/web/dataset/call_kw/sale.order/write', {
                'model': 'sale.order', 'method': 'write', 'args': [[orden.id], {'dcasa_abono_monto': 1.0}],
                'kwargs': {}})
        self.assertEqual(orden.dcasa_abono_monto, 0.0)

    def test_con_abono_el_portal_tampoco_acepta_otro_proveedor(self):
        """La ruta del portal («Mi cuenta» / enlace del pedido) no pasa por la tienda: el modelo lo vuelve a exigir."""
        orden = self.pedido(cantidad=1)
        orden._dcasa_abono_elegir('abono', acepta=True)
        tx = self.env['payment.transaction'].create({
            'provider_id': self.proveedor.id, 'payment_method_id': self.proveedor.payment_method_ids[:1].id,
            'amount': 20.0, 'currency_id': orden.currency_id.id, 'partner_id': orden.partner_invoice_id.id,
            'operation': 'online_direct', 'sale_order_ids': [Command.set(orden.ids)]})
        with self.assertRaises(ValidationError):
            tx._get_processing_values()
