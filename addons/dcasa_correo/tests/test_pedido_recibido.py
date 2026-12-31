"""«Recibimos tu pedido»: a quien compra en la tienda en línea y todavía debe algo; una vez, y sin frenar la compra."""
from unittest.mock import patch

from odoo import Command
from odoo.addons.website_dcasa.tests.test_contra_entrega import ContraEntregaComun
from odoo.tests import tagged

from ..models.correo import P_PEDIDO
from .common import CorreoCase

TIPO = 'pedido'


@tagged('post_install', '-at_install')
class TestPedidoRecibido(ContraEntregaComun, CorreoCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar()
        cls.cliente.email = 'cliente.pedido@example.com'

    def setUp(self):
        super().setUp()
        self.ICP.set_param(P_PEDIDO, 'True')

    def avisos(self, orden):
        return self.envios(tipo=TIPO, order_id=orden.id)

    def proveedor_custom(self, modo):
        proveedor = self.env['payment.provider'].search(
            [('code', '=', 'custom'), ('custom_mode', '=', modo), ('dcasa_contra_entrega', '=', False)], limit=1)
        self.assertTrue(proveedor, modo)
        proveedor.state = 'test'
        return proveedor

    def test_contra_entrega_un_solo_correo_con_lo_que_se_paga_al_recibir(self):
        self.encender()
        orden = self.pedido()   # 2 × 100 + ITBMS + 5 = 219.00
        tx = self.elegir(orden)
        aviso = self.avisos(orden)
        self.assertEqual((len(aviso), aviso.estado, aviso.saldo_centavos), (1, 'pendiente', 21900))
        tx._post_process()   # el cliente recarga la página
        self.env['dcasa.correo.envio']._encolar_pedidos(orden)
        self.assertEqual(self.avisos(orden), aviso, 'uno por pedido')
        self.procesar()
        self.assertEqual((aviso.estado, aviso.correo), ('enviado', 'cliente.pedido@example.com'))
        correo = self.correos_de(orden).filtered(lambda m: 'Recibimos tu pedido' in (m.subject or ''))
        self.assertEqual(len(correo), 1)
        self.assertEqual(correo._dcasa_clase(), TIPO)
        cuerpo = str(correo.body_html)
        for texto in (orden.name, 'Pagas al recibir', '$219.00', 'para confirmarlo contigo', 'WhatsApp'):
            self.assertIn(texto, cuerpo)
        for texto in ('Ya pagaste', 'access_token', 'Ver mi pedido'):
            self.assertNotIn(texto, cuerpo)
        with self.transporte() as post:
            correo.send()
        self.assertEqual(post.call_args.kwargs['json']['to'], ['cliente.pedido@example.com'])

    def test_pagado_completo_no_recibe_este_correo(self):
        self.encender()
        orden = self.pedido()
        tx = self.transaccion(orden, proveedor=self.proveedor_custom('wire_transfer'))
        tx.state = 'done'
        orden.with_user(self.env.ref('base.public_user')).sudo().action_confirm()
        self.assertEqual(orden.state, 'sale')
        self.assertFalse(self.avisos(orden))

    def test_con_una_parte_pagada_dice_lo_pagado_y_lo_que_falta(self):
        self.encender()
        orden = self.pedido()
        tx = self.transaccion(orden, monto=100.0, proveedor=self.proveedor_custom('wire_transfer'))
        tx.state = 'done'
        orden.with_user(self.env.ref('base.public_user')).sudo().action_confirm()
        self.assertEqual(len(self.avisos(orden)), 1)
        valores = orden._dcasa_correo_pedido_valores()
        self.assertEqual((valores['total'], valores['pagado'], valores['falta'], valores['como']),
                         ('$219.00', '$100.00', '$119.00', 'antes'))
        orden._dcasa_contra_entrega_marcar()
        self.assertEqual(orden._dcasa_correo_pedido_valores()['como'], 'recibir')

    def test_transferencia_avisa_y_un_carrito_a_medias_no(self):
        self.encender()
        orden = self.pedido()
        tx = self.transaccion(orden, proveedor=self.proveedor_custom('wire_transfer'))
        self.env['dcasa.correo.envio']._encolar_pedidos(orden)
        self.assertFalse(self.avisos(orden), 'abrió el pago y no terminó: sigue siendo un carrito')
        tx._set_pending()
        tx._post_process()
        self.assertNotEqual(orden.state, 'sale')
        self.assertEqual(len(self.avisos(orden)), 1)
        self.assertEqual(orden._dcasa_correo_pedido_valores()['como'], 'transferencia')
        self.procesar()
        self.assertEqual(self.avisos(orden).estado, 'enviado')

    def test_pago_en_la_tienda_dice_pagas_al_retirar(self):
        self.encender()
        orden = self.pedido(carrier=self.retiro, envio=0.0)
        tx = self.transaccion(orden, proveedor=self.proveedor_custom('cash_on_delivery'))
        tx._set_pending()
        tx._post_process()
        self.assertEqual(orden.state, 'sale')
        self.assertEqual(orden._dcasa_correo_pedido_valores()['como'], 'tienda')
        self.assertEqual(len(self.avisos(orden)), 1)

    def test_si_se_cancela_antes_no_sale(self):
        self.encender()
        orden = self.pedido_confirmado()
        orden._action_cancel()
        self.procesar()
        self.assertEqual((self.avisos(orden).estado, self.avisos(orden).causa), ('omitido', 'cambio'))

    def test_apagado_sin_correo_o_del_equipo_no_encola(self):
        self.con_clave()   # el interruptor general, apagado
        self.assertFalse(self.avisos(self.pedido_confirmado()))
        self.encender()
        self.ICP.set_param(P_PEDIDO, False)
        self.assertFalse(self.avisos(self.pedido_confirmado()))
        self.ICP.set_param(P_PEDIDO, 'True')
        self.cliente.email = False
        self.assertFalse(self.avisos(self.pedido_confirmado()))
        self.cliente.email = 'cliente.pedido@example.com'
        mostrador = self.env['sale.order'].create({'partner_id': self.ana.id, 'order_line': [
            Command.create({'product_id': self.producto.id})]})
        mostrador.action_confirm()
        self.assertFalse(self.avisos(mostrador), 'una venta que no es de la tienda en línea')
        equipo = self.pedido()
        equipo.with_user(self.admin).action_confirm()
        self.assertFalse(self.avisos(equipo), 'la confirmó una persona del equipo')

    def test_la_compra_no_falla_si_encolar_revienta(self):
        self.encender()
        ruta = 'odoo.addons.dcasa_correo.models.correo_envio.DcasaCorreoEnvio._crear_si_no_existe'
        with patch(ruta, side_effect=Exception('se cayó la cola')), \
                self.assertLogs('odoo.addons.dcasa_correo.models.pedido_recibido', level='WARNING'):
            orden = self.pedido_confirmado()
        self.assertEqual(orden.state, 'sale')
        self.assertFalse(self.avisos(orden))
