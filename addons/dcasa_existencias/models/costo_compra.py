"""Al recibir mercadería con precio de compra, el costo del producto se llena (para que lo recibido no valga $0).

Antes: Odoo usa costo estándar y NO toma el precio de la compra. Recibías 10 unidades a $11 y el inventario valía $0
y la ganancia parecía el precio de venta completo (auditoría del 2026-12-12, hallazgo 3).

Ahora, al validar una recepción que viene de una orden de compra, según la política que elige la dueña en
Inventario › Configuración › Ajustes de bodega y mermas:

* **Costo estándar** (de fábrica, como ya trabaja Odoo): el costo lo escribe Gerencia. La compra recibida solo lo
  llena si el producto **no tenía costo** (0), con el precio de esa compra. Un costo que ya pusiste no se pisa nunca.
* **Costo promedio**: el costo pasa a ser el promedio entre lo que ya había (con su costo) y lo recibido (con su
  precio de compra). Si lo que había no tenía costo, vale el precio de la compra.

Si la categoría del producto ya usa promedio o FIFO de Odoo, Odoo lo calcula solo y aquí no se toca nada.
El precio es el de la línea de la orden de compra, sin ITBMS recuperable, en la moneda de la empresa y por unidad del
producto. Cada cambio queda anotado en el producto (qué compra, de cuánto a cuánto). El valor de lo ya existente se
corrige solo (Odoo revalúa al cambiar el costo).
"""
from odoo import models
from odoo.tools import float_compare, float_is_zero


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _dcasa_es_entrada_de_compra(self):
        self.ensure_one()
        return bool(self.purchase_line_id) and self.location_id.usage == 'supplier' \
            and self.location_dest_id.usage == 'internal'

    def _action_done(self, cancel_backorder=False):
        entradas = self.filtered(lambda m: m._dcasa_es_entrada_de_compra())
        antes = {}
        for producto in entradas.product_id:
            producto = producto.with_company(entradas[:1].company_id or self.env.company)
            antes[producto.id] = (producto.qty_available, producto.standard_price)
        moves = super()._action_done(cancel_backorder=cancel_backorder)
        if entradas:
            hechas = (moves & entradas).filtered(lambda m: m.state == 'done')
            try:
                with self.env.cr.savepoint():
                    hechas._dcasa_llenar_costo(antes)
            except Exception:  # noqa: BLE001 (una falla del costo nunca debe tumbar la recepción)
                import logging  # noqa: PLC0415
                logging.getLogger(__name__).exception('No se pudo llenar el costo desde la compra recibida')
        return moves

    def _dcasa_llenar_costo(self, antes):
        for producto in self.product_id:
            movs = self.filtered(lambda m, p=producto: m.product_id == p)
            empresa = movs[:1].company_id or self.env.company
            producto_e = producto.sudo().with_company(empresa)
            if producto_e.cost_method != 'standard':
                continue   # promedio o FIFO de Odoo: lo calcula Odoo solo
            politica = self.env['dcasa.existencias.config']._de(empresa).politica_costo
            cantidad = precio_total = 0.0
            for m in movs:
                en_unidad = m.product_uom._compute_quantity(m.quantity, producto.uom_id)
                precio = m.purchase_line_id._get_stock_move_price_unit()
                cantidad += en_unidad
                precio_total += en_unidad * precio
            if float_is_zero(cantidad, precision_digits=4) or precio_total <= 0:
                continue
            precio = precio_total / cantidad
            cantidad_antes, costo_antes = antes.get(producto.id, (0.0, producto_e.standard_price))
            if politica == 'estandar':
                if costo_antes > 0:
                    continue
                nuevo = precio
            else:
                if cantidad_antes > 0 and costo_antes > 0:
                    nuevo = (cantidad_antes * costo_antes + cantidad * precio) / (cantidad_antes + cantidad)
                else:
                    nuevo = precio
            precision = self.env['decimal.precision'].precision_get('Product Price')
            if float_compare(nuevo, producto_e.standard_price, precision_digits=precision) == 0:
                continue
            producto_e.write({'standard_price': nuevo})
            ordenes = ', '.join(sorted(set(movs.purchase_line_id.order_id.mapped('name'))))
            producto_e.product_tmpl_id.message_post(
                body=self.env._(
                    'Costo puesto desde la compra recibida (%(orden)s): de $%(antes).2f a $%(nuevo).2f '
                    '(política: %(politica)s).', orden=ordenes, antes=costo_antes, nuevo=nuevo,
                    politica=self.env._('costo promedio') if politica == 'promedio' else self.env._('costo estándar')),
                message_type='notification')
