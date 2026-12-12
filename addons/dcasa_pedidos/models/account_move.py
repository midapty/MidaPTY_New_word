"""Un documento electrónico vivo ante la DGI no vuelve a borrador ni se cancela por NINGÚN camino.

Los botones de la factura ya lo niegan (``dcasa_fe_pa``: ``button_draft`` y ``button_cancel``). Quedaba la puerta de
atrás: escribir el estado a mano (``write({'state': 'draft'})``, que por RPC puede mandar cualquiera con permiso de
Gerencia o administrador y que ninguno de esos botones mira). Aquí se cierra: con documento vivo, el estado de la
factura
no se escribe a «borrador» ni a «cancelado». El camino correcto es la nota de crédito («Reembolsar»).
"""
from odoo import models
from odoo.addons.dcasa_fe_pa.models.account_move import VIVOS
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = 'account.move'

    def write(self, vals):
        if vals.get('state') in ('draft', 'cancel'):
            vivas = self.sudo().filtered(
                lambda m: m.state == 'posted' and m.l10n_pa_fe_documento_ids.filtered(lambda d: d.estado in VIVOS))
            if vivas:
                raise UserError(self.env._(
                    '%s ya tiene documento electrónico ante la DGI: no vuelve a borrador ni se cancela. Corrígela con '
                    'una nota de crédito (botón «Reembolsar» del pedido).', ', '.join(vivas.mapped('name'))))
        return super().write(vals)
