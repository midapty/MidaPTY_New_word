"""Lo que el pedido le cuenta al pago en una sola página y al carrito: la entrega con su precio y las opiniones."""
from odoo import models
from odoo.exceptions import ValidationError
from odoo.http import request

OPINIONES_AL_PAGAR = 2


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _cierre_envio_espera_direccion(self):
        """¿Todavía no se puede decir el precio de la entrega porque depende de la dirección? Quien ponga precios por
        lugar lo contesta aquí (el envío por provincia: dcasa_envio_zonas)."""
        self.ensure_one()
        orden = self.sudo()
        return orden._dcasa_flete_activo() and not orden._dcasa_envio_por_ubicacion()

    def _cierre_poner_entrega(self):
        """Pone en el carrito la entrega que el pago pondría de todos modos, para que el total ya la traiga. No toca una
        que ya está, ni una venta con un pago abierto."""
        self.ensure_one()
        orden = self.sudo()
        if orden.state != 'draft' or orden.carrier_id or not orden._has_deliverable_products() \
                or orden._dcasa_pago_en_curso() or orden._cierre_envio_espera_direccion():
            return
        metodo = orden._get_preferred_delivery_method(orden._get_delivery_methods())
        if metodo:
            orden._set_delivery_method(metodo)

    def _cierre_sin_entrega(self):
        """¿Con la dirección que dio, no hay quien le lleve este pedido? Lo contesta quien sabe de lugares (el envío por
        provincia: dcasa_envio_zonas)."""
        self.ensure_one()
        return False

    def _cierre_entrega_linea(self):
        """La entrega como la lee el cliente en el carrito: ``{'nombre', 'monto', 'texto'}``, con ``texto`` en lugar del
        monto si no hay un precio que decir. ``sin_entrega``: a su dirección no se
        llega, y la entrega que quedó puesta de antes ya no se nombra ni se dice «por cotizar». ``None`` si el
        interruptor está apagado o no hay nada que entregar."""
        self.ensure_one()
        orden = self.sudo()
        if not orden.website_id._impulso_on('envio_carrito') or not orden._has_deliverable_products():
            return None
        metodo = orden.carrier_id
        if orden._cierre_sin_entrega():
            return {'nombre': self.env._('Entrega'), 'monto': 0.0, 'texto': self.env._('No llegamos a esa dirección'),
                    'sin_entrega': True}
        if not metodo:
            return {'nombre': self.env._('Entrega'), 'monto': 0.0, 'texto': self.env._('Lo ves al poner tu dirección')}
        texto = ''
        if metodo._dcasa_sale_por_cotizar(orden):
            texto = self.env._('Por cotizar')
        elif orden.currency_id.is_zero(orden.amount_delivery):
            texto = self.env._('Gratis')
        return {'nombre': metodo._dcasa_nombre_en_la_tienda(orden), 'monto': orden.amount_delivery, 'texto': texto}

    def _cierre_opiniones(self):
        """Las últimas opiniones publicadas (las buenas y las malas) de lo que lleva en el carrito."""
        self.ensure_one()
        orden = self.sudo()
        if not orden.website_id._impulso_on('opiniones_pago'):
            return []
        return self.env['dcasa.resena'].sudo().search([
            ('product_tmpl_id', 'in', orden.website_order_line.product_id.product_tmpl_id.ids),
            ('estado', '=', 'aprobada'), ('texto', '!=', False)], limit=OPINIONES_AL_PAGAR)

    def _check_cart_is_ready_to_be_paid(self):
        """En una sola página la forma de pago se ve antes de escribir la dirección: sin ella no se cobra, ni mandando
        la petición a mano."""
        if request and self.website_id and self.website_id._impulso_on('pago_una_pagina') \
                and getattr(request, 'website', None) and self._is_anonymous_cart():
            raise ValidationError(self.env._('Falta tu dirección. Escríbela y vuelve a tocar Pagar.'))
        return super()._check_cart_is_ready_to_be_paid()
