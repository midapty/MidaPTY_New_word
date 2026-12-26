"""Ajustes › «Píxel de TikTok» (solo administradores). Se escribe con sudo por lo mismo que Google Analytics: guardar en
el sitio pide el grupo «Editor y diseñador», que nadie tiene."""
from odoo import api, fields, models
from odoo.addons.website_dcasa.models.analitica import es_produccion

from .venta import clave


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    tiktok_pixel_id = fields.Char(
        'ID del píxel de TikTok', compute='_compute_tiktok', inverse='_inverse_tiktok', readonly=False,
        help='Lo ves en TikTok Ads Manager › Eventos. No es secreto.')
    tiktok_pixel_activo = fields.Boolean('Píxel de TikTok encendido', compute='_compute_tiktok',
                                         inverse='_inverse_tiktok', readonly=False)
    tiktok_ventas = fields.Boolean('Avisar a TikTok las ventas pagadas', compute='_compute_tiktok',
                                   inverse='_inverse_tiktok', readonly=False)
    tiktok_estado = fields.Char('Estado de TikTok', compute='_compute_tiktok_estado')

    @api.depends('website_id')
    def _compute_tiktok(self):
        for ajustes in self:
            ajustes.tiktok_pixel_id = ajustes.website_id.tiktok_pixel_id
            ajustes.tiktok_pixel_activo = ajustes.website_id.tiktok_pixel_activo
            ajustes.tiktok_ventas = ajustes.website_id.tiktok_ventas

    def _inverse_tiktok(self):
        for ajustes in self.filtered('website_id'):
            ajustes.website_id.sudo()._tiktok_guardar(
                ajustes.tiktok_pixel_id, ajustes.tiktok_pixel_activo, ajustes.tiktok_ventas)

    @api.depends('tiktok_pixel_id', 'tiktok_pixel_activo', 'tiktok_ventas')
    def _compute_tiktok_estado(self):
        for ajustes in self:
            if ajustes.tiktok_pixel_activo:
                texto = self.env._('Encendido: carga solo después de que cada visitante acepta las cookies.')
            else:
                texto = self.env._('Apagado: no se manda nada a TikTok.')
            if ajustes.tiktok_pixel_activo and ajustes.tiktok_ventas and not clave():
                texto += ' ' + self.env._('Las ventas esperan la clave TIKTOK_EVENTS_TOKEN (docs/TIKTOK.md).')
            if not es_produccion():
                texto += ' ' + self.env._('Este servidor no es el de producción: aquí no se carga nada.')
            ajustes.tiktok_estado = texto
