"""El envío gratis al pasar el monto de la tienda de impulso, aplicado al pedido.

Todo cuelga de ``sale.order._dcasa_envio_gratis_activo`` («¿a esta compra le toca el envío gratis?»), la misma pregunta
del envío gratis de todo el sitio: el precio en $0, el texto «Gratis» y el nombre de la línea salen de ahí.
"""
from odoo import fields, models
from odoo.addons.dcasa_impulso.models.promo import con_permiso


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_envio_gratis_monto = fields.Monetary(
        'Envío gratis: el monto que pasó', readonly=True, copy=False,
        help='El monto que regía cuando la entrega salió gratis por pasar «Envío gratis desde $X». En 0, no fue eso.')

    def _dcasa_envio_gratis_activo(self):
        return super()._dcasa_envio_gratis_activo() or self._cierre_envio_logrado()

    def _cierre_envio_umbral(self):
        """El monto que se le pide a esta compra. Mientras paga, el que ya pasó: cambiarlo en los ajustes no le cobra
        el envío a mitad del pago."""
        self.ensure_one()
        if self.dcasa_envio_gratis_monto > 0 and self._dcasa_pago_en_curso():
            return self.dcasa_envio_gratis_monto
        return self.website_id._cierre_umbral_envio()

    def _cierre_envio_logrado(self):
        """¿La compra pasa del monto? La misma cuenta de la barra del carrito; el premio por pagar por adelantado no la
        baja (su línea no es de las que se ven en el carrito)."""
        self.ensure_one()
        orden = self.sudo()
        monto = orden._cierre_envio_umbral()
        avance = orden._impulso_envio_gratis({'monto': monto, 'mide': 'sin_itbms'}) if monto else None
        return bool(avance and avance['logrado'])

    def _create_delivery_line(self, carrier, price_unit):
        orden = self.sudo()
        monto = orden._cierre_envio_umbral() if orden._cierre_envio_logrado() else 0.0
        if orden.dcasa_envio_gratis_monto != monto:
            orden.dcasa_envio_gratis_monto = monto
        return super()._create_delivery_line(carrier, price_unit)

    def _cierre_envio_al_dia(self):
        """Al cruzar el monto (para arriba o para abajo) la línea de la entrega se vuelve a armar: precio, nombre y
        marca de «gratis». Un envío gratis por otra razón no se toca, y con un pago ya hecho no se regala uno nuevo."""
        for orden in self.sudo():
            if orden.state not in ('draft', 'sent') or orden.locked or not orden.website_id \
                    or not orden.order_line.filtered('is_delivery'):
                continue
            tenia, logrado = orden.dcasa_envio_gratis_monto > 0, orden._cierre_envio_logrado()
            if tenia != logrado and (tenia or not orden._cierre_pago_hecho()):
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
