"""«Variante» visible: el color, la talla… de cada línea, en su propia columna (pedido y factura).

Solo lectura y sin guardar: sale de los valores de atributo de la variante (``product_id``). Los papeles impresos no
usan este campo (ni los cambia): solo las pantallas.
"""
from odoo import api, fields, models

SEPARADOR = ' · '


def precargar_variantes(productos):
    """Lee de una sola vez todo lo que ``valores_variante`` y ``texto_variante`` van a pedir de esos productos (sus
    valores de atributo, el orden de cada uno y el nombre de la plantilla). Sin esto, cada pedido de una lista leía lo
    suyo aparte: unas dos consultas por fila (150 por página de 80 pedidos); con esto, una cantidad fija."""
    if not productos:
        return productos
    productos.fetch(['product_tmpl_id', 'product_template_attribute_value_ids'])
    productos.product_tmpl_id.fetch(['name'])
    valores = productos.product_template_attribute_value_ids
    valores.fetch(['name', 'attribute_id', 'attribute_line_id', 'product_attribute_value_id'])
    valores.attribute_id.fetch(['name'])
    valores.attribute_line_id.fetch(['sequence'])
    valores.product_attribute_value_id.fetch(['sequence'])
    return productos


def valores_variante(producto):
    """«Rojo · M» de una variante (solo los valores: para la lista, donde el espacio es poco)."""
    valores = producto.product_template_attribute_value_ids
    return SEPARADOR.join(v.name for v in valores.sorted(
        lambda v: (v.attribute_line_id.sequence, v.attribute_line_id.id, v.product_attribute_value_id.sequence)))


def texto_variante(producto):
    """«Color: Rojo · Talla: M» de una variante (vacío si el producto no tiene variantes de verdad)."""
    valores = producto.product_template_attribute_value_ids
    return SEPARADOR.join(f"{v.attribute_id.name}: {v.name}" for v in valores.sorted(
        lambda v: (v.attribute_line_id.sequence, v.attribute_line_id.id, v.product_attribute_value_id.sequence)))


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    dcasa_variante = fields.Char('Variante', compute='_compute_dcasa_variante', readonly=True,
                                 help='El color, la talla… de este producto.')

    @api.depends('product_id.product_template_attribute_value_ids')
    def _compute_dcasa_variante(self):
        precargar_variantes(self.product_id)
        for linea in self:
            linea.dcasa_variante = texto_variante(linea.product_id) if linea.product_id else False


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    dcasa_variante = fields.Char('Variante', compute='_compute_dcasa_variante', readonly=True,
                                 help='El color, la talla… de este producto.')

    @api.depends('product_id.product_template_attribute_value_ids')
    def _compute_dcasa_variante(self):
        precargar_variantes(self.product_id)
        for linea in self:
            linea.dcasa_variante = (
                texto_variante(linea.product_id) if linea.product_id and linea.display_type == 'product' else False)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_variantes_txt = fields.Char(
        'Variantes', compute='_compute_dcasa_variantes_txt', readonly=True,
        help='Lo que lleva el pedido, con su color o talla (para la lista).')

    @api.depends('order_line.product_id', 'order_line.product_uom_qty')
    def _compute_dcasa_variantes_txt(self):
        # Todo lo que se va a leer, de una vez para todos los pedidos de la página (no pedido por pedido).
        lineas = self.order_line.filtered(lambda ln: not ln.display_type and ln.product_id)
        lineas.fetch(['product_id', 'product_uom_qty'])
        precargar_variantes(lineas.product_id)
        for orden in self:
            partes = []
            for linea in orden.order_line.filtered(lambda ln: not ln.display_type and ln.product_id):
                variante = valores_variante(linea.product_id)
                cantidad = linea.product_uom_qty
                cantidad = int(cantidad) if cantidad == int(cantidad) else cantidad
                nombre = linea.product_id.product_tmpl_id.name
                partes.append(f"{cantidad} × {nombre}" + (f" ({variante})" if variante else ''))
            texto = ', '.join(partes[:3])
            if len(partes) > 3:
                texto += f" y {len(partes) - 3} más"
            orden.dcasa_variantes_txt = texto
