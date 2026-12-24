"""Las ventas hacia TikTok: solo pagadas, solo con permiso, sin datos de la persona y sin frenar un cobro. ``requests``
está sustituido: nada sale a TikTok."""
import json
import os
from datetime import timedelta
from unittest.mock import MagicMock, patch

import requests

from odoo import Command, fields
from odoo.addons.dcasa_tiktok.models import venta as modulo
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tools import mute_logger

PIXEL = 'C4ABCDEFGH1234567890'
TOKEN = 'clave-inventada-de-tiktok'


def contesta(codigo=0, estado=200, mensaje='OK'):
    respuesta = MagicMock(status_code=estado, ok=estado < 400)
    respuesta.json.return_value = {'code': codigo, 'message': mensaje}
    return respuesta


class _Ventas:

    def setUp(self):
        super().setUp()
        self.post = MagicMock(return_value=contesta())
        for parche in (patch.dict(os.environ, {'DCASA_ENTORNO': 'produccion', modulo.VARIABLE_TOKEN: TOKEN}),
                       patch.object(modulo.requests, 'post', self.post)):
            parche.start()
            self.addCleanup(parche.stop)
        self.sitio = self.env.ref('website.default_website')
        self.sitio._tiktok_guardar(PIXEL, True, True)
        self.Venta = self.env['dcasa.tiktok.venta']
        self.crema = self.env['product.product'].create({
            'name': 'Crema de prueba', 'type': 'consu', 'list_price': 30, 'is_published': True,
            'taxes_id': [Command.clear()]})
        self.cliente = self.env['res.partner'].create({
            'name': 'Persona Inventada', 'email': 'persona@example.com', 'phone': '6000-1234'})

    def _pedido(self, permiso=True):
        pedido = self.env['sale.order'].create({
            'partner_id': self.cliente.id, 'website_id': self.sitio.id,
            'order_line': [Command.create({'product_id': self.crema.id, 'product_uom_qty': 2})]})
        if permiso:
            pedido._tiktok_tomar({'_ttp': 'abc.DEF-1', 'ttclid': 'E.C.P.clic'}, '190.0.0.1', 'Mozilla/5.0')
        return pedido

    def _pagar(self, pedido):
        pedido.action_confirm()
        factura = pedido._create_invoices()
        factura.action_post()
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids).create({})._create_payments()
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        return factura

    def _venta(self, factura):
        return self.Venta.search([('move_id', '=', factura.id)])


