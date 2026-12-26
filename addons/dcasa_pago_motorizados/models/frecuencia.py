"""Cada cuánto se le paga a los motorizados. Lo escoge contabilidad o Gerencia (decisión del dueño, 2026-12-26).

El ajuste general vive en la ficha única de los ajustes de los choferes; cada motorizado puede tener el suyo.
Contabilidad no puede escribir esas fichas: por eso cambia la frecuencia con la ventana de aquí, que solo toca estos
campos. Cada cambio queda en el rastro de la ficha.
"""
from odoo import api, fields, models
from odoo.addons.dcasa_choferes_auto.models.ajustes import DIAS_DE_PAGO
from odoo.addons.dcasa_envios.models.por_pagar import puede_pagar
from odoo.exceptions import AccessError, UserError

from ..motor import cortes

ZONA = 'America/Panama'
FRECUENCIA = {'motorizado_pago_cada', 'motorizado_semana_cierra'}


def exigir_quien_paga(env):
    """Una persona de contabilidad o Gerencia. Un agente de IA, nunca."""
    if not puede_pagar(env.user) or env.user._brian_es_agente():
        raise AccessError(env._('El pago a los motorizados lo lleva una persona de contabilidad o de Gerencia.'))


class DcasaChoferAjustes(models.Model):
    _inherit = 'dcasa.chofer.ajustes'

    motorizado_pago_cada = fields.Selection(cortes.FRECUENCIAS, 'Cada cuánto se les paga', required=True,
                                            default=cortes.SEMANA, tracking=True)
    motorizado_semana_cierra = fields.Selection(DIAS_DE_PAGO, 'La semana cierra el', required=True,
                                                default=str(cortes.DOMINGO), tracking=True)

    def write(self, vals):
        if not self.env.su and FRECUENCIA.intersection(vals):
            exigir_quien_paga(self.env)
        return super().write(vals)


class DcasaChofer(models.Model):
    _inherit = 'dcasa.chofer'

    motorizado_pago_cada = fields.Selection(cortes.FRECUENCIAS, 'Cada cuánto se le paga', readonly=True, tracking=True,
                                            help='Vacío: como a todos.')

    def write(self, vals):
        if not self.env.su and FRECUENCIA.intersection(vals):
            exigir_quien_paga(self.env)
        return super().write(vals)

    def _motorizado_frecuencia(self):
        """``(cada, cierra)``: lo suyo o lo de todos."""
        self.ensure_one()
        ajustes = self.env['dcasa.chofer.ajustes'].sudo().search([], order='id', limit=1)
        return (self.sudo().motorizado_pago_cada or ajustes.motorizado_pago_cada or cortes.SEMANA,
                int(ajustes.motorizado_semana_cierra or cortes.DOMINGO))


class MotorizadoFrecuencia(models.TransientModel):
    _name = 'dcasa.motorizado.frecuencia'
    _description = 'Cambiar cada cuánto se le paga a los motorizados'

    chofer_id = fields.Many2one('dcasa.chofer', 'Motorizado', readonly=True, ondelete='cascade')
    como_a_todos = fields.Boolean('Como a todos')
    cada = fields.Selection(cortes.FRECUENCIAS, 'Se le paga', required=True)
    cierra = fields.Selection(DIAS_DE_PAGO, 'La semana cierra el', required=True)

    def _compute_display_name(self):
        for ventana in self:
            ventana.display_name = self.env._('Cada cuánto se les paga')

    @api.model
    def default_get(self, fields_list):
        valores = super().default_get(fields_list)
        exigir_quien_paga(self.env)
        ajustes = self.env['dcasa.chofer.ajustes'].sudo().search([], order='id', limit=1)
        chofer = self.env['dcasa.chofer'].sudo().browse(valores.get('chofer_id')).exists()
        valores.update({
            'cada': chofer.motorizado_pago_cada or ajustes.motorizado_pago_cada or cortes.SEMANA,
            'cierra': ajustes.motorizado_semana_cierra or str(cortes.DOMINGO),
            'como_a_todos': bool(chofer) and not chofer.motorizado_pago_cada})
        return {campo: valor for campo, valor in valores.items() if campo in fields_list}

    def action_guardar(self):
        self.ensure_one()
        exigir_quien_paga(self.env)
        if self.chofer_id:
            self.chofer_id.sudo().motorizado_pago_cada = False if self.como_a_todos else self.cada
        else:
            ajustes = self.env['dcasa.chofer.ajustes'].sudo().search([], order='id', limit=1)
            if not ajustes:
                raise UserError(self.env._('Falta la ficha de los ajustes de los choferes.'))
            ajustes.write({'motorizado_pago_cada': self.cada, 'motorizado_semana_cierra': self.cierra})
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}
