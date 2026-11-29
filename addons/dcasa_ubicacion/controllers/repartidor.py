"""``GET /repartidor/<secreto>``: las entregas de UN transportista (models/repartidor.py).

El secreto es la llave (192 bits al azar; Caja lo cambia en el transportista). Secreto malo, vencido o de un
transportista archivado: el mismo 404 de texto plano. Sin sesión ni cookie, sin caché, sin indexar, 60 peticiones por
minuto por IP (como la página del motorizado).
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
        return _pagina('dcasa_ubicacion.repartidor_pagina', {
            'empresa': request.env.company.sudo().name, 'repartidor': transportista.name,
            'entregas': transportista._para_el_repartidor()})
