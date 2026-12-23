"""Los ajustes de la ficha que vende, en la pantalla de la tienda de impulso. Apagados y sin cifras de fábrica."""
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class DcasaImpulso(models.Model):
    _inherit = 'dcasa.impulso'

    promo_ids = fields.One2many(domain=[('tipo', '=', 'lleva')])

    usar_paquetes = fields.Boolean(
        'Paquetes de 2 y 3', tracking=True,
        help='Un descuento por llevar 2 o 3 del mismo producto (se pueden mezclar tallas y colores). Se ve en la ficha '
             'y el carrito lo descuenta solo.')
    paquete_ids = fields.One2many('dcasa.impulso.promo', 'impulso_id', 'Paquetes', domain=[('tipo', '=', 'paquete')],
                                  context={'default_tipo': 'paquete'})

    usar_fecha_entrega = fields.Boolean(
        'Fecha estimada de entrega', tracking=True,
        help='En la ficha y en el carrito: «Entrega estimada: entre el lunes 4 y el miércoles 6 de enero». Se calcula '
             'con los días que escribes abajo.')
    entrega_dias_min = fields.Integer('Entrega: desde (días hábiles)', tracking=True)
    entrega_dias_max = fields.Integer('Entrega: hasta (días hábiles)', tracking=True,
                                      help='En 0 no sale ninguna fecha, aunque esté encendida.')
    entrega_hora_corte = fields.Integer(
        'Hora de corte', tracking=True,
        help='De 1 a 23, hora de Panamá. Desde esa hora, el pedido cuenta como del día hábil siguiente (15 = 3 p. m.). '
             'En 0 no hay corte.')
    entrega_sabados = fields.Boolean('El sábado también se entrega', tracking=True)
    entrega_zona = fields.Char(
        'Dónde rige esa fecha', translate=True, tracking=True,
        help='Opcional. Sale al lado de la fecha, por ejemplo «en Ciudad de Panamá».')
    dia_sin_entrega_ids = fields.One2many('dcasa.dia.sin.entrega', 'impulso_id', 'Días en que no se entrega')

    usar_paga_al_recibir = fields.Boolean(
        '«Paga al recibir» junto al botón', tracking=True,
        help='Sale solo si el pago contra entrega está encendido y ese producto se puede pagar así (por su precio y '
             'por el abono).')
    usar_guia_tallas = fields.Boolean('Guía de tallas', tracking=True,
                                      help='En los productos que tengan una guía. Se escriben en «Guías de tallas».')
    usar_quedan = fields.Boolean(
        '«Quedan 3» de la talla elegida', tracking=True,
        help='El número real de unidades libres. Solo sale con «Mi inventario está al día» marcado.')
    quedan_hasta = fields.Integer('Mostrar el número desde que queden', default=5, tracking=True,
                                  help='Solo cambia el texto de los productos que ya dicen «Quedan pocas»: el '
                                       'límite de eso se escribe en cada producto (5 de fábrica).')
    usar_resena_foto = fields.Boolean(
        'Opiniones con foto', tracking=True,
        help='El cliente que compró puede subir una foto con su opinión. Nada se publica sin que Gerencia lo apruebe.')

    @api.constrains('entrega_dias_min', 'entrega_dias_max', 'entrega_hora_corte', 'quedan_hasta')
    def _check_ficha_venta(self):
        for ajuste in self:
            if not 0 <= ajuste.entrega_dias_min <= ajuste.entrega_dias_max <= 60:
                raise ValidationError(self.env._(
                    'Los días de entrega van de 0 a 60, y «hasta» no puede ser menor que «desde».'))
            if not 0 <= ajuste.entrega_hora_corte <= 23:
                raise ValidationError(self.env._('La hora de corte va de 0 a 23.'))
            if not 1 <= ajuste.quedan_hasta <= 20:
                raise ValidationError(self.env._('«Quedan» se muestra desde 1 hasta 20 unidades.'))
