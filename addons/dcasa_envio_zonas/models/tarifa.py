"""Las tarifas del envío por provincia (y distrito) de cada servicio. Sin cifras de fábrica: las escribe Gerencia."""
import unicodedata

from odoo import api, fields, models
from odoo.exceptions import ValidationError

SERVICIOS = [('propio', 'Reparto propio'), ('mensajeria', 'Mensajería a domicilio'),
             ('agencia', 'Mensajería, retiro en agencia')]
ORIGENES = [('colon', 'Colón'), ('panama', 'Ciudad de Panamá')]
ESTADOS = [('si', 'Se ofrece'), ('confirmar', 'Por confirmar'), ('no', 'Sin cobertura')]


def normal(texto):
    """``texto`` sin tildes, mayúsculas ni espacios de más: «Ngäbe-Buglé » → «ngabe bugle»."""
    plano = unicodedata.normalize('NFKD', texto or '').encode('ascii', 'ignore').decode().lower()
    return ' '.join(''.join(c if c.isalnum() else ' ' for c in plano).split())


class EnvioZonaTarifa(models.Model):
    _name = 'dcasa.envio.zona.tarifa'
    _description = 'Tarifa de envío por provincia'
    _order = 'servicio desc, origen, state_id, distrito_llave, id'

    servicio = fields.Selection(SERVICIOS, 'Quién lo lleva', required=True, default='propio')
    origen = fields.Selection([('todos', 'Cualquiera'), *ORIGENES], 'Sale de', required=True, default='todos',
                              help='De dónde sale el paquete. Rige la del origen escogido en Ajustes › Sitio web, o la '
                                   'de «Cualquiera».')
    state_id = fields.Many2one('res.country.state', 'Provincia', required=True, ondelete='restrict',
                               domain="[('country_id.code', '=', 'PA')]")
    distrito = fields.Char('Distrito o lugar', help='Vacío: vale para toda la provincia. Con un distrito o un '
                                                    'corregimiento, manda sobre la tarifa de la provincia.')
    distrito_llave = fields.Char(compute='_compute_distrito_llave', store=True)
    precio = fields.Float('Tarifa (USD)', digits=(10, 2), required=True,
                          help='El envío completo, antes de descontar lo que ya trae el precio de los productos.')

    dias = fields.Integer('Días de entrega', help='Lo que tarda, aproximado. El cliente lo ve junto al precio. '
                                                  'En 0, no se le dice nada.')
    viaje = fields.Boolean('Sale por viaje', help='Solo del reparto propio: el pedido espera a que se junten varios '
                                                  'para el mismo viaje (Envíos › Viaje a la ciudad).')
    pago = fields.Float('Pago al motorizado (USD)', digits=(10, 2), groups='base.group_user',
                        help='Solo del reparto propio: lo que se le paga por cada paquete entregado. En 0, no se lleva '
                             'la cuenta. El cliente no lo ve.')
    estado = fields.Selection(ESTADOS, 'Estado', required=True, default='si',
                              help='Solo «Se ofrece» le sale al cliente. Un lugar por confirmar o sin cobertura '
                                   'tampoco toma la tarifa de su provincia.')

    _unica = models.Constraint('UNIQUE(servicio, origen, state_id, distrito_llave)',
                               'Ya hay una tarifa de ese servicio para ese lugar y ese origen.')

    @api.depends('distrito')
    def _compute_distrito_llave(self):
        for tarifa in self:
            tarifa.distrito_llave = normal(tarifa.distrito)

    @api.constrains('precio', 'dias', 'pago', 'estado')
    def _check_precio(self):
        # En 0 se leería como un envío gratis que nadie decidió.
        if any(min(tarifa.precio, tarifa.dias, tarifa.pago) < 0 or (not tarifa.precio and tarifa.estado != 'no')
               for tarifa in self):
            raise ValidationError(self.env._('La tarifa tiene que ser mayor que cero; los días y el '
                                             'pago, no negativos.'))

    @api.depends('servicio', 'state_id', 'distrito')
    def _compute_display_name(self):
        servicios = dict(self._fields['servicio']._description_selection(self.env))
        for tarifa in self:
            lugar = ', '.join(p for p in (tarifa.distrito, tarifa.state_id.name) if p)
            tarifa.display_name = f'{servicios.get(tarifa.servicio, "")}: {lugar}'

    @api.model
    def _buscar(self, servicio, origen, provincia, *lugares, todas=False):
        """La tarifa de ``servicio`` desde ``origen`` para el primero de los ``lugares`` (del más preciso al
        más amplio) que esté en la lista o, si ninguno está, la de toda la provincia. Vacía si no hay o si ese lugar no
        se ofrece (con ``todas``, la que haya, se ofrezca o no)."""
        if not provincia:
            return self.browse()
        llaves = list(dict.fromkeys([*map(normal, lugares), '']))
        halladas = self.sudo().search([('servicio', '=', servicio), ('state_id', '=', provincia.id),
                                       ('origen', 'in', (origen, 'todos')), ('distrito_llave', 'in', llaves)])
        tarifa = halladas.sorted(lambda t: (llaves.index(t.distrito_llave or ''), t.origen == 'todos'))[:1]
        return tarifa if todas else tarifa.filtered(lambda t: t.estado == 'si')

    @api.model
    def _lugares_de_mensajeria(self, origen):
        """``[(lugar, provincia)]`` donde llega la mensajería desde ``origen``, para sugerirlos en la dirección."""
        tarifas = self.sudo().search([('servicio', '!=', 'propio'), ('estado', '=', 'si'),
                                      ('origen', 'in', (origen, 'todos')), ('distrito', '!=', False)])
        return sorted({(t.distrito, t.state_id.name) for t in tarifas})
