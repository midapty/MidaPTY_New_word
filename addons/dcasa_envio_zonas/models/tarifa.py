"""Las tarifas del envío por provincia (y distrito) de cada servicio. Sin cifras de fábrica: las escribe Gerencia."""
import unicodedata

from odoo import api, fields, models
from odoo.exceptions import ValidationError

SERVICIOS = [('propio', 'Reparto propio'), ('mensajeria', 'Empresa de mensajería')]


def normal(texto):
    """``texto`` sin tildes, mayúsculas ni espacios de más: «Ngäbe-Buglé » → «ngabe bugle»."""
    plano = unicodedata.normalize('NFKD', texto or '').encode('ascii', 'ignore').decode().lower()
    return ' '.join(''.join(c if c.isalnum() else ' ' for c in plano).split())


class EnvioZonaTarifa(models.Model):
    _name = 'dcasa.envio.zona.tarifa'
    _description = 'Tarifa de envío por provincia'
    _order = 'servicio desc, state_id, distrito_llave, id'

    servicio = fields.Selection(SERVICIOS, 'Quién lo lleva', required=True, default='propio')
    state_id = fields.Many2one('res.country.state', 'Provincia', required=True, ondelete='restrict',
                               domain="[('country_id.code', '=', 'PA')]")
    distrito = fields.Char('Distrito', help='Vacío: vale para toda la provincia. Con un distrito, manda sobre la '
                                            'tarifa de la provincia.')
    distrito_llave = fields.Char(compute='_compute_distrito_llave', store=True)
    precio = fields.Float('Tarifa (USD)', digits=(10, 2), required=True,
                          help='El envío completo, antes de descontar lo que ya trae el precio de los productos.')

    _unica = models.Constraint('UNIQUE(servicio, state_id, distrito_llave)',
                               'Ya hay una tarifa de ese servicio para ese lugar.')

    @api.depends('distrito')
    def _compute_distrito_llave(self):
        for tarifa in self:
            tarifa.distrito_llave = normal(tarifa.distrito)

    @api.constrains('precio')
    def _check_precio(self):
        # En 0 se leería como un envío gratis que nadie decidió.
        if any(tarifa.precio <= 0 for tarifa in self):
            raise ValidationError(self.env._('La tarifa tiene que ser mayor que cero.'))

    @api.depends('servicio', 'state_id', 'distrito')
    def _compute_display_name(self):
        servicios = dict(self._fields['servicio']._description_selection(self.env))
        for tarifa in self:
            lugar = ', '.join(p for p in (tarifa.distrito, tarifa.state_id.name) if p)
            tarifa.display_name = f'{servicios.get(tarifa.servicio, "")}: {lugar}'

    @api.model
    def _buscar(self, servicio, provincia, distrito=''):
        """La tarifa de ``servicio`` para el distrito o, si no tiene una propia, la de toda la provincia (o vacía)."""
        if not provincia:
            return self.browse()
        llaves = list(dict.fromkeys([normal(distrito), '']))
        halladas = self.sudo().search([('servicio', '=', servicio), ('state_id', '=', provincia.id),
                                       ('distrito_llave', 'in', llaves)])
        return halladas.sorted(lambda t: llaves.index(t.distrito_llave or ''))[:1]
