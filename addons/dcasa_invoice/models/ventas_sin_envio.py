"""«Ventas» no incluyen el envío (la dueña, 2026-12-10 y 2026-12-12): lo que se cobra por llevar el pedido se le debe a
quien lo lleva, no es venta de la tienda.

Aquí vive la única respuesta a «¿cuánto de esta factura (o pedido) es envío?». Todo lo que cuente ventas (el Inicio, el
Análisis, Brian, Camila, las comisiones, los puntos de Socios, las metas, la Zona de ataque) resta ese monto con
``_dcasa_neto_sin_envio_signed`` en vez de leer ``amount_untaxed_signed`` a pelo. La factura NO cambia: sigue llevando
productos y envío, y el cliente paga todo. Qué línea es envío: la del método de entrega de la venta (``is_delivery``,
la promoción del envío y el lugar de ``dcasa_envios``) o la de un producto de flete (``DCASA-FLETE`` /
``DCASA-ENTREGA``, la categoría «Flete y envío» o el producto de un transportista).

El interruptor ``dcasa_ventas_sin_envio`` (Facturación › Ajustes) vale para toda la empresa y viene ENCENDIDO. Apagarlo
devuelve todas las cifras a como eran (el envío cuenta como venta). Hacia atrás no se recalcula nada ya acreditado:
cada módulo lee el monto al momento de acreditar.
"""
from odoo import api, fields, models

from . import lineas


def es_linea_de_envio(linea, fletes=None):
    """¿Esta línea de factura de cliente es el cobro de un envío? (``linea``: un ``account.move.line`` de producto).

    ``fletes``: los productos de flete ya buscados de una vez (``lineas.productos_de_flete(líneas.product_id)``). Quien
    revisa muchas líneas lo pasa: sin él, cada línea hace dos consultas más (el Inicio crecía con cada factura)."""
    if linea.display_type != 'product':
        return False
    for venta in linea.sale_line_ids:
        if 'is_delivery' in venta._fields and venta.is_delivery:
            return True
        if 'dcasa_promocion_envio_id' in venta._fields and venta.dcasa_promocion_envio_id:
            return True
        if 'dcasa_envio_lugar_id' in venta._fields and venta.dcasa_envio_lugar_id:
            return True
    if fletes is not None:
        return bool(linea.product_id) and linea.product_id in fletes
    return bool(linea.product_id and lineas.productos_de_flete(linea.product_id))


class ResCompany(models.Model):
    _inherit = 'res.company'

    dcasa_ventas_sin_envio = fields.Boolean(
        'Las ventas no cuentan el envío', default=True,
        help='Encendido: el envío que se le cobra al cliente NO es venta. No suma en el Inicio, el Análisis, Brian, '
             'Camila, las comisiones, los puntos de Socios ni las metas. La factura sigue llevando productos y envío. '
             'Apagado, todo cuenta como antes (el envío es venta).')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dcasa_ventas_sin_envio = fields.Boolean(related='company_id.dcasa_ventas_sin_envio', readonly=False)


class AccountMove(models.Model):
    _inherit = 'account.move'

    dcasa_envio_signed = fields.Monetary(
        'Envío en la factura (sin ITBMS)', compute='_compute_dcasa_envio_signed', store=True, readonly=True,
        currency_field='company_currency_id', copy=False,
        help='Lo que la factura cobra por el envío, sin ITBMS y en la moneda de la empresa, con el signo de «Total sin '
             'impuestos»: en una nota de crédito, negativo.')

    @api.depends('line_ids.balance', 'line_ids.display_type', 'line_ids.product_id', 'line_ids.sale_line_ids',
                 'line_ids.sale_line_ids.is_delivery', 'move_type')
    def _compute_dcasa_envio_signed(self):
        for move in self:
            if not move.is_sale_document(include_receipts=True):
                move.dcasa_envio_signed = 0.0
                continue
            fletes = lineas.productos_de_flete(move.line_ids.product_id)
            move.dcasa_envio_signed = -sum(
                linea.balance for linea in move.line_ids if es_linea_de_envio(linea, fletes))

    def _dcasa_neto_sin_envio_signed(self):
        """``{id: monto}``: «Total sin impuestos» de cada documento (``amount_untaxed_signed``) sin lo que cobró por el
        envío, si la empresa lo tiene encendido (``dcasa_ventas_sin_envio``); si no, igual que
        ``amount_untaxed_signed``."""
        resultado = {}
        for move in self:
            envio = move.dcasa_envio_signed if move.company_id.dcasa_ventas_sin_envio else 0.0
            resultado[move.id] = move.company_currency_id.round(move.amount_untaxed_signed - envio)
        return resultado

    def _dcasa_total_sin_envio_signed(self):
        """``{id: monto}``: «Total» de cada documento (con ITBMS, ``amount_total_signed``) sin lo cobrado por el envío
        (que hoy no lleva ITBMS: si la contadora se lo pone, el ITBMS del envío queda dentro de este total)."""
        resultado = {}
        for move in self:
            envio = move.dcasa_envio_signed if move.company_id.dcasa_ventas_sin_envio else 0.0
            resultado[move.id] = move.company_currency_id.round(move.amount_total_signed - envio)
        return resultado

    def _dcasa_neto_sin_envio(self):
        """Lo mismo para UN documento, como un monto."""
        self.ensure_one()
        return self._dcasa_neto_sin_envio_signed()[self.id]


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _dcasa_envio_sin_itbms(self):
        """``{id: monto}``: lo que el pedido cobra por el envío, sin ITBMS (las líneas de entrega y de flete)."""
        resultado = {}
        # Los productos de flete de TODOS los pedidos juntos: dos consultas en total, no dos por pedido.
        fletes = lineas.productos_de_flete(self.order_line.product_id)
        for orden in self:
            suma = 0.0
            for linea in orden.order_line.filtered(lambda ln: not ln.display_type):
                es_envio = ('is_delivery' in linea._fields and linea.is_delivery) \
                    or ('dcasa_promocion_envio_id' in linea._fields and linea.dcasa_promocion_envio_id) \
                    or linea.product_id in fletes
                if es_envio:
                    suma += linea.price_subtotal
            resultado[orden.id] = suma
        return resultado

    def _dcasa_neto_sin_envio_pedido(self):
        """``{id: monto}``: «Subtotal» del pedido sin el envío (si la empresa lo tiene encendido)."""
        envios = self._dcasa_envio_sin_itbms()
        return {orden.id: orden.currency_id.round(
            orden.amount_untaxed - (envios[orden.id] if orden.company_id.dcasa_ventas_sin_envio else 0.0))
            for orden in self}
