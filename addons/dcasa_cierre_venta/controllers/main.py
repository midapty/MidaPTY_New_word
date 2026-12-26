from odoo import http
from odoo.addons.website_sale.controllers.main import WebsiteSale
from odoo.exceptions import UserError
from odoo.http import request

from ..models.pago_adelantado import EN_LA_TIENDA

CLAVE_DE_AVISO = 'dcasa_cierre_aviso'


class CierreDeVenta(WebsiteSale):

    @http.route('/impulso/carrito', type='http', auth='public', website=True, methods=['GET'], sitemap=False)
    def cierre_carrito(self, **kwargs):
        """El contenido del carrito al lado. Es de cada visitante: nunca se guarda, ni en el borde ni en el
        navegador."""
        if not request.website._impulso_on('carrito_lateral'):
            return request.not_found()
        if request.cart and request.website._impulso_on('envio_carrito'):
            request.cart._cierre_poner_entrega()
        respuesta = request.render('dcasa_cierre_venta.carrito_lateral_contenido', {'website_sale_order': request.cart})
        respuesta.headers['Cache-Control'] = 'no-store, max-age=0'
        return respuesta

    @http.route('/impulso/extra/agregar', type='http', auth='public', website=True, methods=['POST'], sitemap=False)
    def cierre_extra_agregar(self, product_template_id=None, **kwargs):
        """Suma el producto que la pantalla de pago ofrece ahora (y solo ese)."""
        orden = request.cart
        item = orden._cierre_extra_ofrecido() if orden else None
        if item and str(item['producto'].id) == product_template_id and not orden._cierre_pago_hecho():
            try:
                datos = orden._cart_add(product_id=item['variante'].id, quantity=1)
                orden.order_line.browse(datos['line_id']).sudo().dcasa_extra_pago = True
                orden._verify_cart_after_update()
            except UserError as error:
                request.session[CLAVE_DE_AVISO] = str(error)
        return request.redirect('/shop/payment')

    @http.route('/impulso/extra/quitar', type='http', auth='public', website=True, methods=['POST'], sitemap=False)
    def cierre_extra_quitar(self, **kwargs):
        orden = request.cart
        if orden and not orden._cierre_pago_hecho():
            for linea in orden._cierre_extra_lineas():
                # Si después agregó más del mismo desde la tienda, esos se quedan.
                queda = linea.product_uom_qty - 1
                linea.sudo().dcasa_extra_pago = False
                orden._cart_update_line_quantity(linea.id, queda)
            orden._verify_cart_after_update()
        return request.redirect('/shop/payment')

    @http.route('/impulso/pago/forma', type='http', auth='public', website=True, methods=['POST'], sitemap=False)
    def cierre_forma_de_pago(self, forma=None, **kwargs):
        orden = request.cart
        if orden:
            try:
                orden._cierre_escoger_pago(forma)
            except UserError as error:
                request.session[CLAVE_DE_AVISO] = str(error)
        return request.redirect('/shop/payment')

    def _get_shop_payment_values(self, order, **kwargs):
        if order:
            order._cierre_preparar_pago()
            request.update_context(**{EN_LA_TIENDA: True})
        valores = super()._get_shop_payment_values(order, **kwargs)
        valores['cierre_aviso'] = request.session.pop(CLAVE_DE_AVISO, '')
        return valores
