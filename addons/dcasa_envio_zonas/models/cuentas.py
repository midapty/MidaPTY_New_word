"""Las ventas y los envíos por separado, por pedido (pedido del dueño, 2026-12-23). Son números INTERNOS: no cambian el
precio, la factura ni la contabilidad. A dónde va cada parte en los libros y su ITBMS lo define la contadora
(``dcasa_envios``: la cuenta de los envíos por pagar).

* **Envío incluido**: la parte del precio de los productos que es envío, según el ajuste del sitio. Se guarda al
  confirmar: cambiar el ajuste no cambia lo ya vendido.
* **Envío cobrado aparte**: las líneas de envío del pedido.
* **Producto**: lo demás. Todo sin ITBMS.
* **Costo real**: lo que cobró el chofer o la mensajería. Lo escribe contabilidad; mientras no lo escriba, no hay
  resultado del envío.
"""
from odoo import api, fields, models
from odoo.exceptions import ValidationError

GRUPOS = 'account.group_account_user,base.group_system'      # Gerencia trae contabilidad


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_envio_incluido = fields.Monetary('Envío incluido en el precio', readonly=True, copy=False, groups=GRUPOS)
    dcasa_envio_cobrado = fields.Monetary('Envío cobrado aparte', compute='_compute_dcasa_partes', store=True,
                                          compute_sudo=True, groups=GRUPOS)
    dcasa_venta_producto = fields.Monetary('Venta de producto', compute='_compute_dcasa_partes', store=True,
                                           compute_sudo=True, groups=GRUPOS)
    dcasa_envio_costo_anotado = fields.Boolean('Costo del envío anotado', copy=False, groups=GRUPOS)
    dcasa_envio_costo = fields.Monetary('Costo real del envío', copy=False, groups=GRUPOS,
                                        help='Lo que cobró el chofer o la empresa de mensajería por este pedido.')
    dcasa_envio_resultado = fields.Monetary(
        'Queda del envío', compute='_compute_dcasa_partes', store=True, compute_sudo=True, groups=GRUPOS,
        help='Envío incluido más envío cobrado, menos el costo real. En blanco mientras no se anote el costo.')

    @api.depends('order_line.price_subtotal', 'order_line.is_delivery', 'dcasa_envio_incluido', 'dcasa_envio_costo',
                 'dcasa_envio_costo_anotado')
    def _compute_dcasa_partes(self):
        for orden in self:
            envio = orden.order_line.filtered(lambda ln: ln._dcasa_es_envio())
            cobrado = sum(envio.mapped('price_subtotal'))
            incluido = orden.dcasa_envio_incluido
            orden.dcasa_envio_cobrado = cobrado
            orden.dcasa_venta_producto = sum((orden.order_line - envio).mapped('price_subtotal')) - incluido
            orden.dcasa_envio_resultado = incluido + cobrado - orden.dcasa_envio_costo \
                if orden.dcasa_envio_costo_anotado else 0.0

    @api.constrains('dcasa_envio_costo')
    def _check_dcasa_envio_costo(self):
        if any(orden.dcasa_envio_costo < 0 for orden in self.sudo()):
            raise ValidationError(self.env._('El costo del envío no puede ser negativo.'))

    def write(self, vals):
        if 'dcasa_envio_costo' in vals and 'dcasa_envio_costo_anotado' not in vals:
            vals = dict(vals, dcasa_envio_costo_anotado=True)
        return super().write(vals)

    def _action_confirm(self):
        resultado = super()._action_confirm()
        for orden in self.sudo().filtered(lambda o: o._dcasa_zona_sitio()):
            orden.dcasa_envio_incluido = orden._dcasa_zona_incluido() if orden._dcasa_quien_lo_lleva() else 0.0
        return resultado
