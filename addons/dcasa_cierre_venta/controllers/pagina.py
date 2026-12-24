"""Datos, entrega y pago en una sola página (docs/CIERRE_DE_VENTA.md).

La página es ``/shop/payment``. Los pasos de antes (``/shop/checkout`` y la primera dirección de ``/shop/address``)
llevan ahí; con el interruptor apagado nada cambia. Por dentro se dibujan las mismas plantillas de Odoo, sin su marco
(``cierre_sin_marco``), así todo lo que otros módulos les agregan (el mapa, las entregas, los permisos de Meta) sale
igual.

Mientras falta la dirección (``formulario``) la página lleva el formulario y NO lleva el permiso para cobrar
(``access_token``): se cobra solo después de guardarla y volver a dibujar el total.
"""
from odoo import http
from odoo.addons.dcasa_ubicacion.controllers.checkout import UbicacionCheckout
from odoo.addons.website_sale.controllers.cart import Cart
from odoo.http import request

PAGINA = '/shop/payment'
DE_LA_PAGINA = 'tienda_una_pagina'    # el formulario se mandó desde esta página
EDITANDO = 'X-Tienda-Direccion'      # la página ya tiene el formulario abierto y solo refresca lo demás


def _encendido():
    return request.website._impulso_on('pago_una_pagina')


class PagoEnUnaPagina(UbicacionCheckout):

    def _cierre_en_pagina(self):
        """Lo de esta petición: ``{'formulario': bool}`` mientras se arma la página; ``None`` si no."""
        return getattr(request, '_cierre_pagina', None)

    def _check_addresses(self, order_sudo):
        pagina = self._cierre_en_pagina()
        if pagina and pagina['formulario']:
            return None     # la dirección se pide aquí mismo
        return super()._check_addresses(order_sudo)

    @http.route()
    def shop_checkout(self, try_skip_step=None, **query_params):
        respuesta = super().shop_checkout(try_skip_step=try_skip_step, **query_params)
        if self._cierre_en_pagina() or not _encendido() or self._check_cart(request.cart):
            return respuesta
        return request.redirect(PAGINA)

    @http.route()
    def shop_address(self, partner_id=None, address_type='billing', use_delivery_as_billing=None, **query_params):
        orden = request.cart
        if _encendido() and orden and orden.state == 'draft' and orden.order_line and request.env.user._is_public():
            if orden._is_anonymous_cart():
                return request.redirect(PAGINA)
            if not partner_id and not request.httprequest.args:
                return request.redirect(PAGINA)
            if str(partner_id) == str(orden.partner_shipping_id.id) and not orden.only_services:
                del_chat = '&dcasa_chat=1' if query_params.get('dcasa_chat') else ''
                return request.redirect(f'{PAGINA}?direccion=1{del_chat}')
        return super().shop_address(partner_id=partner_id, address_type=address_type,
                                    use_delivery_as_billing=use_delivery_as_billing, **query_params)

    @http.route()
    def shop_address_submit(self, partner_id=None, address_type='billing', use_delivery_as_billing=None,
                            callback=None, **form_data):
        orden = request.cart
        if form_data.pop(DE_LA_PAGINA, None) and not partner_id and orden and request.env.user._is_public() \
                and not orden._is_anonymous_cart():
            # Se fue la señal después de guardar y el cliente volvió a tocar: es la misma dirección, corregida. Sin esto
            # se creaba otra, solo de facturación, y el pedido salía a la primera.
            partner_id = orden.partner_shipping_id.id
            address_type = 'billing' if orden.only_services else 'delivery'
            use_delivery_as_billing = 'true' if orden.partner_shipping_id == orden.partner_invoice_id else None
        return super().shop_address_submit(partner_id=partner_id, address_type=address_type,
                                           use_delivery_as_billing=use_delivery_as_billing, callback=callback,
                                           **form_data)

    def _cierre_falta_direccion(self, orden):
        if orden._is_anonymous_cart():
            return True
        destino = orden.partner_shipping_id
        return not orden.only_services and not self._check_delivery_address(destino) \
            and destino._can_be_edited_by_current_customer(order_sudo=orden)

    @http.route()
    def shop_payment(self, direccion=None, **post):
        orden = request.cart
        if not _encendido() or not orden or orden.state != 'draft' or not orden.order_line:
            return super().shop_payment(**post)
        editando = (direccion or request.httprequest.headers.get(EDITANDO)) and request.env.user._is_public()
        pagina = {'formulario': bool(self._cierre_falta_direccion(orden) or editando)}
        request._cierre_pagina = pagina
        try:
            if redireccion := self._check_cart_and_addresses(orden):
                return redireccion
            request.session['sale_last_order_id'] = orden.id
            pagina['espera'] = pagina['formulario'] and orden._cierre_envio_espera_direccion()
            if pagina['espera']:
                valores = dict(self._prepare_checkout_page_values(orden),
                               delivery_methods=request.env['delivery.carrier'])
            else:
                valores = dict(self.shop_checkout().qcontext)       # deja puesta la entrega preferida
            Vista = request.env['ir.ui.view']
            comun = {'cierre_sin_marco': True, 'cierre_pagina': pagina}
            pagina['entrega'] = Vista._render_template('website_sale.checkout', valores | comun)
            if pagina['formulario']:
                direccion = self._cierre_valores_direccion(orden)
                # El país no se pregunta si es el de la tienda; el de una dirección de afuera sí se ve.
                pagina['pais_de_la_tienda'] = direccion['country'] == orden.website_id.company_id.country_id
                pagina['direccion'] = Vista._render_template('website_sale.address', direccion | comun)
            return super().shop_payment(**post)
        finally:
            request._cierre_pagina = None

    def _cierre_valores_direccion(self, orden):
        partner_id = None if orden._is_anonymous_cart() else orden.partner_shipping_id.id
        partner, tipo = self._prepare_address_update(
            orden, partner_id=partner_id, address_type='delivery' if partner_id else 'billing')
        valores = self._prepare_address_form_values(
            partner, address_type=tipo, order_sudo=orden,
            use_delivery_as_billing=bool(partner) and partner == orden.partner_shipping_id == orden.partner_invoice_id)
        if not valores.get('country'):
            # Una cuenta sin país (recién creada): el de la tienda, como a quien compra sin cuenta.
            pais = orden.website_id.company_id.country_id
            valores.update(country=pais, country_states=pais.state_ids)
        return valores

    def _get_shop_payment_values(self, order, **kwargs):
        valores = super()._get_shop_payment_values(order, **kwargs)
        if pagina := self._cierre_en_pagina():
            valores['cierre_pagina'] = pagina
            if pagina['formulario']:
                # Lo que falte se resuelve con la dirección, y sin este permiso no hay cobro que abrir.
                valores.update(errors=[], access_token='')
        return valores


class CarritoConEntrega(Cart):

    @http.route()
    def cart(self, *args, **kwargs):
        if request.cart and request.website._impulso_on('envio_carrito'):
            request.cart._cierre_poner_entrega()
        return super().cart(*args, **kwargs)
