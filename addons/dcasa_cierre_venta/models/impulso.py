"""Los ajustes de las cuatro piezas, en la misma pantalla de la tienda de impulso. Apagadas y sin cifras de fábrica."""
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class DcasaImpulso(models.Model):
    _inherit = 'dcasa.impulso'

    usar_carrito_lateral = fields.Boolean(
        'Carrito al lado', tracking=True,
        help='Al agregar un producto o tocar el carrito, se abre un panel al lado con lo que lleva y el botón «Ir a '
             'pagar», sin salir de la página.')
    usar_extra_pago = fields.Boolean(
        'Producto extra al pagar', tracking=True,
        help='En la pantalla de pago, un solo producto para sumarlo con un toque. Sale el primero de tu lista que se '
             'pueda comprar sin escoger talla ni color; sin lista, un accesorio de lo que lleva en el carrito.')
    extra_pago_producto_ids = fields.Many2many(
        'product.template', 'dcasa_impulso_extra_pago_rel', 'impulso_id', 'producto_id', string='Productos extra',
        help='Opcional. Mejor uno barato que combine con todo.')
    usar_pago_adelantado = fields.Boolean(
        'Premio por pagar por adelantado', tracking=True,
        help='Cuando el pedido se podría pagar contra entrega, quien paga antes recibe el descuento de abajo. Quien '
             'escoge pagar al recibir paga el precio completo.')
    pago_adelantado_pct = fields.Float(
        'Descuento por pagar por adelantado (%)', digits=(5, 1), tracking=True,
        help='Sobre los productos, sin contar el envío. En 0 no hay premio, aunque esté encendido.')

    usar_pago_una_pagina = fields.Boolean(
        'Pago en una sola página', tracking=True,
        help='Los datos, la entrega y el pago en la misma pantalla, con el total siempre a la vista. Apagado, el pago '
             'va por pasos: dirección, entrega y pago.')
    usar_envio_carrito = fields.Boolean(
        'Envío a la vista desde el carrito', tracking=True,
        help='El carrito ya dice la entrega y su precio. Si el precio depende de la dirección, dice que sale al '
             'escribirla: nunca un número inventado.')
    usar_opiniones_pago = fields.Boolean(
        'Opiniones al pagar', tracking=True,
        help='Junto al total, las dos opiniones publicadas más recientes de lo que lleva en el carrito. Sin opiniones '
             'publicadas no sale nada.')
    garantia_texto = fields.Char(
        'Tu garantía, en una frase', size=160, tracking=True,
        help='Sale junto al total al pagar. Vacía, no sale nada. Escribe solo lo que de verdad cumples.')

    def _avisar_borde(self):
        # Odoo guarda la portada hasta una hora: al encender o apagar algo se vuelve a armar enseguida.
        self.env.registry.clear_cache('templates')
        return super()._avisar_borde()

    @api.constrains('pago_adelantado_pct')
    def _check_pago_adelantado(self):
        if any(not 0 <= ajuste.pago_adelantado_pct <= 50 for ajuste in self):
            raise ValidationError(self.env._('El descuento por pagar por adelantado va de 0 a 50 %.'))
