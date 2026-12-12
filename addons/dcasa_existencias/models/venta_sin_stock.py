"""Vender sin existencias en el panel: aviso claro en texto («Pides 2 y solo hay 0») y, si la dueña lo decide, bloqueo.

La tienda en línea ya bloquea lo agotado. En el panel (cotización o pedido de venta) hoy se permite, pero solo quedaba
un ícono rojo. Ahora la cotización dice en palabras qué producto pide más de lo que hay. Qué pasa al confirmar lo decide
la dueña (Ajustes de bodega y mermas › «Vender en el panel sin existencias»): permitirlo y avisar (de fábrica) o no
permitirlo. Los pedidos de la tienda en línea no se bloquean aquí (ya pasaron por el carrito y a veces ya están pagados).
"""
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare


def _numero(valor):
    return f'{valor:g}'


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    dcasa_aviso_stock = fields.Char('Aviso de existencias', compute='_compute_dcasa_aviso_stock')

    @api.depends('product_id', 'product_uom_qty', 'product_uom_id', 'state', 'order_id.warehouse_id', 'display_type')
    def _compute_dcasa_aviso_stock(self):
        for linea in self:
            linea.dcasa_aviso_stock = linea._dcasa_texto_sin_stock()

    def _dcasa_texto_sin_stock(self):
        """«Pides 2 de «X» y solo hay 0», o ``False`` si alcanza (o no aplica)."""
        self.ensure_one()
        producto = self.product_id
        if self.display_type or not producto or not producto.is_storable or self.state not in ('draft', 'sent') \
                or getattr(self, 'combo_item_id', False) or not self.product_uom_id:
            return False
        almacen = self.order_id.warehouse_id
        contexto = {'warehouse_id': almacen.id} if almacen else {}
        libres = producto.with_context(**contexto).free_qty
        pide = self.product_uom_id._compute_quantity(self.product_uom_qty, producto.uom_id)
        if float_compare(pide, libres, precision_rounding=producto.uom_id.rounding) <= 0:
            return False
        return self.env._('Pides %(pide)s de «%(producto)s» y solo hay %(hay)s.', pide=_numero(self.product_uom_qty),
                          producto=producto.display_name, hay=_numero(max(libres, 0.0)))


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_aviso_stock = fields.Text('Aviso de existencias', compute='_compute_dcasa_aviso_stock')

    @api.depends('order_line.dcasa_aviso_stock', 'state')
    def _compute_dcasa_aviso_stock(self):
        for orden in self:
            avisos = [a for a in orden.order_line.mapped('dcasa_aviso_stock') if a]
            orden.dcasa_aviso_stock = '\n'.join(avisos) if avisos and orden.state in ('draft', 'sent') else False

    def action_confirm(self):
        for orden in self.filtered(lambda o: o.state in ('draft', 'sent')):
            avisos = [a for a in orden.order_line.mapped('dcasa_aviso_stock') if a]
            if not avisos:
                continue
            politica = self.env['dcasa.existencias.config']._de(orden.company_id).vender_sin_stock
            if politica == 'bloquear' and not orden.website_id:
                raise UserError(self.env._(
                    'No se puede confirmar: no hay existencias para todo lo que pides.\n%s\n'
                    'Baja la cantidad o recibe mercadería primero. (Gerencia puede permitir vender sin existencias '
                    'en Ajustes de bodega y mermas.)', '\n'.join(avisos)))
            orden.message_post(
                body=self.env._('Se confirmó pidiendo más de lo que hay en existencia: %s', '; '.join(avisos)),
                message_type='notification')
        return super().action_confirm()
