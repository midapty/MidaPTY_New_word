from odoo import http
from odoo.http import request


class ZonasCheckout(http.Controller):

    @http.route('/dcasa/zona/agencia', type='jsonrpc', auth='public', website=True, methods=['POST'])
    def dcasa_zona_agencia(self, agencia_id=None, **_kw):
        """La agencia donde retira, escogida en el paso de entrega: solo una de su lugar y solo en su carrito."""
        orden = request.cart
        return {'ok': bool(orden and isinstance(agencia_id, int) and orden._dcasa_zona_escoger_agencia(agencia_id))}
