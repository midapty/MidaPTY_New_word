"""Juan le manda solo al cliente el enlace de pago (pedido del dueño, 2026-12-31): encendido de fábrica, solo de lo que
él cotizó, y nunca deja pagar sin saber cómo se entrega."""
from unittest.mock import patch

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import AHORA
from .test_compra_cliente import CompraCase


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestJuanMandaElEnlace(CompraCase):

    def setUp(self):
        super().setUp()
        # Lo de Juan no depende de los interruptores de la Zona ni de las vendedoras.
        self.za_ajustes.sudo().write({'enlace_pago_vendedoras': False, 'cliente_completa_datos': False})
        self.juan_ajustes = self.env['dcasa.juan.ajustes'].sudo().obtener()
        self.orden.sudo().action_cancel()
        self.conv.sudo().asignada_a = False
        self.orden = self.de_juan()
        self.vaciar()
        self.formas = patch.object(type(self.env['brian.herramientas']), '_j_formas_de_pago', return_value=['Yappy'])
        self.formas.start()
        self.addCleanup(patch.stopall)

    def de_juan(self, **valores):
        """Como la deja ``cotizar``: del usuario de Juan, con el origen de este chat."""
        orden = self.env['sale.order'].with_user(self.juan).sudo().create({
            'partner_id': self.cliente.id, 'user_id': False,
            'origin': f'Conversación {self.conv.name or self.conv.id_externo}',
            'order_line': [Command.create({'product_id': self.producto.id, 'product_uom_qty': 1})], **valores})
        orden.state = 'sent'
        return orden

    def pedir(self, **argumentos):
        r = self.env['brian.herramientas'].with_user(self.juan).with_context(
            juan_conversacion_id=self.conv.id).ejecutar('juan_enlace_de_pago', argumentos)
        self.assertTrue(r.get('ok'), r)
        return r['datos']

    def registro(self, orden=None):
        enlace = self.env['dcasa.compra.enlace'].sudo().search([('orden_id', '=', (orden or self.orden).id)])
        return enlace.with_user(self.env.ref('base.public_user')).sudo()

    def test_encendido_de_fabrica_y_solo_lo_cambia_quien_manda(self):
        self.assertTrue(self.juan_ajustes.enlace_pago_automatico)
        with self.assertRaises(AccessError):
            self.juan_ajustes.with_user(self.vendedora).write({'enlace_pago_automatico': False})

    def test_manda_el_enlace_aunque_falten_los_datos_y_el_cliente_los_completa(self):
        r = self.pedir()
        self.assertTrue(r['enviado'], r)
        compra = self.registro()
        self.assertEqual(r['enlace'], compra._url())
        self.assertIn(compra._url(), r['frase_para_el_cliente'])
        self.assertIn(self.orden.name, r['frase_para_el_cliente'])
        self.assertEqual(r['formas_de_pago'], ['Yappy'])
        self.assertEqual(compra._situacion(), 'abierto')
        estado = compra._como_lo_ve()
        self.assertFalse(estado['puede_pagar'])
        estado = self.completa(compra)
        self.assertTrue(estado['puede_pagar'], estado)
        self.assertTrue(compra._pagar({'huella': estado['huella']})['ok'])
        self.assertEqual(self.orden.state, 'sent', 'mandar el enlace no confirma nada')

    def test_pedirlo_dos_veces_da_el_mismo_enlace(self):
        self.assertEqual(self.pedir()['enlace'], self.pedir()['enlace'])
        self.assertEqual(len(self.registro()), 1)

    def test_apagado_pasa_a_una_persona_y_los_que_mando_dejan_de_abrir(self):
        self.pedir()
        self.juan_ajustes.enlace_pago_automatico = False
        r = self.pedir()
        self.assertEqual((r['enviado'], r['motivo']), (False, 'apagado'))
        self.assertIn('pasar_a_vendedora', r['instruccion'])
        self.assertEqual(self.registro()._situacion(), 'no_sirve')

    def test_con_los_datos_completos_igual_pregunta_como_se_entrega(self):
        self.cliente.sudo().write({'name': 'Rosa Prueba', 'vat': '8-765-1234', 'email': 'rosa.prueba@gmail.com',
                                   'street': 'Calle 50, casa 3', 'street2': 'Portón negro', 'city': 'Panamá'})
        self.assertTrue(self.pedir()['enviado'])
        compra = self.registro()
        estado = compra._como_lo_ve()
        self.assertIn('entrega', estado['faltan'])
        self.assertFalse(estado['puede_pagar'], 'nadie paga sin decir cómo se entrega')
        self.marcar(compra)
        estado = compra._como_lo_ve()
        self.assertTrue(self.lineas_de_envio(), 'el envío queda sumado al marcar la casa')
        self.assertTrue(estado['puede_pagar'], estado)

    def test_a_una_zona_sin_precio_no_se_paga_y_alguien_se_entera(self):
        self.pedir()
        compra = self.registro()
        with patch.object(type(self.env['dcasa.envio.reglas']), '_cifras_o_aparte', return_value=None):
            self.marcar(compra)
            self.assertFalse(compra._como_lo_ve()['puede_pagar'])
            self.assertTrue(self.tareas().filtered(lambda t: 'precio del envío' in (t.summary or '')),
                            'sin nadie atendiendo, la tarea le llega a Gerencia')
            r = self.pedir()
        self.assertEqual((r['enviado'], r['motivo']), (False, 'envio_aparte'))

    def test_la_que_ajusto_una_persona_la_cobra_una_persona(self):
        self.orden.order_line.with_user(self.vendedora).sudo().write({'price_unit': 250.0})
        self.orden.order_line.sudo().discount = 5
        r = self.pedir()
        self.assertEqual((r['enviado'], r['motivo']), (False, 'persona'))
        self.assertFalse(self.registro())

    def test_sin_cotizacion_dice_como_se_paga_y_no_manda_nada(self):
        self.orden.sudo().action_cancel()
        r = self.pedir()
        self.assertEqual((r['motivo'], r['formas_de_pago']), ('sin_cotizacion', ['Yappy']))

    def test_con_dos_abiertas_pregunta_cual_y_no_toma_una_ajena(self):
        otra = self.de_juan()
        r = self.pedir()
        self.assertEqual(r['motivo'], 'cual_cotizacion')
        self.assertEqual({c['numero'] for c in r['cotizaciones']}, {self.orden.name, otra.name})
        self.assertEqual(self.pedir(cotizacion=otra.name.lower())['numero'], otra.name)
        ajena = self.cotizacion(cliente=self.env['res.partner'].sudo().create({'name': 'Otra Clienta'}))
        self.assertEqual(self.pedir(cotizacion=ajena.name)['motivo'], 'cual_cotizacion')
        self.assertFalse(self.registro(ajena))

    def test_sin_nada_encendido_para_pagar_pasa_a_una_persona(self):
        with patch.object(type(self.env['brian.herramientas']), '_j_formas_de_pago', return_value=[]):
            self.assertEqual(self.pedir()['motivo'], 'sin_forma_de_pago')

    def test_las_formas_de_pago_salen_de_lo_que_veria_el_cliente(self):
        self.formas.stop()
        proveedor = self.env['payment.provider'].sudo()
        with patch.object(type(proveedor), '_get_compatible_providers', autospec=True,
                          side_effect=lambda yo, *a, **k: self.assertFalse(yo.env.user._is_internal()) or proveedor):
            self.assertEqual(self.pedir()['motivo'], 'sin_forma_de_pago')

    def test_lo_agotado_no_se_cobra(self):
        with patch.object(type(self.orden), '_dcasa_enlace_agotados', return_value=[(self.producto, 1, 0)]):
            r = self.pedir()
        self.assertEqual(r['motivo'], 'agotado')
        self.assertTrue(r['agotados'])

    def test_un_agente_de_ia_no_lo_puede_usar_desde_afuera(self):
        """La herramienta es solo de Juan: ni una persona ni un agente la ven en su catálogo."""
        self.formas.stop()      # el catálogo recorre los métodos: el de mentira parecería una herramienta
        for quien in (self.vendedora, self.agente):
            nombres = {t['name'] for t in self.env['brian.herramientas'].with_user(quien).catalogo()}
            self.assertNotIn('juan_enlace_de_pago', nombres)
