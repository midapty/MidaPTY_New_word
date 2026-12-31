"""A un lugar al que no se envía no sale el enlace de pago (pedido de la dueña, 2026-12-30; ``_exigir_que_se_envie`` en
models/enlace_pago.py y ``_dcasa_zona_sin_cobertura`` en dcasa_envio_zonas). Freno firme: ni ``confirmado`` lo salta.
El retiro en la tienda sigue."""
from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import AHORA
from .test_envio_ubicacion import EntregaCase

FRASE = 'no hacemos envíos'


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEnlaceSinCobertura(EntregaCase):

    def setUp(self):
        super().setUp()
        if 'dcasa.envio.zona.tarifa' not in self.env:
            self.skipTest('La tabla de envío por provincia es de dcasa_envio_zonas (no instalado en esta base).')

    def a_lugar_sin_cobertura(self, nombre, celular):
        partner, _c, _l, caso = self.caso_de_persona(nombre, celular)
        orden = self.con_envio_escrito(caso)
        self.completar_datos(partner)
        provincia = self.env['website']._dcasa_zonas_provincias()[:1]
        partner.sudo().write({'state_id': provincia.id, 'city': 'La Chorrera'})
        self.env['dcasa.envio.zona.tarifa'].create({'servicio': 'propio', 'state_id': provincia.id,
                                                    'distrito': 'La Chorrera', 'precio': 0, 'estado': 'no'})
        orden.sudo()._dcasa_zona_sitio_que_rige().write({'dcasa_zonas_activo': True, 'dcasa_flete_activo': False,
                                                         'dcasa_envio_gratis': False})
        return caso, orden

    def test_no_sale_el_enlace_ni_con_confirmado(self):
        caso, orden = self.a_lugar_sin_cobertura('Nayeli Lejos', '61030101')
        self.assertEqual(orden.sudo()._dcasa_flete_bloqueo(), 'sin_cobertura')
        for llamada in (lambda: self.za.za_enlace_de_pago(caso.id, orden.id),
                        lambda: self.za.za_enlace_de_pago(caso.id, orden.id, enviar=True, confirmado=True),
                        lambda: self.za.za_enviar_pago(caso.id, orden.id, 'web', confirmado=True)):
            with self.assertRaisesRegex(UserError, FRASE), self.cr.savepoint():
                llamada()
        self.assertFalse([e for e in self.envios() if '/my/orders/' in (e.get('texto') or '')], 'no salió nada')

    def test_tampoco_se_paga_con_un_enlace_viejo(self):
        _caso, orden = self.a_lugar_sin_cobertura('Nayeli Viejo', '61030102')
        proveedor = self.env.ref('payment.payment_provider_transfer')
        with self.assertRaisesRegex(ValidationError, 'no se puede pagar'):
            self.env['payment.transaction'].sudo().create({
                'provider_id': proveedor.id, 'payment_method_id': (proveedor.payment_method_ids[:1]
                                      or self.env['payment.method'].search([], limit=1)).id,
                'amount': orden.amount_total, 'currency_id': orden.currency_id.id,
                'partner_id': orden.partner_id.id, 'operation': 'online_redirect',
                'sale_order_ids': [Command.set(orden.ids)]})

    def test_con_retiro_en_la_tienda_si_sale(self):
        caso, orden = self.a_lugar_sin_cobertura('Nayeli Retira', '61030103')
        resultado = self.za.za_enlace_de_pago(caso.id, orden.id, entrega='retiro')
        self.assertTrue(resultado['listo'], resultado['faltan'])
        self.assertIn('allow_payment=yes', resultado['enlace'])
