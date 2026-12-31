"""Sin «OdooBot» a la vista (pedido del dueño, 2026-12-31: «no quiero tener avisos de Odoo en ningún lado»).

Los mensajes automáticos (un pedido confirmado, una factura publicada) los firma el contacto del sistema, que de fábrica
se llama «OdooBot» y lleva su dibujo. Aquí pasa a llamarse «Sistema», sin dibujo (queda la inicial). Solo si sigue con
el nombre de fábrica: lo que una persona cambió a mano no se pisa.
"""
from odoo import api, models

NOMBRE_DE_FABRICA = 'OdooBot'


class ResPartner(models.Model):
    _inherit = 'res.partner'

    @api.model
    def _dcasa_sin_odoobot(self):
        sistema = self.env.ref('base.partner_root', raise_if_not_found=False)
        if sistema and sistema.sudo().with_context(active_test=False).name == NOMBRE_DE_FABRICA:
            sistema.sudo().write({'name': self.env._('Sistema'), 'image_1920': False})
        return True
