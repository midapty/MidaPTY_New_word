"""El producto extra de la pantalla de pago: uno solo, que se suma y se quita con un toque."""
from odoo import fields, models


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    dcasa_extra_pago = fields.Boolean(
        'Sumado al pagar', readonly=True, copy=False, help='El cliente lo sumó con el botón de la pantalla de pago.')


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _cierre_extra_lineas(self):
        return self.sudo().order_line.filtered('dcasa_extra_pago')

    def _cierre_extra_ofrecido(self):
        """La tarjeta (``website._impulso_items``) del producto que se ofrece al pagar, o ``None``. Nunca uno que ya va
        en el carrito, que está agotado o que obliga a escoger talla o color."""
        self.ensure_one()
        sitio = self.website_id
        if not sitio or not sitio._impulso_on('extra_pago') or self._cierre_extra_lineas():
            return None
        Plantilla = self.env['product.template']
        en_carrito = self.website_order_line.product_id.product_tmpl_id
        lista = sitio._impulso().extra_pago_producto_ids
        # ``_impulso_publicados`` no conserva el orden de la lista.
        candidatos = Plantilla._impulso_publicados(sitio, lista - en_carrito, None).sorted(
            lambda p: lista.ids.index(p.id)) if lista else self._impulso_complementos_carrito(sitio)[0]
        for item in sitio._impulso_items(candidatos):
            variante = item['variante']
            if item['directo'] and item['precio'] and variante._is_add_to_cart_allowed() \
                    and not variante._is_sold_out():
                return item
        return None
