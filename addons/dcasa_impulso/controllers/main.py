import json
import time

from odoo import http
from odoo.http import request


class Impulso(http.Controller):

    @http.route('/impulso/hora', type='http', auth='public', website=True, methods=['GET'], sitemap=False,
                readonly=True)
    def hora(self, **kwargs):
        """La hora del SERVIDOR (milisegundos desde 1970). Las cuentas regresivas se miden contra esta hora, no la del
        celular, y la respuesta nunca se guarda (ni en el navegador ni en el borde)."""
        return request.make_response(
            json.dumps({'ahora': int(time.time() * 1000)}),
            headers=[('Content-Type', 'application/json'), ('Cache-Control', 'no-store, max-age=0')])
