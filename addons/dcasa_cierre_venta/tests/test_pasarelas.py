"""El premio por pagar antes con Tilopay y Yappy (simuladas): dos pestañas, el abono y el saldo. Cifras DE PRUEBA."""
from odoo.addons.dcasa_abono_precio.tests.test_pasarelas import PasarelasComun
from odoo.addons.dcasa_pago_tilopay.tests.common import SimuladorTilopay
from odoo.addons.dcasa_pago_yappy.tests.common import CELULAR, YappyFalso
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestPremioConPasarelas(PasarelasComun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.proveedor.write({'state': 'enabled', 'is_published': True})
        ajuste = cls.env['dcasa.impulso'].search([('website_id', '=', cls.website.id)]) \
            or cls.env['dcasa.impulso'].create({'website_id': cls.website.id})
        ajuste.write({'activo': True, 'usar_pago_adelantado': True, 'pago_adelantado_pct': 5})

    def exigir(self, exigido):
        self.env['ir.config_parameter'].set_param('dcasa_abono_precio.exigido', 'True' if exigido else False)

    def abierto(self):
        orden = self.pedido()
        self.completo = orden.amount_total
        orden._cierre_preparar_pago()
        self.con_premio = orden.amount_total
        self.assertLess(self.con_premio, self.completo)
        return orden

    def con_tilopay(self, orden, monto, mientras):
        """Abre el pago por ``monto``, pasa ``mientras`` en otra pestaña y lo termina de pagar."""
        tx = self.tx_tilopay(orden, monto)
        with SimuladorTilopay() as t:
            tx._get_processing_values()
            mientras()
            t.aprobar(tx.dcasa_tilopay_orden, monto)
            tx._dcasa_tilopay_confirmar('retorno')
        tx._post_process()
        return tx

    def otra_forma(self, orden, exigido):
        if exigido:
            orden._dcasa_abono_elegir('abono', acepta=True)
        else:
            orden._cierre_escoger_pago('entrega')

    def test_paga_todo_con_su_descuento_aunque_escogio_otra_cosa_en_otra_pestana(self):
        for exigido in (True, False):
            with self.subTest(exigido=exigido):
                self.exigir(exigido)
                orden = self.abierto()
                tx = self.con_tilopay(orden, self.con_premio, lambda o=orden, e=exigido: self.otra_forma(o, e))
                self.assertEqual((tx.state, orden.state), ('done', 'sale'))
                self.assertAlmostEqual(orden.amount_total, self.con_premio)
                self.assertEqual(orden._dcasa_por_cobrar(), 0)
                self.assertFalse(orden.dcasa_abono_elegido or orden.dcasa_contra_entrega)

    @mute_logger('odoo.addons.dcasa_pago_tilopay.models.payment_transaction')
    def test_si_ademas_cambio_los_productos_no_se_confirma_solo(self):
        for exigido in (True, False):
            with self.subTest(exigido=exigido):
                self.exigir(exigido)
                orden = self.abierto()

                def mientras(o=orden, e=exigido):
                    self.otra_forma(o, e)
                    o.order_line[:1].product_uom_qty += 1

                self.con_tilopay(orden, self.con_premio, mientras)
                self.assertNotEqual(orden.state, 'sale')

    def test_con_yappy_esperando_no_deja_cambiar_la_forma(self):
        for exigido in (True, False):
            with self.subTest(exigido=exigido):
                self.exigir(exigido)
                orden = self.abierto()
                tx = self.tx_yappy(orden, self.con_premio)
                with YappyFalso():
                    tx._get_processing_values()
                    tx._dcasa_yappy_iniciar(CELULAR)
                with self.assertRaises(UserError):
                    self.otra_forma(orden, exigido)
                self.assertAlmostEqual(orden.amount_total, self.con_premio)

    def test_el_abono_no_lleva_el_descuento_y_el_saldo_completa_el_total(self):
        self.exigir(True)
        for pagar in (self.pagar_con_tilopay, self.pagar_con_yappy):
            with self.subTest(pasarela=pagar.__name__):
                orden = self.abierto()
                orden._dcasa_abono_elegir('abono', acepta=True)
                abono = orden.dcasa_abono_monto
                self.assertEqual(pagar(orden, abono).state, 'done')
                self.assertTrue(orden.dcasa_abono_recibido_el)
                self.assertAlmostEqual(orden.amount_total, self.completo)
                self.assertAlmostEqual(orden._dcasa_por_cobrar(), self.completo - abono)

    @mute_logger('odoo.addons.dcasa_pago_tilopay.models.payment_transaction')
    def test_el_abono_pagado_despues_de_volver_a_pagar_todo_lo_mira_una_persona(self):
        self.exigir(True)
        orden = self.abierto()
        orden._dcasa_abono_elegir('abono', acepta=True)
        tx = self.con_tilopay(orden, orden.dcasa_abono_monto, lambda: orden._dcasa_abono_elegir('completo'))
        self.assertTrue(tx.dcasa_tilopay_revision, 'Gerencia se entera del cobro')
        self.assertNotEqual(orden.state, 'sale')

    def test_un_pago_nuevo_por_el_monto_viejo_no_pasa(self):
        for exigido in (True, False):
            for pagar in (self.pagar_con_tilopay, self.pagar_con_yappy):
                with self.subTest(exigido=exigido, pasarela=pagar.__name__):
                    self.exigir(exigido)
                    self.website._impulso().usar_pago_adelantado = True
                    orden = self.abierto()
                    self.otra_forma(orden, exigido)
                    self.website._impulso().usar_pago_adelantado = False
                    with self.assertRaises(ValidationError):
                        pagar(orden, self.con_premio)
                    self.assertFalse(self.tx_tilopay(orden, self.con_premio).dcasa_con_premio)
