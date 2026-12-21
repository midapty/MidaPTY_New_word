"""«Mi cuenta» del chofer y el día de pago semanal (decisiones del dueño, 2026-12-21).

* El chofer ve su saldo, lo que se le debe, el efectivo que tiene que entregar, lo que generó este mes y los pagos que
  recibió; al liquidarlo, lo pagado sale de «se te debe» y pasa a «Pagos recibidos». Solo lo suyo y sin el número de la
  venta, la factura ni el cliente.
* El día de pago que escoge Gerencia, a Caja y a Gerencia les llega la lista de a quién se le paga y cuánto; se quita
  sola cuando ya no queda nada por liquidar.
"""

from odoo import fields
from odoo.addons.dcasa_choferes.tests.common import CELULAR_LUIS, CELULAR_MARIO, PIN
from odoo.tests import HttpCase, tagged

from .common import ENVIO, AutoComun

CUENTA = '/choferes/mi-cuenta'


@tagged('post_install', '-at_install')
class TestMiCuenta(AutoComun, HttpCase):
    def caso(self, chofer=None):
        """Un contra entrega que el chofer cobró en efectivo, marcó entregado y Bodega despachó."""
        chofer = chofer or self.luis
        pedido, salida = self.contra_entrega(chofer)
        cobrado = self.cobrar_efectivo_y_entregar(chofer, pedido, salida)
        self.despachar(salida)
        return pedido, salida, cobrado

    def entrar(self, celular):
        self.opener.cookies.clear()
        token = self.csrf_de(self.url_open('/choferes').text)
        self.url_open('/choferes/entrar', data={'csrf_token': token, 'celular': celular, 'pin': PIN})

    def test_el_chofer_ve_lo_suyo_y_al_pagarle_pasa_a_pagos_recibidos(self):
        pedido, salida, cobrado = self.caso()
        viaje = self.entrega_del(salida)
        cuenta = self.luis._mi_cuenta()
        self.assertEqual([f['numero'] for f in cuenta['debe']], [viaje.name])
        self.assertEqual([f['numero'] for f in cuenta['efectivo']], [viaje.name])
        self.assertEqual(set(cuenta['debe'][0]), {'numero', 'fecha', 'monto'}, 'solo la lista blanca')
        self.assertEqual(cuenta['mes_entregas'], 1)
        self.assertEqual(cuenta['pagos'], [])
        # El efectivo cobrado es más que el envío: el saldo se dice desde su lado y sin signo menos.
        self.assertTrue(cuenta['saldo_frase'].startswith('Tienes que entregar '))
        self.assertNotIn('-', cuenta['saldo_frase'])

        self.entrar(CELULAR_LUIS)
        pagina = self.url_open(CUENTA)
        self.assertEqual(pagina.status_code, 200)
        self.assertEqual(pagina.headers.get('Cache-Control'), 'no-store')
        for visible in ('Mi cuenta', 'Tu saldo', 'Lo que se te debe', viaje.name):
            self.assertIn(visible, pagina.text)
        for privado in (pedido.name, pedido.partner_id.name, pedido.invoice_ids.name):
            self.assertNotIn(privado, pagina.text, 'ni la venta, ni el cliente, ni la factura')
        self.assertIn(CUENTA, self.url_open('/choferes/entregas').text, 'el acceso está en la pantalla principal')

        # Caja lo liquida: ya no se le debe nada y aparece en «Pagos recibidos».
        self.liquidar(self.luis)
        self.env.invalidate_all()
        cuenta = self.luis._mi_cuenta()
        self.assertEqual((cuenta['debe'], cuenta['efectivo']), ([], []))
        self.assertEqual([f['numero'] for f in cuenta['pagos']], [viaje.name])
        self.assertTrue(cuenta['saldo_frase'].startswith('Estás al día'))
        pagina = self.url_open(CUENTA).text
        self.assertIn('No se te debe nada por ahora.', pagina)
        self.assertIn('Pagos recibidos', pagina)

    def test_otro_chofer_no_ve_lo_de_luis_y_sin_sesion_no_entra(self):
        _pedido, salida, _cobrado = self.caso()
        viaje = self.entrega_del(salida)
        self.entrar(CELULAR_MARIO)
        pagina = self.url_open(CUENTA).text
        self.assertNotIn(viaje.name, pagina)
        self.assertIn('No se te debe nada por ahora.', pagina)
        self.opener.cookies.clear()
        self.assertNotEqual(self.url_open(CUENTA, allow_redirects=False).status_code, 200)

    # -- día de pago -------------------------------------------------------------------------------------------------

    def aviso_de_pago(self, usuario):
        ficha = self.env['dcasa.chofer.ajustes'].sudo().search([], order='id', limit=1)
        return self.env['mail.activity'].sudo().search([
            ('res_model', '=', ficha._name), ('res_id', '=', ficha.id), ('user_id', '=', usuario.id),
            ('activity_type_id', '=', self.env.ref('dcasa_choferes_auto.actividad_dia_pago').id),
        ])

    def test_el_dia_de_pago_le_llega_a_caja_la_lista_y_se_quita_al_liquidar(self):
        ajustes = self.env['dcasa.chofer.ajustes'].sudo().search([], order='id', limit=1)
        hoy = fields.Date.context_today(self.env['dcasa.chofer'])
        self.caso()
        # Sin día escogido no hay aviso.
        self.env['dcasa.chofer']._cron_alertas()
        self.assertFalse(self.aviso_de_pago(self.ger))
        # Otro día que no es hoy: tampoco.
        ajustes.dia_pago = str((hoy.weekday() + 1) % 7)
        self.env['dcasa.chofer']._cron_alertas()
        self.assertFalse(self.aviso_de_pago(self.ger))
        # Hoy es el día: le llega a Gerencia con la lista.
        ajustes.dia_pago = str(hoy.weekday())
        self.env['dcasa.chofer']._cron_alertas()
        aviso = self.aviso_de_pago(self.ger)
        self.assertEqual(len(aviso), 1)
        self.assertIn(self.luis.name, aviso.note)
        self.assertNotIn(self.mario.name, aviso.note, 'solo quien tiene algo por liquidar')
        self.assertIn(str(int(ENVIO)), aviso.note)
        # Si mañana ya no es el día pero no se ha liquidado, el aviso sigue; al liquidar, se quita solo.
        ajustes.dia_pago = str((hoy.weekday() + 1) % 7)
        self.env['dcasa.chofer']._cron_alertas()
        self.assertTrue(self.aviso_de_pago(self.ger))
        self.liquidar(self.luis)
        self.env['dcasa.chofer']._cron_alertas()
        self.assertFalse(self.aviso_de_pago(self.ger))

    def test_el_aviso_de_pago_le_llega_a_quien_puede_liquidar(self):
        quienes = self.env['dcasa.chofer']._quienes_liquidan()
        self.assertIn(self.ger, quienes)
        self.assertNotIn(self.vend, quienes)
