"""Los ajustes del envío por provincia (Ajustes › Tienda en línea). Apagado de fábrica y sin cifras."""
from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .parte import MODOS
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
    dcasa_zonas_modo = fields.Selection(
        MODOS, 'El precio de los productos', required=True, default='incluido', readonly=True,
        help='Lo cambia «Envíos › Envío incluido o aparte», que mueve los precios a la vez.')
    dcasa_zonas_absorbe = fields.Float(
        'Diferencia que pone la tienda con la mensajería (USD)', digits=(10, 2), default=2.0,
        help='Con el envío dentro del precio: si la tarifa pasa lo que trae el precio por esta cantidad o menos, el '
             'cliente no paga la diferencia. Solo si a la compra le queda el margen mínimo. En 0, la paga siempre.')
    dcasa_zonas_absorbe_propio = fields.Float(
        'Diferencia que pone la tienda con el reparto propio (USD)', digits=(10, 2), default=2.0,
        help='Lo mismo, para la red de la tienda.')
    dcasa_zonas_margen = fields.Float(
        'Margen mínimo para poner esa diferencia (%)', digits=(5, 1), default=30.0,
        help='Lo vendido menos el costo de los productos y el envío completo, entre lo vendido, sin ITBMS. Un producto '
             'sin costo anotado no cuenta: el cliente paga la diferencia.')
    dcasa_zonas_sin_diferencia = fields.Boolean(
        'El cliente nunca paga una diferencia', default=True,
        help='Con el envío dentro del precio: aunque la tarifa pase lo que trae el precio, la pone la tienda. Apagado, '
             'rigen el tope y el margen de abajo. No vale con el envío aparte ni si nada del carrito trae envío.')
    dcasa_zonas_viaje_minimo = fields.Integer(
        'Paquetes para que salga un viaje', default=8,
        help='Los lugares marcados «Sale por viaje» en las tarifas del reparto propio esperan a que se junten estos.')
    dcasa_zonas_viaje_horas = fields.Integer(
        'Horas de espera para juntarlos', default=24,
        help='Pasadas estas horas sin juntarse, se le avisa a Gerencia para que decida si va por la mensajería. En 0, '
             'no se avisa.')
    dcasa_zonas_pago_intento = fields.Float(
        'Pago al motorizado si fue y no pudo entregar (USD)', digits=(10, 2), default=0.0, groups='base.group_user',
        help='Lo de cada paquete entregado va en las tarifas del reparto propio. En 0, no se lleva la cuenta.')
    dcasa_zonas_corte = fields.Integer(
        'Hora de corte del reparto propio (0 a 23)', default=0,
        help='De Panamá: 15 = 3:00 p. m. El cliente lee que, si paga antes, su pedido puede llegar el mismo día. No '
             'sale donde se espera a juntar un viaje ni con la mensajería. En 0, no se dice nada.')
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

    @api.constrains('dcasa_zonas_absorbe', 'dcasa_zonas_absorbe_propio', 'dcasa_zonas_margen')
    def _check_dcasa_zonas_absorbe(self):
        if any(min(sitio.dcasa_zonas_absorbe, sitio.dcasa_zonas_absorbe_propio) < 0
               or not 0 <= sitio.dcasa_zonas_margen < 100 for sitio in self):
            raise ValidationError(self.env._('La diferencia que pone la tienda no puede ser negativa y el margen va '
                                             'de 0 a menos de 100.'))

    @api.constrains('dcasa_zonas_viaje_minimo', 'dcasa_zonas_viaje_horas', 'dcasa_zonas_pago_intento')
    def _check_dcasa_zonas_viaje(self):
        if any(sitio.dcasa_zonas_viaje_minimo < 1 or min(sitio.dcasa_zonas_viaje_horas,
                                                         sitio.dcasa_zonas_pago_intento) < 0 for sitio in self):
            raise ValidationError(self.env._('Un viaje sale con al menos 1 paquete; las horas y el pago no pueden ser '
                                             'negativos.'))

    @api.constrains('dcasa_zonas_corte')
    def _check_dcasa_zonas_corte(self):
        if any(not 0 <= sitio.dcasa_zonas_corte <= 23 for sitio in self):
            raise ValidationError(self.env._('La hora de corte va de 0 a 23.'))

    @api.constrains('dcasa_zonas_cargo')
    def _check_dcasa_zonas_cargo(self):
        if any(sitio.dcasa_zonas_cargo < 0 for sitio in self):
            raise ValidationError(self.env._('El cargo por gestión no puede ser negativo.'))

    def _dcasa_zonas_rige(self):
        """¿Rige el envío por provincia? No, con el envío gratis del sitio o con las dos entregas (dcasa_ubicacion)."""
        sitio = self.sudo()
        return bool(sitio) and sitio.dcasa_zonas_activo and not sitio.dcasa_flete_activo \
            and not sitio._dcasa_envio_gratis_activo()

    def _dcasa_costo_envio_texto(self, donde, producto=None):
        if not self._dcasa_zonas_rige():
            return super()._dcasa_costo_envio_texto(donde, producto)
        if donde == 'pedir':
            return self.env._('el pago y la entrega. El costo del envío lo ves antes de pagar')
        incluido = producto._dcasa_envio_en_el_precio() if producto else self.sudo().dcasa_zonas_modo == 'incluido'
        if incluido and self.sudo().dcasa_zonas_sin_diferencia:
            return self.env._('El precio ya trae el envío.')
        if incluido:
            return self.env._('El precio ya trae el envío. Si a tu provincia le toca una diferencia, la ves antes de '
                              'pagar.')
        return self.env._('Escoges quién te lo lleva y ves el costo antes de pagar.')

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
    dcasa_envio_exigido = fields.Boolean(related='website_id.dcasa_envio_exigido', readonly=False)
    dcasa_zonas_modo = fields.Selection(related='website_id.dcasa_zonas_modo')
    dcasa_zonas_absorbe = fields.Float(related='website_id.dcasa_zonas_absorbe', readonly=False)
    dcasa_zonas_absorbe_propio = fields.Float(related='website_id.dcasa_zonas_absorbe_propio', readonly=False)
    dcasa_zonas_margen = fields.Float(related='website_id.dcasa_zonas_margen', readonly=False)
    dcasa_zonas_cargo = fields.Float(related='website_id.dcasa_zonas_cargo', readonly=False)
    dcasa_zonas_recaudo = fields.Boolean(related='website_id.dcasa_zonas_recaudo', readonly=False)
    dcasa_zonas_origen = fields.Selection(related='website_id.dcasa_zonas_origen', readonly=False)
    dcasa_zonas_sin_diferencia = fields.Boolean(related='website_id.dcasa_zonas_sin_diferencia', readonly=False)
    dcasa_zonas_viaje_minimo = fields.Integer(related='website_id.dcasa_zonas_viaje_minimo', readonly=False)
    dcasa_zonas_viaje_horas = fields.Integer(related='website_id.dcasa_zonas_viaje_horas', readonly=False)
    dcasa_zonas_pago_intento = fields.Float(related='website_id.dcasa_zonas_pago_intento', readonly=False)
    dcasa_zonas_corte = fields.Integer(related='website_id.dcasa_zonas_corte', readonly=False)
    dcasa_zonas_empresa = fields.Char(related='website_id.dcasa_zonas_empresa', readonly=False)
