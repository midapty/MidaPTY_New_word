"""Nadie paga una compra web sin un envío puesto y cobrado, por ninguna puerta (models/cobro.py)."""
from types import SimpleNamespace
from unittest.mock import patch

from odoo import Command
from odoo.addons.website_dcasa.tests.test_plazo_entrega import PlazoEnLaTienda
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from .test_envio_zonas import EMPRESA, ZonasDatos


@tagged('post_install', '-at_install')
class TestCobroConEnvio(ZonasDatos, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_plazo()
        cls.preparar_zonas()
        cls.proveedores = cls.env['payment.provider'].search([])
        cls.metodo = cls.env['payment.method'].search([], limit=1)

    def pagar(self, orden, proveedor=None, monto=None):
        proveedor = proveedor or self.env.ref('payment.payment_provider_transfer')
        return self.env['payment.transaction'].create({
            'provider_id': proveedor.id, 'payment_method_id': (proveedor.payment_method_ids[:1] or self.metodo).id,
            'amount': monto or orden.amount_total, 'currency_id': orden.currency_id.id,
            'partner_id': orden.partner_id.id, 'operation': 'online_redirect',
            'sale_order_ids': [Command.set(orden.ids)]})

    def no_se_paga(self, orden, motivo):
        self.assertEqual(orden._dcasa_flete_bloqueo(), motivo)
        with self.assertRaises(ValidationError):
            orden._check_cart_is_ready_to_be_paid()
        with self.assertRaisesRegex(ValidationError, 'todavía no se puede pagar'):
            self.pagar(orden)
        self.assertFalse(orden._has_to_be_signed())

    def se_paga(self, orden):
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        orden._check_cart_is_ready_to_be_paid()
        self.pagar(orden)

    def test_con_su_envio_puesto_se_paga(self):
        self.se_paga(self.orden_web(self.domicilio, cliente=self.cliente_de('Chiriquí')))
        self.se_paga(self.orden_web(self.mensajeria, cliente=self.cliente_de('Chiriquí', 'Barú')))
        self.se_paga(self.orden_web(self.domicilio, cliente=self.cliente_de('Panamá')))      # ya va en el precio

    def test_un_lugar_sin_tarifa_no_se_paga_con_ninguna_forma_de_pago_ni_un_abono(self):
        orden = self.orden_web(cliente=self.cliente_de('Colón', 'Fuera de la lista'))
        self.assertFalse(orden._get_delivery_methods().filtered(lambda m: m._dcasa_zona_servicio()))
        self.no_se_paga(orden, 'sin_envio')
        self.assertIn('Todavía no tenemos envío a tu lugar', orden._dcasa_flete_mensaje('sin_envio'))
        orden.set_delivery_line(self.domicilio, 0)      # el método puesto a la fuerza, por cotizar en $0
        self.no_se_paga(orden, 'sin_cobertura')
        self.assertGreater(len(self.proveedores), 1)
        for proveedor in self.proveedores:
            with self.subTest(proveedor=proveedor.name), self.assertRaises(ValidationError):
                self.pagar(orden, proveedor)
        with self.assertRaises(ValidationError):
            self.pagar(orden, monto=5)
        orden.set_delivery_line(self.mensajeria, 0)
        self.no_se_paga(orden, 'sin_cobertura')

    def test_sin_escoger_la_entrega_o_con_el_envio_viejo_no_se_paga(self):
        cliente = self.cliente_de('Panamá')
        orden = self.orden_web(cliente=cliente)
        self.no_se_paga(orden, 'sin_envio')
        self.assertIn('Escoge cómo', orden._dcasa_flete_mensaje('sin_envio'))
        orden._set_delivery_method(self.domicilio)
        cliente.state_id = self.provincias['Chiriquí']
        self.no_se_paga(orden, 'envio_cambio')
        orden._set_delivery_method(self.domicilio)
        self.linea(orden).unlink()
        orden.carrier_id = self.domicilio
        self.no_se_paga(orden, 'envio_cambio')

    def test_apagar_el_envio_por_provincia_no_reabre_el_pago(self):
        self.assertTrue(self.website.dcasa_envio_exigido, 'se enciende solo')
        self.website.dcasa_zonas_activo = False
        orden = self.orden_web(self.domicilio, cliente=self.cliente_de('Chiriquí'))
        self.no_se_paga(orden, 'sin_cobertura')
        self.website.dcasa_envio_gratis = True
        self.se_paga(self.orden_web(self.domicilio, cliente=self.cliente_de('Chiriquí')))
        self.website.write({'dcasa_envio_gratis': False, 'dcasa_envio_exigido': False})
        self.se_paga(orden)

    def test_no_toca_lo_de_una_persona_lo_confirmado_ni_lo_que_no_se_envia(self):
        cliente = self.cliente_de('Colón')
        a_mano = self.orden_web(cliente=cliente)
        vendedora = self.vendedora()
        a_mano.with_user(vendedora).set_delivery_line(self.domicilio, 0)        # de cortesía
        a_mano.with_user(self.env.ref('base.public_user')).sudo().user_id = vendedora
        self.assertTrue(self.linea(a_mano).dcasa_envio_a_mano, 'aunque después la toque el sistema')
        self.assertIn(self.domicilio, a_mano._get_delivery_methods(), 'el paso de entrega no se lo quita')
        self.se_paga(a_mano)
        a_mano._set_delivery_method(self.domicilio)     # la tienda lo vuelve a poner: ya no es de ella
        self.assertFalse(self.linea(a_mano).dcasa_envio_a_mano)
        self.assertEqual(self.orden_web(cliente=cliente, web=False)._dcasa_flete_bloqueo(), '')
        confirmada = self.orden_web(self.domicilio, cliente=self.cliente_de('Panamá'))
        confirmada.action_confirm()
        confirmada.partner_shipping_id = cliente
        self.pagar(confirmada, monto=5)     # el saldo de un abono
        servicio = self.env['product.product'].create(
            {'name': 'SERVICIO DE COBRO', 'type': 'service', 'list_price': 5})
        solo_servicio = self.env['sale.order'].create({
            'partner_id': cliente.id, 'website_id': self.website.id,
            'order_line': [Command.create({'product_id': servicio.id})]})
        self.assertEqual(solo_servicio._dcasa_flete_bloqueo(), '')

    def test_fuera_de_la_web_un_lugar_sin_cobertura_no_se_paga(self):
        """La Zona, las vendedoras y Brian cobran ventas sin sitio (el enlace de pago): a un lugar «Sin cobertura» de
        la tabla por provincia no se paga, ni a domicilio ni por mensajería (pedido de la dueña, 2026-12-30)."""
        chiriqui = self.provincias['Chiriquí'].id
        for servicio in ('propio', 'mensajeria'):
            self.Tarifa.create({'servicio': servicio, 'state_id': chiriqui, 'distrito': 'Boquete', 'precio': 0,
                                'estado': 'no'})
        cliente = self.cliente_de('Chiriquí', 'Boquete')

        def venta(carrier):
            orden = self.orden_web(cliente=cliente, web=False)
            orden.carrier_id = carrier
            return orden

        for carrier in (self.domicilio, self.mensajeria):
            with self.subTest(carrier=carrier.name):
                orden = venta(carrier)
                self.assertEqual(orden._dcasa_zona_sin_cobertura(), 'Boquete, Chiriquí')
                self.assertEqual(orden._dcasa_flete_bloqueo(), 'sin_cobertura')
                with self.assertRaisesRegex(ValidationError, 'todavía no tenemos envío a tu lugar'):
                    self.pagar(orden)
                orden.write({'require_payment': True, 'require_signature': False, 'prepayment_percent': 1.0})
                self.assertFalse(orden._has_to_be_paid(), 'el enlace no ofrece «Pagar»')
        # El retiro en la tienda y la agencia siguen; otro lugar de la provincia, también.
        for libre in (venta(self.retiro), venta(self.agencia),
                      self.orden_web(self.domicilio, cliente=self.cliente_de('Chiriquí', 'David'), web=False)):
            self.assertEqual(libre._dcasa_flete_bloqueo(), '', libre.carrier_id.name)
        # Con el envío por provincia apagado no cambia nada.
        orden = venta(self.domicilio)
        self.website.dcasa_zonas_activo = False
        self.assertEqual(orden._dcasa_zona_sin_cobertura(), '')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')

    def vendedora(self):
        return new_test_user(self.env, login='cobro_zonas', groups='base.group_user,sales_team.group_sale_manager')

    def test_que_una_vendedora_toque_el_pedido_no_abre_el_pago(self):
        orden = self.orden_web(cliente=self.cliente_de('Colón'))
        orden.set_delivery_line(self.domicilio, 0)
        self.env.flush_all()
        suya = orden.with_user(self.vendedora())
        suya.action_quotation_sent()
        suya.user_id = suya.env.user
        self.linea(suya).write({'name': 'Entrega'})
        suya.env.flush_all()
        self.no_se_paga(orden, 'sin_cobertura')
        self.assertFalse(orden._has_to_be_paid())

    def test_comprar_en_la_tienda_con_un_usuario_del_equipo_no_abre_el_pago(self):
        with patch('odoo.addons.dcasa_envio_zonas.models.cobro.request', SimpleNamespace(is_frontend=True)):
            orden = self.orden_web(cliente=self.cliente_de('Colón'))
            orden.with_user(self.vendedora()).sudo().set_delivery_line(self.domicilio, 0)
            self.assertFalse(self.linea(orden).dcasa_envio_a_mano)
        self.no_se_paga(orden, 'sin_cobertura')

    def test_gratis_desde_un_monto_si_se_paga(self):
        self.domicilio.write({'free_over': True, 'amount': 50})
        orden = self.orden_web(self.domicilio, cliente=self.cliente_de('Chiriquí'))
        self.assertEqual(self.linea(orden).price_unit, 0)
        self.se_paga(orden)

    def test_con_las_dos_entregas_tambien_hay_que_escoger_una(self):
        self.website.dcasa_flete_activo = True
        orden = self.orden_web(cliente=self.cliente_de('Panamá'))
        self.no_se_paga(orden, 'sin_envio')

    def test_el_retiro_en_agencia_pide_escoger_y_aceptar(self):
        self.Tarifa.create({'servicio': 'agencia', 'state_id': self.provincias['Chiriquí'].id, 'distrito': 'David',
                            'precio': 8.5})
        una, dos = self.agencia_de_prueba(), self.agencia_de_prueba(name='AGENCIA ZETA 2')
        lejos = self.agencia_de_prueba(name='AGENCIA LEJOS', lugar='Boquete')
        orden = self.orden_web(self.agencia, cliente=self.cliente_de('Chiriquí', 'David'))
        self.assertEqual(self.linea(orden).price_unit, 0.5, 'el precio sale antes de escoger')
        textos = orden._dcasa_zona_textos(self.agencia, self.agencia)['agencia']
        self.assertEqual([o['id'] for o in textos['opciones']], (una | dos).ids)
        self.assertFalse(textos['donde'] or any(o['elegida'] for o in textos['opciones']))
        self.assertEqual(textos['casilla'],
                         f'Entiendo que {EMPRESA} NO lo lleva a mi casa: lo retiro yo en su agencia.')
        self.no_se_paga(orden, 'sin_agencia')
        self.assertFalse(orden._dcasa_zona_escoger_agencia(lejos.id))
        self.assertTrue(orden._dcasa_zona_escoger_agencia(dos.id))
        self.assertEqual(self.linea(orden).name, f'{EMPRESA}: retiro en agencia (AGENCIA ZETA 2)')
        self.no_se_paga(orden, 'agencia_sin_aceptar')
        self.assertIn('NO lo lleva a mi casa', orden._dcasa_flete_mensaje('agencia_sin_aceptar'))
        orden._dcasa_flete_aceptar(True)
        self.se_paga(orden)
        orden.partner_shipping_id.city = 'Barú'     # otro lugar: esa agencia ya no vale
        self.no_se_paga(orden, 'sin_cobertura')
        orden.partner_shipping_id.city = 'David'
        orden.action_confirm()
        dos.estado = 'confirmar'
        self.assertEqual(orden._dcasa_zona_agencia(), dos, 'lo comprado se queda con su agencia')


@tagged('post_install', '-at_install')
class TestCobroEnLaTienda(ZonasDatos, PlazoEnLaTienda, HttpCase):

    def setUp(self):
        super().setUp()
        self.preparar_pago()
        self.preparar_tienda()
        self.preparar_zonas()

    def test_fuera_de_cobertura_no_salen_las_formas_de_pago(self):
        self.retiro.is_published = False        # la tienda no tiene local: nadie retira ahí
        self.cliente.write({'state_id': self.provincias['Colón'].id, 'city': 'Fuera de la lista'})
        self.llenar_el_carrito()
        self.env.flush_all()
        self.assertIn('Todavía no tenemos envío directo a tu lugar', self.url_open('/shop/checkout').text)
        html = self.url_open('/shop/payment').text
        self.assertIn('Todavía no tenemos envío a tu lugar', html)
        self.assertNotIn('name="o_payment_submit_button"', html)
        self.assertNotIn('o_payment_radio', html)

    def test_escoger_la_agencia_y_marcar_la_casilla(self):
        self.Tarifa.create({'servicio': 'agencia', 'state_id': self.provincias['Chiriquí'].id, 'distrito': 'David',
                            'precio': 8.5})
        una, _dos = self.agencia_de_prueba(), self.agencia_de_prueba(name='AGENCIA ZETA 2')
        self.cliente.write({'state_id': self.provincias['Chiriquí'].id, 'city': 'David'})
        orden = self.llenar_el_carrito()
        self.elegir_entrega(self.agencia)
        html = self.url_open('/shop/checkout').text
        self.assertEqual(html.count('name="o_dcasa_zona_agencia"'), 2)
        self.assertEqual(html.count('name="o_dcasa_flete_casilla"'), 1)
        self.assertNotIn('o_payment_radio', self.url_open('/shop/payment').text)
        self.assertEqual(self.make_jsonrpc_request('/dcasa/zona/agencia', {'agencia_id': 'x'}), {'ok': False})
        self.assertEqual(self.make_jsonrpc_request('/dcasa/zona/agencia', {'agencia_id': una.id}), {'ok': True})
        self.assertEqual(self.make_jsonrpc_request('/dcasa/flete/aceptar', {'aceptado': True}),
                         {'ok': True, 'aceptado': True})
        self.env.invalidate_all()
        self.assertEqual(orden.dcasa_zona_agencia_id, una)
        self.assertIn('o_payment_radio', self.url_open('/shop/payment').text)

    def test_el_mapa_no_dice_que_te_lo_confirmamos(self):
        punto = {'lat': 8.9824, 'lon': -79.5199}
        datos = self.make_jsonrpc_request('/tienda/ubicacion/zona', punto)
        self.assertEqual(datos['sin_precio'], 'El costo del envío lo ves al escoger la entrega')
        self.assertEqual(datos['sin_zona'], 'Ubicación marcada')
        self.website.dcasa_zonas_activo = False
        self.env.flush_all()
        self.assertIn('Todavía no tenemos', self.make_jsonrpc_request('/tienda/ubicacion/zona', punto)['sin_precio'])
