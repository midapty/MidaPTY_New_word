"""El enlace del chofer (``/repartidor/<secreto>``) con sus botones: «Ya entregué» y «Anoté el efectivo».

La llave es el secreto del enlace (192 bits al azar, lo cambia Gerencia). Cada POST: JSON, del mismo sitio
(``Sec-Fetch-Site`` u ``Origin``), de a lo sumo 2 KB, con tope por conexión; la entrega se busca por una clave al azar
y solo si la lleva ESE chofer. Todo lo que falle da el mismo 404. **Ningún monto viaja en la petición**: el servidor
calcula lo que falta cobrar. Lo que el chofer anota es efectivo (queda en el libro, que Caja corrige con un asiento
contrario); lo cobrado por Yappy o tarjeta lo confirma solo la pasarela (``dcasa_cobro_entrega``).
"""

import logging

from odoo import http
from odoo.addons.dcasa_cobro_entrega.controllers.cobro import _mismo_origen
from odoo.addons.dcasa_ubicacion.controllers.publico import (
    MAX_CUERPO,
    _cabeceras,
    _cuerpo,
    _demasiado,
    _json,
    _limite,
    _pagina,
)
from odoo.addons.dcasa_ubicacion.controllers.repartidor import Repartidor
from odoo.addons.dcasa_ubicacion.models.repartidor import RUTA_REPARTIDOR
from odoo.exceptions import UserError
from odoo.http import request
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

_logger = logging.getLogger(__name__)

NO_ENCONTRADO = {'error': 'No encontrado.'}


def _no_encontrado(en_json=True):
    if en_json:
        return _json(NO_ENCONTRADO, 404)
    return request.make_response(
        'Not Found', status=404, headers=_cabeceras(**{'Content-Type': 'text/plain; charset=utf-8'})
    )


class RepartidorAuto(Repartidor):
    @http.route()
    def repartidor_pagina(self, token, **_parametros):
        if _limite():
            return _demasiado(en_json=False)
        transportista = request.env['dcasa.transportista']._del_secreto(token)
        if not transportista:
            return _no_encontrado(False)
        chofer = transportista._chofer_del_enlace()
        valores = {
            'empresa': request.env.company.sudo().name,
            'repartidor': transportista.name,
            'entregas': transportista._para_el_repartidor(),
            'token': token,
            'resumen': None,
        }
        if chofer:
            valores['resumen'] = transportista._resumen_del_repartidor(chofer)
        respuesta = _pagina('dcasa_ubicacion.repartidor_pagina', valores)
        cookie = transportista._cookie_para_cobrar()
        if cookie:
            nombre, valor, opciones = cookie
            respuesta.set_cookie(nombre, valor, **opciones)
        return respuesta

    # --- Los dos botones -------------------------------------------------------------------------------------------

    def _puerta(self, token):
        """``(transportista, chofer, cuerpo)`` o ``(None, None, respuesta)`` con el error ya armado."""
        if _limite():
            return None, None, _demasiado()
        if (request.httprequest.mimetype or '').lower() != 'application/json' or not _mismo_origen():
            return None, None, _json({'error': 'Petición no válida.'}, 403)
        cuerpo = _cuerpo()
        if cuerpo is None:
            return None, None, _json({'error': 'Petición no válida.'}, 400)
        transportista = request.env['dcasa.transportista']._del_secreto(token)
        chofer = transportista._chofer_del_enlace() if transportista else None
        if not chofer or chofer.estado != 'activo' or not chofer.active:
            return None, None, _no_encontrado()
        return transportista, chofer, cuerpo

    def _entrega_de(self, transportista, cuerpo):
        codigo = cuerpo.get('codigo')
        if not isinstance(codigo, str) or not 8 <= len(codigo) <= 40:
            return None
        entrega = request.env['dcasa.chofer.entrega'].sudo().search([('codigo', '=', codigo)], limit=1)
        if not entrega or entrega.picking_id.dcasa_transportista_id != transportista:
            return None
        return entrega

    @http.route(
        RUTA_REPARTIDOR + '<string:token>/entregada',
        type='http',
        auth='public',
        methods=['POST'],
        csrf=False,
        save_session=False,
        max_content_length=MAX_CUERPO,
    )
    def entregada(self, token, **_parametros):
        """«Ya entregué»: la entrega pasa a «Entregada» (con su línea en el libro). Dos toques seguidos: el segundo
        solo dice que ya estaba."""
        transportista, chofer, cuerpo = self._puerta(token)
        if transportista is None:
            return cuerpo
        entrega = self._entrega_de(transportista, cuerpo)
        if not entrega:
            return _no_encontrado()
        try:
            if entrega.estado == 'entregada':
                return _json({'ok': True, 'ya': True, 'mensaje': 'Ya estaba marcado como entregado.'})
            entrega._marcar(chofer, 'entregada', nota=request.env._('Lo marcó el chofer desde su enlace.'))
        except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
            raise
        except UserError as error:
            return _json({'ok': False, 'error': str(error.args[0])}, 409)
        return _json({'ok': True, 'mensaje': 'Listo: quedó entregado.'})

    @http.route(
        RUTA_REPARTIDOR + '<string:token>/efectivo',
        type='http',
        auth='public',
        methods=['POST'],
        csrf=False,
        save_session=False,
        max_content_length=MAX_CUERPO,
    )
    def efectivo(self, token, **_parametros):
        """«Anoté el efectivo»: el servidor anota lo que falta cobrar del pedido (el chofer no manda ningún monto)."""
        transportista, chofer, cuerpo = self._puerta(token)
        if transportista is None:
            return cuerpo
        entrega = self._entrega_de(transportista, cuerpo)
        if not entrega:
            return _no_encontrado()
        try:
            monto = request.env['dcasa.efectivo.movimiento'].sudo()._anotar_del_chofer(entrega.picking_id, chofer)
        except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
            raise
        except UserError as error:
            return _json({'ok': False, 'error': str(error.args[0])}, 409)
        if not monto:
            return _json({'ok': True, 'ya': True, 'mensaje': 'Ya estaba anotado.'})
        simbolo = request.env.company.currency_id.symbol or '$'
        return _json({'ok': True, 'monto': monto, 'mensaje': f'Anotado: {simbolo} {monto:,.2f} en efectivo.'})
