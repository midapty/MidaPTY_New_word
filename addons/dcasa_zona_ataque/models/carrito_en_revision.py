"""El carrito web cuyo comprobante de pago está en Caja: el cliente ya pagó ese total y no puede cambiarlo.

Es lo mismo que hace Odoo con un pago en línea en camino (``_get_and_cache_current_cart`` suelta el carrito de la
sesión): esa compra queda quieta esperando a Caja y, si el cliente quiere algo más, va en un carrito nuevo. Como todas
las páginas de la tienda (cantidades, vaciar, entrega, dirección, cupones, forma de pago, puntos, el chat) toman el
carrito de ahí, ninguna puede cambiarlo. El carrito enseña un aviso, y si Caja rechaza el comprobante, vuelve solo."""
from odoo import models
from odoo.addons.website_sale.models.website import CART_SESSION_CACHE_KEY
from odoo.http import request

SESION_EN_REVISION = 'dcasa_compra_en_revision'


class Website(models.Model):
    _inherit = 'website'

    def _get_and_cache_current_cart(self):
        self._dcasa_soltar_carrito_en_revision()
        return super()._get_and_cache_current_cart()

    def _dcasa_compra_en_revision(self):
        """La compra de esta sesión que espera a Caja (para el aviso del carrito), o vacío."""
        orden = self.env['sale.order'].sudo().browse(request.session.get(SESION_EN_REVISION) or []).exists()
        return orden if orden.state == 'draft' and orden._dcasa_comprobante_en_revision() else orden.browse()

    def _dcasa_soltar_carrito_en_revision(self):
        """Antes que Odoo: él, al encontrar el carrito, le vuelve a calcular los precios y la entrega."""
        self.ensure_one()
        sesion, Orden = request.session, self.env['sale.order'].sudo()
        if sesion.get(SESION_EN_REVISION) and not self._dcasa_compra_en_revision():
            orden = Orden.browse(sesion.pop(SESION_EN_REVISION)).exists()
            # Caja lo rechazó: vuelve a ser su carrito, si no empezó otro.
            if orden.state == 'draft' and orden.website_id == self and not sesion.get(CART_SESSION_CACHE_KEY):
                sesion.pop('website_sale_cart_quantity', None)
                sesion[CART_SESSION_CACHE_KEY] = orden.id
        if CART_SESSION_CACHE_KEY in sesion:
            carrito = Orden.browse(sesion[CART_SESSION_CACHE_KEY] or []).exists()
        elif not self.env.user._is_public():
            # El que Odoo va a encontrar al entrar con su cuenta (la misma búsqueda).
            carrito = Orden.search([('partner_id', '=', self.env.user.partner_id.id), ('website_id', '=', self.id),
                                    ('state', '=', 'draft')], limit=1)
        else:
            return
        if carrito.state == 'draft' and carrito._dcasa_comprobante_en_revision():
            self.sale_reset()
            sesion[SESION_EN_REVISION] = carrito.id
            sesion[CART_SESSION_CACHE_KEY] = False      # así Odoo no lo vuelve a buscar


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _can_be_edited_on_portal(self):
        """Tampoco los productos opcionales de su cotización, desde «Mi cuenta» o el enlace."""
        return super()._can_be_edited_on_portal() and not self._dcasa_freno_a_mano()
