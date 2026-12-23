"""Los ajustes del envío por provincia (Ajustes › Sitio web). Apagado de fábrica y sin cifras."""
from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .tarifa import ORIGENES

# Las provincias y comarcas de Panamá (ISO 3166-2:PA). Odoo no trae ninguna.
PROVINCIAS = [
    ('1', 'Bocas del Toro'), ('2', 'Coclé'), ('3', 'Colón'), ('4', 'Chiriquí'), ('5', 'Darién'), ('6', 'Herrera'),
    ('7', 'Los Santos'), ('8', 'Panamá'), ('9', 'Veraguas'), ('10', 'Panamá Oeste'), ('EM', 'Emberá-Wounaan'),
    ('KY', 'Guna Yala'), ('NB', 'Ngäbe-Buglé'), ('NT', 'Naso Tjër Di'),
]
EMPRESA_DE_FABRICA = 'Empresa de mensajería'


class Website(models.Model):
    _inherit = 'website'

    dcasa_zonas_activo = fields.Boolean(
        'Envío por provincia', default=False,
        help='Apagado (de fábrica): la entrega a domicilio sale como siempre. Encendido: el paso de entrega da el '
             'precio con la tarifa de la provincia del cliente y marca la opción más económica. La provincia pasa a '
             'ser obligatoria en la dirección.')
    dcasa_zonas_incluido = fields.Float(
        'Envío que ya trae el precio de cada unidad (USD)', digits=(10, 2), default=0.0,
        help='Se descuenta de la tarifa por cada unidad del carrito, para no cobrar el envío dos veces. En 0, el '
             'cliente paga la tarifa completa.')
    dcasa_zonas_empresa = fields.Char(
        'Nombre de la empresa de mensajería', help='Como lo lee el cliente. Vacío: «Empresa de mensajería».')

    dcasa_zonas_origen = fields.Selection(
        ORIGENES, 'De dónde salen los paquetes', required=True, default='colon',
        help='Escoge qué tarifas de la mensajería rigen. Las del otro origen se quedan guardadas.')

    dcasa_zonas_cargo = fields.Float(
        'Cargo por gestión de la mensajería (USD)', digits=(10, 2), default=0.0,
        help='Lo que cobra la tienda por llevar el paquete a la empresa de mensajería. Se suma a su tarifa: el cliente '
             'lo ve dentro del precio del envío antes de pagar. En 0, no se cobra.')
    dcasa_zonas_recaudo = fields.Boolean(
        'La mensajería cobra al entregar', default=False,
        help='Encendido, un pedido que va a domicilio con la mensajería puede pagarse contra entrega. No lo enciendas '
             'hasta saber cuánto cobra la empresa por recaudar y cuándo deposita: ese costo no se suma solo.')

    @api.constrains('dcasa_zonas_cargo')
    def _check_dcasa_zonas_cargo(self):
        if any(sitio.dcasa_zonas_cargo < 0 for sitio in self):
            raise ValidationError(self.env._('El cargo por gestión no puede ser negativo.'))

    def _dcasa_zonas_rige(self):
        """¿Rige el envío por provincia? No, con el envío gratis del sitio o con las dos entregas (dcasa_ubicacion)."""
        sitio = self.sudo()
        return bool(sitio) and sitio.dcasa_zonas_activo and not sitio.dcasa_flete_activo \
            and not sitio._dcasa_envio_gratis_activo()

    def _dcasa_zonas_empresa(self):
        return (self.sudo().dcasa_zonas_empresa or '').strip() or self.env._(EMPRESA_DE_FABRICA)

    @api.model
    def _dcasa_zonas_provincias(self):
        """Crea las provincias que falten y devuelve todas las de Panamá. Se puede repetir."""
        pais = self.env.ref('base.pa').sudo()
        faltan = [{'country_id': pais.id, 'code': codigo, 'name': nombre} for codigo, nombre in PROVINCIAS
                  if codigo not in pais.state_ids.mapped('code')]
        if faltan:
            self.env['res.country.state'].sudo().create(faltan)
        return pais.state_ids

    @api.model
    def _dcasa_zonas_ajustar(self):
        """Encendido en algún sitio: las provincias, obligatorias en la dirección, y los métodos de la mensajería.
        Apagado en todos, la provincia deja de ser obligatoria."""
        encendido = bool(self.sudo().search_count([('dcasa_zonas_activo', '=', True)], limit=1))
        if encendido:
            self._dcasa_zonas_provincias()
            self.env['delivery.carrier']._dcasa_zonas_crear_mensajeria()
        recauda = bool(self.sudo().search_count([('dcasa_zonas_recaudo', '=', True)], limit=1))
        self.env['delivery.carrier'].sudo().with_context(active_test=False).search([
            ('dcasa_zona_mensajeria', '=', True), ('dcasa_zona_agencia', '=', False),
            ('allow_cash_on_delivery', '!=', recauda)]).allow_cash_on_delivery = recauda
        pais = self.env.ref('base.pa').sudo()
        if pais.state_required != encendido:
            pais.state_required = encendido

    @api.model_create_multi
    def create(self, vals_list):
        sitios = super().create(vals_list)
        if any(vals.get('dcasa_zonas_activo') or vals.get('dcasa_zonas_recaudo') for vals in vals_list):
            self._dcasa_zonas_ajustar()
        return sitios

    def write(self, vals):
        resultado = super().write(vals)
        if 'dcasa_zonas_activo' in vals or 'dcasa_zonas_recaudo' in vals:
            self._dcasa_zonas_ajustar()
        return resultado


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dcasa_zonas_activo = fields.Boolean(related='website_id.dcasa_zonas_activo', readonly=False)
    dcasa_zonas_incluido = fields.Float(related='website_id.dcasa_zonas_incluido', readonly=False)
    dcasa_zonas_cargo = fields.Float(related='website_id.dcasa_zonas_cargo', readonly=False)
    dcasa_zonas_recaudo = fields.Boolean(related='website_id.dcasa_zonas_recaudo', readonly=False)
    dcasa_zonas_origen = fields.Selection(related='website_id.dcasa_zonas_origen', readonly=False)
    dcasa_zonas_empresa = fields.Char(related='website_id.dcasa_zonas_empresa', readonly=False)
