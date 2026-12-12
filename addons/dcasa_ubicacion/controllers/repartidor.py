"""``GET /repartidor/<secreto>``: las entregas de UN transportista (models/repartidor.py).

El secreto es la llave (192 bits al azar; Caja lo cambia en el transportista). Secreto malo, vencido o de un
transportista archivado: el mismo 404 de texto plano. Sin sesión de Odoo, sin caché, sin indexar, 60 peticiones por
minuto por IP (como la página del chofer).

Si el módulo de cobro (``dcasa_cobro_entrega``) está instalado y encendido, abrir este enlace también pone UNA cookie
firmada (``SameSite=Lax``, solo la ruta ``/entrega/``) que es lo único que deja cobrar desde la página del QR de una
entrega: el QR del comprobante lo puede tener el cliente, así que el QR solo deja VER (``_cookie_para_cobrar``).
"""
from odoo import http
from odoo.http import request

from ..models.repartidor import RUTA_REPARTIDOR
from .publico import _cabeceras, _demasiado, _limite, _pagina


class Repartidor(http.Controller):

    @http.route(RUTA_REPARTIDOR + '<string:token>', type='http', auth='public', methods=['GET'], csrf=False,
                save_session=False)
    def repartidor_pagina(self, token, **_parametros):
        if _limite():
            return _demasiado(en_json=False)
        transportista = request.env['dcasa.transportista']._del_secreto(token)
        if not transportista:
            return request.make_response('Not Found', status=404, headers=_cabeceras(**{
                'Content-Type': 'text/plain; charset=utf-8'}))
        respuesta = _pagina('dcasa_ubicacion.repartidor_pagina', {
            'empresa': request.env.company.sudo().name, 'repartidor': transportista.name,
            'entregas': transportista._para_el_repartidor()})
        cookie = transportista._cookie_para_cobrar()
        if cookie:
            nombre, valor, opciones = cookie
            respuesta.set_cookie(nombre, valor, **opciones)
        return respuesta
