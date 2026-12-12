"""Dinero doble en los dos sentidos, y lo que un cobro en curso le impide al pedido."""
from datetime import timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import HttpCase, new_test_user, tagged

from .common import TOTAL, HttpCobro, Pasarelas


@tagged('post_install', '-at_install')
class TestEfectivoYPedido(HttpCobro, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_cobro()
        cls.caja = new_test_user(
            cls.env, login='caja_cobro_ep', name='Caja de prueba',
            groups='base.group_user,dcasa_base.group_caja,account.group_account_invoice')

    def setUp(self):
        super().setUp()
        self.encender()
        self.orden = self.asignar()
        self.como(self.uno)
        self.Mov = self.env['dcasa.efectivo.movimiento']

    def alertas(self, orden):
        return self.env['mail.activity'].sudo().search([
            ('res_model', '=', 'sale.order'), ('res_id', '=', orden.id), ('summary', 'ilike', 'Cobro del chofer')])

    # --- efectivo -> tarjeta -----------------------------------------------------------------------------------------

    def test_con_efectivo_anotado_no_se_ofrece_ni_se_abre_cobro(self):
        self.Mov.with_user(self.caja)._registrar(self.salida(self.orden), 'cobrado', TOTAL)
        self.env.flush_all()
        self.assertNotIn('o_dcasa_cobrar_yappy', self.qr(self.orden).text)
        with Pasarelas():
            token = self.csrf(self.orden, 'tarjeta') if False else 'x'
            respuesta = self.post(self.ruta(self.orden, 'nuevo'), {'metodo': 'tarjeta'}, csrf=token)
        self.assertNotEqual(respuesta.status_code, 200)
        self.assertFalse(self.cobros(self.orden))

    # --- tarjeta -> efectivo ----------------------------------------------------------------------------------------

    def test_con_cobro_abierto_o_pagado_caja_no_puede_anotar_efectivo(self):
        with Pasarelas():
            cobro = self.abrir_cobro(self.orden, 'tarjeta')
            with self.assertRaises(UserError):
                self.Mov.with_user(self.caja)._registrar(self.salida(self.orden), 'cobrado', TOTAL)
            cobro.transaction_id.sudo()._set_done()
            cobro._sincronizar()
            self.assertEqual(cobro.estado, 'pagado')
            with self.assertRaises(UserError):
                self.Mov.with_user(self.caja)._registrar(self.salida(self.orden), 'cobrado', TOTAL)
        self.assertEqual(self.orden._dcasa_cobro_efectivo_anotado(), 0, 'el libro del efectivo no se tocó')

    def test_cobro_con_tarjeta_no_entra_a_pendiente_de_rendir(self):
        entrega = self.salida(self.orden)
        with Pasarelas():
            cobro = self.abrir_cobro(self.orden, 'tarjeta')
            cobro.transaction_id.sudo()._set_done()
            cobro._sincronizar()
        self.env.invalidate_all()
        self.assertEqual(entrega.dcasa_efectivo_cobrado, 0)
        self.assertEqual(entrega.dcasa_efectivo_entregado, 0)

    # --- carrera: el efectivo gana antes de que llegue la tarjeta ------------------------------------------------------

    def test_efectivo_anotado_con_el_cobro_abierto_a_la_fuerza_manda_el_pago_a_revision(self):
        with Pasarelas():
            cobro = self.abrir_cobro(self.orden, 'tarjeta')
            # Se anota el efectivo saltándose la guarda (lo que pasaría si las dos cosas ocurrieran a la vez).
            sale_order = type(self.env['sale.order'])
            with patch.object(sale_order, '_dcasa_cobro_en_curso', return_value=False), \
                    patch.object(sale_order, '_dcasa_cobro_con_dinero', return_value=False):
                self.Mov.with_user(self.caja)._registrar(self.salida(self.orden), 'cobrado', TOTAL)
            self.env.flush_all()
            tx = cobro.transaction_id.sudo()
            tx._set_done()
            self.env.invalidate_all()
            cobro._sincronizar()
        self.assertEqual(cobro.estado, 'revision')
        self.assertTrue(self.alertas(self.orden))

    # --- factura ya cobrada -----------------------------------------------------------------------------------------

    def _factura_pagada(self):
        self.orden.sudo()._create_invoices()
        factura = self.orden.invoice_ids
        factura.action_post()
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids).create({}).action_create_payments()
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        return factura

    def test_con_la_factura_ya_pagada_no_se_abre_cobro_con_tarjeta(self):
        self._factura_pagada()
        self.env.flush_all()
        self.assertNotIn('o_dcasa_cobrar_tarjeta', self.qr(self.orden).text)
        with Pasarelas() as p:
            respuesta = self.post(self.ruta(self.orden, 'nuevo'), {'metodo': 'tarjeta'}, csrf='x')
            self.assertNotEqual(respuesta.status_code, 200)
            self.assertFalse(p.tilopay.rutas())
        self.assertFalse(self.cobros(self.orden))

    def test_tilopay_de_la_tienda_tampoco_cobra_una_factura_ya_pagada(self):
        orden = self.pedido_confirmado()
        orden.sudo()._create_invoices()
        factura = orden.invoice_ids
        factura.action_post()
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids).create({}).action_create_payments()
        tx = self.env['payment.transaction'].sudo().create({
            'provider_id': self.tilopay_prov.id, 'payment_method_id': self.env.ref(
                'dcasa_pago_tilopay.payment_method_tilopay').id, 'amount': orden.amount_total,
            'currency_id': orden.currency_id.id, 'partner_id': orden.partner_invoice_id.id,
            'operation': 'online_redirect', 'sale_order_ids': [Command.set(orden.ids)]})
        with Pasarelas() as p:
            with self.assertRaises(ValidationError):
                tx._get_specific_rendering_values({})
            self.assertFalse(p.tilopay.rutas())

    # --- doble pago ----------------------------------------------------------------------------------------------------

    def test_dos_pagos_del_mismo_pedido_el_segundo_va_a_revision_y_alerta(self):
        with Pasarelas():
            primero = self.abrir_cobro(self.orden, 'tarjeta')
            primero.transaction_id.sudo()._set_done()
            primero._sincronizar()
            self.assertEqual(primero.estado, 'pagado')
            # Un segundo cobro (de otra vía, creado a la fuerza) que también cobra.
            tx2 = primero.transaction_id.sudo().copy({'reference': 'SEGUNDO-' + primero.codigo[:6]})
            segundo = self.env['dcasa.cobro.entrega']._abrir(
                self.orden, self.salida(self.orden), self.uno, 'tarjeta', tx2, url_pago='https://x.example/p')
            tx2._set_done()
            segundo._sincronizar()
        self.assertEqual(segundo.estado, 'revision')
        self.assertTrue(self.alertas(self.orden))

    # --- lo que un cobro en curso le impide al pedido ----------------------------------------------------------------------

    def test_con_cobro_en_curso_no_se_anula_ni_se_marca_no_se_entrego_ni_se_editan_lineas(self):
        with Pasarelas():
            self.abrir_cobro(self.orden, 'tarjeta')
        with self.assertRaises(UserError):
            self.orden.with_user(self.caja).action_dcasa_no_se_entrego()
        with self.assertRaises(UserError):
            self.orden._action_cancel()
        with self.assertRaises(UserError):
            self.orden.order_line[:1].write({'price_unit': 1.0})
        self.assertEqual(self.orden.state, 'sale')
        self.assertEqual(self.orden.amount_total, TOTAL)

    def test_el_cron_de_vencimiento_no_toca_un_pedido_con_cobro_en_curso(self):
        with Pasarelas():
            self.abrir_cobro(self.orden, 'tarjeta')
        self.assertTrue(self.orden._dcasa_contra_entrega_tiene_movimiento())
        antes = self.orden.state
        self.env['sale.order']._dcasa_cron_vencer_contra_entrega()
        self.assertEqual(self.orden.state, antes)

    def test_pedido_cancelado_con_cobro_ya_cerrado_y_dinero_tarde_va_a_revision(self):
        with Pasarelas():
            cobro = self.abrir_cobro(self.orden, 'tarjeta')
            cobro._cerrar('anulado', 'repartidor')
            self.orden.sudo()._action_cancel()
            cobro.transaction_id.sudo()._set_done()
            cobro._sincronizar()
        self.assertEqual(cobro.estado, 'revision')
        self.assertTrue(self.alertas(self.orden))

    def test_caja_cierra_la_revision_y_el_pedido_se_libera(self):
        with Pasarelas():
            cobro = self.abrir_cobro(self.orden, 'tarjeta')
            cobro._cerrar('anulado', 'repartidor')
            cobro.transaction_id.sudo()._set_done()
            cobro._sincronizar()
        self.assertEqual(cobro.estado, 'revision')
        self.assertTrue(self.orden._dcasa_cobro_en_curso(), 'una revisión pendiente sigue bloqueando')
        with self.assertRaises(Exception):
            cobro.with_user(self.equipo).action_revisado()
        cobro.with_user(self.caja).action_revisado()
        self.assertFalse(self.orden._dcasa_cobro_en_curso())
        self.assertEqual(cobro.revisado_por, self.caja)

    # --- el cron --------------------------------------------------------------------------------------------------------

    def test_el_cron_vence_un_cobro_abierto_sin_aviso(self):
        with Pasarelas():
            cobro = self.abrir_cobro(self.orden, 'yappy')
            self.env.cr.execute('UPDATE dcasa_cobro_entrega SET vence = %s WHERE id = %s',
                                [fields.Datetime.now() - timedelta(minutes=2), cobro.id])
            self.env.invalidate_all()
            self.env['dcasa.cobro.entrega']._cron_sincronizar()
            self.env.invalidate_all()
        self.assertEqual((cobro.estado, cobro.motivo), ('fallido', 'vencio'))

    def test_el_cron_encuentra_el_pago_de_tilopay_que_nadie_miro(self):
        with Pasarelas() as p:
            cobro = self.abrir_cobro(self.orden, 'tarjeta')
            p.tilopay.aprobar(cobro.transaction_id.dcasa_tilopay_orden, TOTAL)
            self.sin_espera(cobro.transaction_id)
            tx = cobro.transaction_id
            tx._dcasa_tilopay_confirmar('cron')
            self.env['dcasa.cobro.entrega']._cron_sincronizar()
            self.env.invalidate_all()
        self.assertEqual(cobro.estado, 'pagado')

    # --- ajustes y choferes -------------------------------------------------------------------------------------------------

    def test_los_ajustes_nacen_apagados_y_con_limites_tecnicos(self):
        from odoo.addons.dcasa_cobro_entrega.models import ajustes
        self.apagar()
        self.assertFalse(ajustes.activo(self.env))
        self.assertFalse(ajustes.abrir_aqui(self.env))
        self.assertEqual((ajustes.max_intentos_por_pedido(self.env), ajustes.max_cobros_por_hora(self.env)), (5, 20))

    def test_una_salida_con_repartidor_no_se_ofrece_a_los_choferes(self):
        if 'dcasa_choferes' not in self.env.registry._init_modules and not self.env['ir.module.module'].search(
                [('name', '=', 'dcasa_choferes'), ('state', '=', 'installed')]):
            self.skipTest('dcasa_choferes no está instalado')
        ofrecidas = self.env['stock.picking'].sudo()._dcasa_salidas_listas() if hasattr(
            self.env['stock.picking'], '_dcasa_salidas_listas') else None
        if ofrecidas is not None:
            self.assertNotIn(self.salida(self.orden), ofrecidas)

    def test_los_textos_visibles_no_traen_marcas_prohibidas_ni_el_nombre_fijo(self):
        with Pasarelas():
            self.abrir_cobro(self.orden, 'tarjeta')
        textos = [self.qr(self.orden).text, self.url_open(self.ruta(self.orden, self.cobros(self.orden).codigo)).text,
                  self.url_open('/entrega/gracias').text]
        self.env['website'].search([], limit=1).name = 'Tienda Rara 123'
        textos.append(self.url_open('/entrega/gracias').text)
        for texto in textos:
            for prohibido in ("D'CASA", 'DCASA', 'Baby Caleb', 'clienta', 'MidaPTY'):
                self.assertNotIn(prohibido, texto)
        self.assertIn('Tienda Rara 123', textos[-1])
