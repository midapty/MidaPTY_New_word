"""Marcar como pagado: el cobro de Odoo con el monto y el diario sugeridos; solo Caja y Gerencia; no inventa nada."""
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged

from .comun_acciones import TOTAL, AccionesComun


@tagged('post_install', '-at_install')
class TestMarcarPagado(AccionesComun, TransactionCase):

    def test_sin_factura_publicada_pide_crearla_primero(self):
        orden = self.mostrador()
        asistente = self.pagar_asistente(orden)
        self.assertIn('crea la factura', asistente.bloqueo)
        with self.assertRaises(UserError):
            asistente.action_confirmar()
        orden.sudo()._create_invoices()
        self.assertIn('crea la factura', self.pagar_asistente(orden).bloqueo, 'en borrador tampoco')

    def test_caja_marca_pagado_con_el_monto_sugerido(self):
        orden, factura = self.facturada()
        asistente = self.pagar_asistente(orden, motivo='Pagó en efectivo en la tienda')
        self.assertEqual((asistente.monto, asistente.factura_id), (TOTAL, factura))
        asistente.action_confirmar()
        self.assertEqual((factura.payment_state in ('paid', 'in_payment'), factura.amount_residual), (True, 0.0))
        self.assertEqual(orden._dcasa_dinero()['cobrado'], TOTAL)
        self.assertEqual(self.dinero_neto(), TOTAL)
        self.assertIn('Pagó en efectivo en la tienda', self.mensajes(orden))
        self.assertEqual(orden.dcasa_estado_simple, 'por_enviar')

    def test_un_abono_y_luego_el_resto_sin_pasarse(self):
        orden, factura = self.facturada()
        self.pagar_asistente(orden, monto=100.0).action_confirmar()
        self.assertEqual((factura.amount_residual, orden.dcasa_estado_simple), (119.0, 'abono'))
        pasado = self.pagar_asistente(orden, monto=500.0)
        with self.assertRaisesRegex(UserError, 'saldo a favor'):
            pasado.action_confirmar()
        self.pagar_asistente(orden, monto=119.0).action_confirmar()
        self.assertEqual(factura.amount_residual, 0.0)

    def test_doble_clic_no_cobra_dos_veces(self):
        orden, factura = self.facturada()
        asistente = self.pagar_asistente(orden)
        asistente.action_confirmar()
        with self.assertRaisesRegex(UserError, 'ya se hizo'):
            asistente.action_confirmar()
        otra = self.pagar_asistente(orden, self.gerencia)
        self.assertIn('ya está pagado', otra.bloqueo)
        with self.assertRaises(UserError):
            otra.action_confirmar()
        self.assertEqual(self.dinero_neto(), TOTAL)

    def test_si_ya_llego_por_la_pasarela_no_hace_nada_y_lo_dice(self):
        orden = self.pagado_por_la_web()
        factura = self.facturar(orden)
        self.assertEqual(factura.amount_residual, 0.0)
        asistente = self.pagar_asistente(orden)
        self.assertRegex(asistente.bloqueo, r'Ya está pagado por .*Yappy')
        with self.assertRaises(UserError):
            asistente.action_confirmar()

    def test_la_vendedora_no_cobra_por_ningun_camino(self):
        orden, factura = self.facturada()
        with self.assertRaises(AccessError):
            orden.with_user(self.vendedora).action_dcasa_marcar_pagado()
        with self.assertRaises(AccessError):
            self.pagar_asistente(orden, self.vendedora)
        with self.assertRaises(AccessError):
            self.env['account.payment.register'].with_user(self.vendedora).with_context(
                active_model='account.move', active_ids=factura.ids).create({})._create_payments()
        self.assertEqual(factura.amount_residual, TOTAL)

    def test_efectivo_anotado_por_el_chofer_bloquea(self):
        orden, factura = self.facturada()
        self.efectivo_en_libro(orden, 60.0)
        asistente = self.pagar_asistente(orden)
        self.assertIn('efectivo', asistente.bloqueo)
        with self.assertRaises(UserError):
            asistente.action_confirmar()

    def test_el_motivo_y_el_diario_son_obligatorios(self):
        orden, factura = self.facturada()
        with self.assertRaisesRegex(UserError, 'motivo'):
            self.pagar_asistente(orden, motivo='').action_confirmar()
        asistente = self.pagar_asistente(orden)
        asistente.diario_id = False
        with self.assertRaisesRegex(UserError, 'diario'):
            asistente.action_confirmar()

    def test_caja_gerencia_y_administrador_si_pueden(self):
        for usuario in (self.caja, self.gerencia, self.admin):
            orden, factura = self.facturada()
            self.assertTrue(orden.with_user(usuario).action_dcasa_marcar_pagado())
            self.pagar_asistente(orden, usuario).action_confirmar()
            self.assertEqual(factura.amount_residual, 0.0)
