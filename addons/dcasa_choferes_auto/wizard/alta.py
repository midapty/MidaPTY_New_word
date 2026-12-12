"""El alta simple: se escriben cinco datos y sale la tarjeta del chofer lista (enlace, QR, PIN y contacto para
pagarle)."""

from odoo import fields, models
from odoo.addons.dcasa_choferes.models.chofer import exigir_gerencia
from odoo.exceptions import UserError

from ..models.chofer import FORMAS_DE_PAGO


class DcasaChoferAlta(models.TransientModel):
    _name = 'dcasa.chofer.alta'
    _description = 'Dar de alta a un chofer (pantalla simple)'

    def _compute_display_name(self):
        for registro in self:
            registro.display_name = self.env._('Chofer nuevo')

    paso = fields.Selection([('datos', 'Sus datos'), ('listo', 'Listo')], default='datos', required=True, readonly=True)
    name = fields.Char('Nombre')
    celular = fields.Char('Celular', help='Ocho dígitos de Panamá, por ejemplo 6123-4567.')
    zonas = fields.Char('Zonas que cubre', help='Opcional. Separadas por coma: La Chorrera, Arraiján.')
    currency_id = fields.Many2one('res.currency', default=lambda s: s.env.company.currency_id, readonly=True)
    tarifa_entrega = fields.Monetary(
        'Tarifa por entrega',
        currency_field='currency_id',
        help='Opcional. Lo que se acordó pagarle por entrega: es solo una referencia.',
    )
    forma_pago = fields.Selection(FORMAS_DE_PAGO, 'Cómo se le paga', default='efectivo', required=True)
    pago_dato = fields.Char('Su Yappy o su cuenta')
    chofer_id = fields.Many2one('dcasa.chofer', 'Chofer', readonly=True)
    pin = fields.Char('PIN temporal', readonly=True, groups='dcasa_base.group_gerencia,base.group_system')
    tarjeta = fields.Html('Su tarjeta', related='chofer_id.tarjeta', sanitize=False, readonly=True)

    def action_crear(self):
        exigir_gerencia(self.env)
        self.ensure_one()
        if not (self.name or '').strip():
            raise UserError(self.env._('Escribe el nombre del chofer.'))
        if not (self.celular or '').strip():
            raise UserError(self.env._('Escribe el celular del chofer.'))
        previo = self.env['dcasa.chofer']._por_celular(self.celular)
        if previo:
            raise UserError(self.env._('Ese celular ya es de %s. Usa su ficha en vez de crear otra.', previo.name))
        chofer = self.env['dcasa.chofer'].create(
            {
                'name': self.name,
                'celular': self.celular,
                'zonas': self.zonas or False,
                'tarifa_entrega': self.tarifa_entrega,
                'forma_pago': self.forma_pago,
                'pago_dato': self.pago_dato or False,
            }
        )
        pin = chofer._pin_temporal_nuevo()
        self.write({'paso': 'listo', 'chofer_id': chofer.id, 'pin': pin})
        return self._abrir()

    def _abrir(self):
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Chofer nuevo'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_ver_ficha(self):
        exigir_gerencia(self.env)
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.chofer_id.name,
            'res_model': 'dcasa.chofer',
            'res_id': self.chofer_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_mandar_enlace(self):
        exigir_gerencia(self.env)
        self.ensure_one()
        return self.chofer_id.action_mandar_enlace()

    def action_otro(self):
        exigir_gerencia(self.env)
        nuevo = self.create({})
        return nuevo._abrir()
