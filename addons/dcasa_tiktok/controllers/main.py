"""Al pagar, con las cookies aceptadas, el pedido guarda la cookie y el clic de TikTok para avisar la venta después."""
import logging

from odoo.addons.dcasa_meta_eventos.controllers.main import consentimiento_navegador
from odoo.addons.website_sale.controllers.main import WebsiteSale
from odoo.http import request, route

_logger = logging.getLogger(__name__)


def tomar_navegador(pedido):
    if not pedido or not request.website.sudo().tiktok_ventas:
        return
    pedido = pedido.sudo()
    try:
        with request.env.cr.savepoint():
            if request.website.sudo()._tiktok_del_sitio() and consentimiento_navegador():
                peticion = request.httprequest
                pedido._tiktok_tomar(peticion.cookies, peticion.remote_addr, peticion.user_agent.string)
            elif pedido.tiktok_tomado:
                pedido._tiktok_olvidar()   # retiró el permiso
    except Exception:  # la compra sigue aunque falle la medición
        _logger.exception('TikTok: no se pudieron tomar los datos del pedido %s', pedido.id)


class TiktokCheckout(WebsiteSale):

    @route()
    def shop_checkout(self, try_skip_step=None, **query_params):
        respuesta = super().shop_checkout(try_skip_step=try_skip_step, **query_params)
        tomar_navegador(request.cart)
        return respuesta

    @route()
    def shop_payment_confirmation(self, **post):
        respuesta = super().shop_payment_confirmation(**post)
        pedido = request.env['sale.order'].sudo().browse(request.session.get('sale_last_order_id')).exists()
        if not pedido.invoice_ids.filtered(lambda m: m.payment_state in ('paid', 'in_payment')):
            tomar_navegador(pedido)
        return respuesta
