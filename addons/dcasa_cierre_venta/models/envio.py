"""El envío gratis al pasar el monto de la tienda de impulso, aplicado al pedido.

Todo cuelga de ``sale.order._dcasa_envio_gratis_activo`` («¿a esta compra le toca el envío gratis?»), la misma pregunta
del envío gratis de todo el sitio: el precio en $0, el texto «Gratis» y el nombre de la línea salen de ahí.
"""
from odoo import fields, models
from odoo.addons.dcasa_impulso.models.promo import con_permiso


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    dcasa_gratis_por_monto = fields.Boolean(
        'Entrega gratis por el monto', readonly=True, copy=False,
        help='La compra pasó el monto de «Envío gratis desde».')


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _dcasa_envio_gratis_activo(self):
        return super()._dcasa_envio_gratis_activo() or self._cierre_envio_logrado()

    def _cierre_envio_logrado(self):
        """¿La compra pasa del monto? La misma cuenta de la barra del carrito; el premio por pagar por adelantado no la
        baja (su línea no es de las que se ven en el carrito)."""
        self.ensure_one()
        orden = self.sudo()
        monto = orden.website_id._cierre_umbral_envio()
        avance = orden._impulso_envio_gratis({'monto': monto, 'mide': 'sin_itbms'}) if monto else None
        return bool(avance and avance['logrado'])

    def _prepare_delivery_line_vals(self, carrier, price_unit):
        valores = super()._prepare_delivery_line_vals(carrier, price_unit)
        if self._cierre_envio_logrado():
            valores['dcasa_gratis_por_monto'] = True
        return valores

    def _cierre_envio_al_dia(self):
        """Al cruzar el monto (para arriba o para abajo) la línea de la entrega se vuelve a armar: precio, nombre y
        marca de «gratis». Con un pago en curso no se toca nada, y un envío gratis por otra razón tampoco."""
        for orden in self.sudo():
            linea = orden.order_line.filtered('is_delivery')
            if orden.state not in ('draft', 'sent') or orden.locked or not linea or not orden.website_id:
                continue
            if any(linea.mapped('dcasa_gratis_por_monto')) != orden._cierre_envio_logrado() \
                    and not orden._cierre_pago_hecho():
                orden.with_context(keep_pickup_location=True)._set_delivery_method(orden.carrier_id)

    def _verify_cart_after_update(self):
        resultado = super()._verify_cart_after_update()
        self._cierre_envio_al_dia()
        return resultado

    # Odoo vuelve a poner impuestos y precios de lista línea por línea, también en las de promoción y de premio. Se
    # espera a que termine para dejarlas como tocan: a mitad del recorrido se borraría una línea que Odoo todavía va a
    # escribir.
    def _recompute_taxes(self):
        resultado = super(SaleOrder, con_permiso(self))._recompute_taxes()
        self._impulso_promos_al_dia()
        return resultado

    def _recompute_prices(self):
        resultado = super(SaleOrder, con_permiso(self))._recompute_prices()
        self._impulso_promos_al_dia()
        return resultado

    def _recompute_cart(self):
        resultado = super(SaleOrder, con_permiso(self))._recompute_cart()
        self._impulso_promos_al_dia()
        self._cierre_envio_al_dia()
        return resultado

    def _check_cart_is_ready_to_be_paid(self):
        self._cierre_envio_al_dia()
        return super()._check_cart_is_ready_to_be_paid()
