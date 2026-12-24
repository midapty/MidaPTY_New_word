"""Las ventas pagadas, hacia TikTok (Events API), para que sepa qué anuncio vendió.

El cobro solo deja una fila aquí; un cron la manda después, así TikTok nunca frena una venta. Sale únicamente la compra
de quien aceptó las cookies, y sin nombre, correo ni celular: con la cookie y el clic de TikTok, la IP y el navegador,
los mismos datos que ya ve el píxel. La clave (``TIKTOK_EVENTS_TOKEN``) se lee del entorno al enviar y no se guarda.
"""
import calendar
import json
import logging
import os
import re
from datetime import timedelta

import requests

from odoo import api, fields, models, modules
from odoo.addons.dcasa_meta_eventos.models.meta_api import limpiar_error
from odoo.addons.website_dcasa.models.analitica import es_produccion
from odoo.addons.website_dcasa.models.analitica_eventos import id_de_item

_logger = logging.getLogger(__name__)

URL = 'https://business-api.tiktok.com/open_api/v1.3/event/track/'
VARIABLE_TOKEN = 'TIKTOK_EVENTS_TOKEN'
ESPERAS_MIN = (5, 15, 60, 360)
DIAS_PARA_ENVIAR = 6
DIAS_NAVEGADOR = 30     # un pedido que no se pagó en este tiempo pierde los datos del navegador
DIAS_FILAS = 180
LOTE = 200
RE_COOKIE = re.compile(r'^[\w.\-]{1,600}$')
CAMPOS = ('tiktok_ttp', 'tiktok_ttclid', 'tiktok_ip', 'tiktok_navegador', 'tiktok_tomado')


def clave():
    return (os.environ.get(VARIABLE_TOKEN) or '').strip()


