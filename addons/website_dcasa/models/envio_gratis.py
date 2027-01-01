"""«Envío gratis en todo Panamá» (decisión del dueño, 2026-12-22: el precio del producto ya incluye el envío).

Un solo interruptor del sitio (Ajustes › Tienda en línea), apagado de fábrica, para que el anuncio y el carrito nunca se
contradigan. Encendido:

* la entrega a domicilio cuesta $0 y dice «Gratis» (no «Por cotizar») en el paso de entrega, el resumen y Mi cuenta;
* la línea del pedido se llama «Entrega a domicilio: envío gratis»;
* la tienda lo anuncia (la barra de arriba, en ``dcasa_impulso``; la ficha, la portada y los beneficios).

La línea guarda que fue gratis (``dcasa_envio_gratis``): si después se apaga, los pedidos de antes siguen diciendo la
verdad. Los pedidos hechos a mano, sin sitio web, no cambian.
"""
from odoo import fields, models

NOMBRE_DEL_ENVIO_GRATIS = 'Entrega a domicilio: envío gratis'


class Website(models.Model):
    _inherit = 'website'

    dcasa_envio_gratis = fields.Boolean(
        string='Envío gratis en todo Panamá',
        help='Enciéndelo solo si el precio de tus productos ya incluye el envío. La tienda lo anuncia y la entrega a '
             'domicilio de las compras web sale «Gratis», a cualquier parte del país. Apagado, el envío sale «Por '
             'cotizar», como siempre.')

    def _dcasa_envio_gratis_activo(self):
        """¿Rige «Envío gratis en todo Panamá» en este sitio? La única pregunta que hacen las pantallas y el pedido."""
        return bool(self) and bool(self.sudo().dcasa_envio_gratis)

    def _dcasa_costo_envio_texto(self, donde, producto=None):
        """Cómo se sabe el costo del envío, en la «portada», en la «ficha» de un ``producto`` (o «ficha_con_fecha», si
        ya dice la fecha) o en cómo «pedir»."""
        return {'portada': 'Se cotiza por WhatsApp', 'ficha': 'Costo y fecha por WhatsApp.',
                'ficha_con_fecha': 'Costo por WhatsApp.',
                'pedir': 'el pago y el costo de la entrega, que depende de tu zona'}[donde]


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _dcasa_envio_gratis_activo(self):
        """¿A esta compra web le toca el envío gratis si pide entrega a domicilio?"""
        self.ensure_one()
        return self.sudo().website_id._dcasa_envio_gratis_activo()

    def _prepare_delivery_line_vals(self, carrier, price_unit):
        valores = super()._prepare_delivery_line_vals(carrier, price_unit)
        if carrier.dcasa_por_cotizar and self.currency_id.is_zero(price_unit) and self._dcasa_envio_gratis_activo():
            valores.update(name=NOMBRE_DEL_ENVIO_GRATIS, dcasa_envio_gratis=True)
        return valores


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    dcasa_envio_gratis = fields.Boolean('Envío gratis', readonly=True, copy=False)


class DeliveryCarrier(models.Model):
    _inherit = 'delivery.carrier'

    def _dcasa_sale_por_cotizar(self, orden):
        """¿Esta entrega dice «Por cotizar» en la tienda? No, si rige el envío gratis del sitio."""
        self.ensure_one()
        # Con un pedido se pregunta por esa compra: puede tener el envío gratis por su monto (dcasa_cierre_venta).
        quien = orden or self.env['website'].get_current_website(fallback=False)
        return bool(self.dcasa_por_cotizar) and not quien._dcasa_envio_gratis_activo()

    def _dcasa_nombre_en_la_tienda(self, orden):
        """El nombre que lee el cliente: «… te cotizamos por WhatsApp» no es verdad con el envío gratis del sitio."""
        self.ensure_one()
        if self.dcasa_por_cotizar and not self._dcasa_sale_por_cotizar(orden):
            return self.env._('Entrega a domicilio en todo Panamá')
        return self.name
