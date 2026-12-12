"""El transportista pone la cookie del repartidor al abrir su enlace (gancho de ``dcasa_ubicacion``)."""
from odoo import models

from . import ajustes, cookie


class Transportista(models.Model):
    _inherit = 'dcasa.transportista'

    def _cookie_para_cobrar(self):
        """``(nombre, valor, opciones)`` de la cookie firmada, o ``None`` si el cobro está apagado. ``Secure`` si el
        sitio es https; ``SameSite=Lax`` (un QR escaneado es una navegación desde otro sitio); solo ``/entrega/``."""
        self.ensure_one()
        if not ajustes.activo(self.env):
            return super()._cookie_para_cobrar()
        base = (self.env['ir.config_parameter'].sudo().get_param('web.base.url') or '').lower()
        opciones = {'max_age': int(cookie.VIGENCIA.total_seconds()), 'path': '/entrega/', 'httponly': True,
                    'secure': base.startswith('https://'), 'samesite': 'Lax'}
        return cookie.NOMBRE, cookie.valor_para(self), opciones
