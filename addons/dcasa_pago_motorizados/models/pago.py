"""El comprobante de un pago a un motorizado: a quién, cuánto, hasta qué corte, qué paquetes cubre, quién y cuándo.

Lo escribe el sistema al marcar pagado; no se edita ni se borra. No mueve dinero ni hace asientos.
"""
from odoo import api, fields, models
from odoo.exceptions import UserError

PERMISO = 'dcasa_pago_motorizados_comprobante'
ESCRIBIR = object()     # por RPC el contexto es JSON: este objeto nunca llega


class MotorizadoPago(models.Model):
    _name = 'dcasa.motorizado.pago'
    _description = 'Pago hecho a un motorizado'
    _order = 'pagado_el desc, id desc'

    chofer_id = fields.Many2one('dcasa.chofer', 'Motorizado', required=True, readonly=True, ondelete='restrict',
                                index=True)
    chofer_nombre = fields.Char(related='chofer_id.name', string='Nombre del motorizado')
    company_id = fields.Many2one('res.company', 'Empresa', required=True, readonly=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    corte = fields.Date('Hasta el corte del', readonly=True, help='Vacío: se le pagó sin esperar el corte.')
    monto = fields.Monetary('Monto', required=True, readonly=True)
    entregados = fields.Integer('Entregados', readonly=True)
    intentos = fields.Integer('No pudo entregar', readonly=True)
    pagado_el = fields.Datetime('Pagado el', required=True, readonly=True)
    pagado_por = fields.Many2one('res.users', 'Lo marcó pagado', required=True, readonly=True)
    nota = fields.Char('Nota', readonly=True)
    libro_ids = fields.One2many('dcasa.envio.motorizado', 'pago_id', 'Paquetes', readonly=True)

    @api.depends('chofer_id', 'pagado_el')
    def _compute_display_name(self):
        for pago in self:
            dia = fields.Datetime.context_timestamp(pago, pago.pagado_el).strftime('%d/%m/%Y') if pago.pagado_el else ''
            pago.display_name = f'{pago.sudo().chofer_id.name}: {dia}'

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get(PERMISO) is not ESCRIBIR:
            raise UserError(self.env._('El comprobante lo escribe el sistema al marcar pagado.'))
        return super().create(vals_list)

    def write(self, vals):
        if self.env.context.get(PERMISO) is not ESCRIBIR:
            raise UserError(self.env._('El comprobante de un pago no se edita.'))
        return super().write(vals)

    def unlink(self):
        raise UserError(self.env._('El comprobante de un pago no se borra.'))