@tagged('post_install', '-at_install')
class TestVentas(_Ventas, TransactionCase):

    def test_la_venta_pagada_sale_una_vez_y_sin_datos_de_la_persona(self):
        pedido = self._pedido()
        factura = self._pagar(pedido)
        self.assertFalse(self.post.called, 'El cobro no habla con TikTok')
        self.assertFalse(pedido.tiktok_tomado or pedido.tiktok_ip or pedido.tiktok_ttp)
        self.Venta._cron_enviar()
        self.Venta._cron_enviar()
        self.post.assert_called_once()
        envio = self.post.call_args.kwargs
        self.assertEqual(envio['headers']['Access-Token'], TOKEN)
        self.assertEqual((envio['json']['event_source'], envio['json']['event_source_id']), ('web', PIXEL))
        [evento] = envio['json']['data']
        self.assertEqual((evento['event'], evento['event_id']), ('Purchase', f'factura-{factura.id}'))
        self.assertEqual(evento['user'], {
            'ttp': 'abc.DEF-1', 'ttclid': 'E.C.P.clic', 'ip': '190.0.0.1', 'user_agent': 'Mozilla/5.0'})
        self.assertEqual((evento['properties']['value'], evento['properties']['currency']),
                         (60, factura.currency_id.name))
        self.assertEqual(evento['properties']['contents'], [{
            'content_id': self.crema.dcasa_codigo_publico or str(self.crema.id), 'quantity': 2, 'price': 30}])
        texto = json.dumps(envio['json'])
        for dato in ('Persona', 'persona@', '6000', TOKEN):
            self.assertNotIn(dato, texto)
        venta = self._venta(factura)
        self.assertEqual((venta.estado, venta.datos), ('enviada', False))

    def test_sin_permiso_o_apagado_no_queda_nada(self):
        self.assertFalse(self._venta(self._pagar(self._pedido(permiso=False))))
        self.sitio._tiktok_guardar(PIXEL, True, False)
        self.assertFalse(self._venta(self._pagar(self._pedido())))

    def test_sin_clave_o_fuera_de_produccion_espera(self):
        factura = self._pagar(self._pedido())
        for entorno in ({modulo.VARIABLE_TOKEN: ''}, {'DCASA_ENTORNO': 'staging'}):
            with patch.dict(os.environ, entorno):
                self.Venta._cron_enviar()
        self.assertFalse(self.post.called)
        self.assertEqual(self._venta(factura).estado, 'pendiente')

    @mute_logger('odoo.addons.dcasa_tiktok.models.venta')
    def test_si_tiktok_falla_se_reintenta_y_la_clave_no_queda_escrita(self):
        venta = self._venta(self._pagar(self._pedido()))
        for fallo in (contesta(40105, mensaje=f'token {TOKEN} invalid'), contesta(0, estado=500)):
            self.post.return_value = fallo
            venta.proximo_intento = False
            self.Venta._cron_enviar()
            self.assertEqual(venta.estado, 'pendiente')
            self.assertTrue(venta.ultimo_error and venta.proximo_intento > fields.Datetime.now())
            self.assertNotIn(TOKEN, venta.ultimo_error)
        self.post.side_effect = requests.ConnectionError('sin red')
        venta.proximo_intento = False
        self.Venta._cron_enviar()
        self.assertEqual(venta.intentos, 3)
        self.Venta._cron_enviar()
        self.assertEqual(venta.intentos, 3, 'Espera su hora')
        venta.momento = fields.Datetime.now() - timedelta(days=7)
        self.Venta._cron_enviar()
        self.assertEqual((venta.estado, venta.datos), ('descartada', False))

    def test_una_factura_anulada_no_se_avisa(self):
        factura = self._pagar(self._pedido())
        factura.button_draft()
        self.Venta._cron_enviar()
        self.assertFalse(self.post.called)
        self.assertEqual(self._venta(factura).estado, 'descartada')

    def test_un_error_no_frena_el_cobro(self):
        with patch.object(type(self.Venta), '_encolar', side_effect=ValueError), \
                mute_logger('odoo.addons.dcasa_tiktok.models.venta'):
            self._pagar(self._pedido())

    def test_los_datos_de_un_pedido_sin_pagar_se_borran(self):
        pedido = self._pedido()
        pedido.tiktok_tomado = fields.Datetime.now() - timedelta(days=31)
        self.Venta._cron_enviar()
        self.assertFalse(pedido.tiktok_ip or pedido.tiktok_navegador)

    def test_ventas_solo_con_el_pixel_encendido(self):
        self.sitio._tiktok_guardar(PIXEL, False, True)
        self.assertFalse(self.sitio.tiktok_ventas)
        with self.assertRaises(ValidationError):
            self.sitio.tiktok_ventas = True


@tagged('post_install', '-at_install')
class TestVentasAlPagar(_Ventas, HttpCase):

    def _checkout(self, cookies):
        self.opener.cookies.update(cookies)
        self.assertEqual(self.url_open('/shop/checkout').status_code, 200)

    def test_el_pedido_toma_los_datos_solo_con_las_cookies_aceptadas(self):
        self.make_jsonrpc_request('/shop/cart/add', {
            'product_template_id': self.crema.product_tmpl_id.id, 'product_id': self.crema.id, 'quantity': 1})
        pedido = self.env['sale.order'].search([('order_line.product_id', '=', self.crema.id)])
        self._checkout({'_ttp': 'abc', 'ttclid': 'clic<script>'})
        self.assertFalse(pedido.tiktok_tomado)
        acepta = json.dumps({'required': True, 'optional': True}, separators=(',', ':'))
        self._checkout({'website_cookies_bar': acepta})
        self.assertEqual((pedido.tiktok_ttp, pedido.tiktok_ttclid), ('abc', False))
        self.assertTrue(pedido.tiktok_tomado and pedido.tiktok_ip and pedido.tiktok_navegador)
        self._checkout({'website_cookies_bar': acepta.replace('"optional":true', '"optional":false')})
        self.assertFalse(pedido.tiktok_tomado or pedido.tiktok_ttp)
