"""``/dcasa/alertas``: lo que cuenta la campana de la barra superior (models/alertas.py). Solo lectura."""
from odoo import http
from odoo.http import request


class Alertas(http.Controller):

    @http.route('/dcasa/alertas', type='jsonrpc', auth='user', methods=['POST'])
    def alertas(self):
        return request.env['dcasa.alertas']._contar()
