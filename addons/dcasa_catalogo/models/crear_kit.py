"""«Crear kit»: un kit/combo de Mida es un producto que junta varias piezas del catálogo y se vende a SU precio.

Usa el combo de Odoo (``product.template.type = 'combo'``): cada pieza es una «opción de combo» con un solo producto,
así el vendedor y la tienda no tienen que escoger nada y, al confirmar la venta, cada pieza sale de la bodega con su
propia línea (el stock baja pieza por pieza). El precio lo escribe Gerencia: el sistema nunca lo calcula ni lo inventa.
El kit nace SIN publicar; se publica cuando Gerencia lo revisa.
"""
from odoo import api, fields, models
from odoo.addons.dcasa_base.models.cobros import exigir_gerencia
from odoo.exceptions import UserError


class CrearKit(models.TransientModel):
    _name = 'dcasa.crear.kit'
    _description = 'Crear un kit/combo'
    _rec_name = 'nombre'

    nombre = fields.Char('Nombre del kit', required=True)
    precio = fields.Float('Precio del kit', digits='Product Price',
                          help='Lo que paga el cliente por el kit completo. Lo decide Gerencia.')
    linea_ids = fields.One2many('dcasa.crear.kit.linea', 'asistente_id', 'Piezas')
    suma_normal = fields.Float('Las piezas por separado', compute='_compute_suma_normal', digits='Product Price')

    @api.depends('linea_ids.product_id', 'linea_ids.cantidad')
    def _compute_suma_normal(self):
        for asistente in self:
            asistente.suma_normal = sum(fila.product_id.lst_price * fila.cantidad for fila in asistente.linea_ids)

    def action_crear(self):
        self.ensure_one()
        _ = self.env._
        exigir_gerencia(self.env, _('Solo Gerencia o un administrador crea kits.'))
        nombre = (self.nombre or '').strip()
        if not nombre:
            raise UserError(_('Escribe el nombre del kit.'))
        if self.precio <= 0:
            raise UserError(_('Escribe el precio del kit.'))
        lineas = self.linea_ids.filtered('product_id')
        if not lineas or sum(lineas.mapped('cantidad')) < 2:
            raise UserError(_('Un kit lleva al menos dos piezas.'))
        if any(fila.cantidad < 1 for fila in lineas):
            raise UserError(_('Cada pieza va al menos una vez.'))
        Combo = self.env['product.combo'].sudo()
        combos = Combo
        for linea in lineas:
            for vez in range(int(linea.cantidad)):
                etiqueta = linea.product_id.display_name if linea.cantidad == 1 else \
                    f'{linea.product_id.display_name} ({vez + 1})'
                combos |= Combo.create({
                    'name': f'{nombre} · {etiqueta}',
                    'combo_item_ids': [fields.Command.create({'product_id': linea.product_id.id})],
                })
        kit = self.env['product.template'].sudo().create({
            'name': nombre,
            'type': 'combo',
            'sale_ok': True,
            'list_price': self.precio,
            'combo_ids': [fields.Command.set(combos.ids)],
            'taxes_id': [fields.Command.set(lineas[0].product_id.taxes_id.ids)],
            'is_published': False,
        })
        kit.message_post(body=_('Kit creado por %(quien)s con %(piezas)s piezas, precio %(precio).2f.',
                                quien=self.env.user.name, piezas=len(combos), precio=self.precio))
        return {'type': 'ir.actions.act_window', 'res_model': 'product.template', 'res_id': kit.id,
                'view_mode': 'form', 'target': 'current'}


class CrearKitLinea(models.TransientModel):
    _name = 'dcasa.crear.kit.linea'
    _description = 'Pieza de un kit nuevo'

    asistente_id = fields.Many2one('dcasa.crear.kit', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', 'Producto', required=True,
                                 domain="[('sale_ok', '=', True), ('type', '!=', 'combo')]")
    cantidad = fields.Integer('Cantidad', default=1)
    precio_normal = fields.Float(related='product_id.lst_price', string='Precio normal')