class TiktokVenta(models.Model):
    _name = 'dcasa.tiktok.venta'
    _description = 'Venta avisada a TikTok'
    _order = 'id desc'
    _rec_name = 'move_id'

    move_id = fields.Many2one('account.move', 'Factura', readonly=True, required=True, ondelete='cascade')
    website_id = fields.Many2one('website', readonly=True, required=True, ondelete='cascade')
    estado = fields.Selection([
        ('pendiente', 'Pendiente'), ('enviada', 'Enviada'), ('descartada', 'No se envió')],
        default='pendiente', required=True, readonly=True, index=True)
    datos = fields.Text(readonly=True, groups='base.group_system')
    momento = fields.Datetime('Pagada', readonly=True, required=True)
    proximo_intento = fields.Datetime('Próximo intento', readonly=True)
    intentos = fields.Integer(readonly=True)
    ultimo_error = fields.Char('Último error', readonly=True)

    _una_por_factura = models.Constraint('UNIQUE(move_id)', 'Esa venta ya se avisó.')

    @api.model
    def _encolar(self, move):
        """La compra web de una factura recién pagada. Sin permiso de la persona no se guarda nada."""
        pedido = move._dcasa_meta_pedido_web()
        sitio = pedido.website_id
        if not (pedido.tiktok_tomado and sitio.tiktok_ventas):
            return
        if self.search_count([('move_id', '=', move.id)], limit=1):
            return
        compra = move._dcasa_meta_custom_data()
        if not compra['contents'] or compra['value'] <= 0:
            return
        ahora = fields.Datetime.now()
        producto = self.env['product.product'].browse
        usuario = {'ttp': pedido.tiktok_ttp, 'ttclid': pedido.tiktok_ttclid, 'ip': pedido.tiktok_ip,
                   'user_agent': pedido.tiktok_navegador}
        self.create({'move_id': move.id, 'website_id': sitio.id, 'momento': ahora, 'datos': json.dumps({
            'event': 'Purchase', 'event_time': calendar.timegm(ahora.utctimetuple()), 'event_id': f'factura-{move.id}',
            'user': {campo: valor for campo, valor in usuario.items() if valor},
            'page': {'url': f'{sitio.get_base_url()}/shop/confirmation'},
            'properties': {
                'currency': compra['currency'], 'value': compra['value'], 'content_type': 'product',
                'contents': [{
                    'content_id': id_de_item(producto(int(linea['id']))), 'quantity': linea['quantity'],
                    'price': linea['item_price']} for linea in compra['contents']]},
        })})
        pedido._tiktok_olvidar()
        self.env.ref('dcasa_tiktok.cron_ventas')._trigger()

    @api.model
    def _cron_enviar(self):
        ahora = fields.Datetime.now()
        self.search([('estado', '=', 'pendiente'), ('momento', '<', ahora - timedelta(days=DIAS_PARA_ENVIAR))])\
            ._descartar(self.env._('Pasaron varios días sin poder enviarla.'))
        self.search([('create_date', '<', ahora - timedelta(days=DIAS_FILAS))]).unlink()
        self.env['sale.order'].search([
            ('tiktok_tomado', '<', ahora - timedelta(days=DIAS_NAVEGADOR))])._tiktok_olvidar()
        if not (clave() and es_produccion()):
            return
        ventas = self.search([('estado', '=', 'pendiente'), ('website_id.tiktok_ventas', '=', True),
                              '|', ('proximo_intento', '=', False), ('proximo_intento', '<=', ahora)],
                             order='id', limit=LOTE)
        for faltan, venta in zip(range(len(ventas) - 1, -1, -1), ventas, strict=True):
            venta._enviar()
            # Cada una queda guardada antes de la siguiente: un corte no repite las que ya salieron.
            if not modules.module.current_test and not self.env['ir.cron']._commit_progress(1, remaining=faltan):
                break

    def _descartar(self, motivo):
        self.write({'estado': 'descartada', 'datos': False, 'proximo_intento': False, 'ultimo_error': motivo})

    def _enviar(self):
        self.ensure_one()
        if self.move_id.state != 'posted' or self.move_id.payment_state not in ('paid', 'in_payment'):
            self._descartar(self.env._('La factura se anuló o dejó de estar pagada.'))
            return
        token = clave()
        try:
            respuesta = requests.post(URL, headers={'Access-Token': token}, timeout=(5, 20), json={
                'event_source': 'web', 'event_source_id': self.website_id.tiktok_pixel_id,
                'data': [json.loads(self.datos)]})
            cuerpo = respuesta.json()
            # TikTok contesta 200 también cuando rechaza: lo que vale es ``code``.
            error = '' if respuesta.ok and cuerpo.get('code') == 0 else \
                f"HTTP {respuesta.status_code} · {cuerpo.get('code')} · {cuerpo.get('message')}"
        except (requests.RequestException, ValueError, AttributeError) as fallo:
            error = f'{type(fallo).__name__}: {fallo}'
        if not error:
            self.write({'estado': 'enviada', 'datos': False, 'proximo_intento': False, 'ultimo_error': False,
                        'intentos': self.intentos + 1})
            return
        error = limpiar_error(error, token)
        espera = ESPERAS_MIN[min(self.intentos, len(ESPERAS_MIN) - 1)]
        self.write({'intentos': self.intentos + 1, 'ultimo_error': error,
                    'proximo_intento': fields.Datetime.now() + timedelta(minutes=espera)})
        _logger.warning('TikTok: no recibió la venta de la factura %s: %s', self.move_id.id, error)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    tiktok_ttp = fields.Char(groups='base.group_system', copy=False, readonly=True)
    tiktok_ttclid = fields.Char(groups='base.group_system', copy=False, readonly=True)
    tiktok_ip = fields.Char(groups='base.group_system', copy=False, readonly=True)
    tiktok_navegador = fields.Char(groups='base.group_system', copy=False, readonly=True)
    tiktok_tomado = fields.Datetime(groups='base.group_system', copy=False, readonly=True)

    def _tiktok_olvidar(self):
        self.write(dict.fromkeys(CAMPOS, False))

    def _tiktok_tomar(self, cookies, ip, navegador):
        def limpia(nombre):
            valor = (cookies.get(nombre) or '').strip()
            return valor if RE_COOKIE.match(valor) else False
        self.write({
            'tiktok_ttp': limpia('_ttp') or self.tiktok_ttp, 'tiktok_ttclid': limpia('ttclid') or self.tiktok_ttclid,
            'tiktok_ip': ip, 'tiktok_navegador': (navegador or '')[:512], 'tiktok_tomado': fields.Datetime.now()})


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _invoice_paid_hook(self):
        resultado = super()._invoice_paid_hook()
        for move in self.filtered(lambda m: m.move_type == 'out_invoice' and m.payment_state in ('paid', 'in_payment')):
            try:
                with self.env.cr.savepoint():
                    self.env['dcasa.tiktok.venta'].sudo()._encolar(move.sudo())
            except Exception:  # el cobro manda: un fallo de TikTok queda en el registro
                _logger.exception('TikTok: no se pudo anotar la venta de la factura %s', move.id)
        return resultado
