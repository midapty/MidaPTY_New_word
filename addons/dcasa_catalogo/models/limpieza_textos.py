"""Registro de los textos del proveedor que se quitaron de las descripciones (reversible).

Lo escribe ``depuracion.depurar_descripciones`` (como el sistema). Cada fila guarda el HTML de antes, el de después y lo
que se quitó. «Deshacer» devuelve la descripción de antes, pero solo si nadie la cambió después de la limpieza.
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError


class DcasaCatalogoLimpieza(models.Model):
    _name = 'dcasa.catalogo.limpieza'
    _description = 'Textos del proveedor quitados de una descripción'
    _order = 'id desc'
    _rec_name = 'plantilla_id'

    plantilla_id = fields.Many2one('product.template', 'Producto', required=True, ondelete='cascade', index=True,
                                   readonly=True)
    fecha = fields.Datetime('Cuándo', default=fields.Datetime.now, readonly=True)
    antes = fields.Text('Descripción de antes (HTML)', readonly=True)
    despues = fields.Text('Descripción de después (HTML)', readonly=True)
    quitado = fields.Text('Lo que se quitó', readonly=True)
    vacia = fields.Boolean('Quedó sin descripción', readonly=True)
    revertida = fields.Boolean('Deshecha', readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise AccessError(self.env._('Este registro lo escribe el sistema al limpiar el catálogo.'))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            raise AccessError(self.env._('Este registro no se edita.'))
        return super().write(vals)

    def action_deshacer(self):
        """Devuelve la descripción de antes (solo si no se cambió después de la limpieza)."""
        if not self.env.user.has_group('product.group_product_manager'):
            raise AccessError(self.env._('Solo Gerencia deshace la limpieza de textos.'))
        for registro in self:
            if registro.revertida:
                raise UserError(self.env._('Esta limpieza ya se deshizo.'))
            plantilla = registro.plantilla_id.sudo()
            actual = plantilla.description_ecommerce or ''
            if actual.strip() != (registro.despues or '').strip():
                raise UserError(self.env._(
                    '«%s» cambió después de la limpieza: no lo deshago para no perder lo que escribiste.',
                    plantilla.display_name))
            plantilla.write({'description_ecommerce': registro.antes or False,
                             'dcasa_descripcion_pendiente': False})
            registro.sudo().write({'revertida': True})
            plantilla.message_post(body=self.env._('Se devolvió la descripción de antes de la limpieza.'),
                                   message_type='notification')
        return True
