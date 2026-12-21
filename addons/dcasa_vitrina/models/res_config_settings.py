from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dcasa_vitrina_activa = fields.Boolean(related='website_id.dcasa_vitrina_activa', readonly=False)
