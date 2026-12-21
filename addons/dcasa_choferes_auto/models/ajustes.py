"""Los ajustes de las alertas y de la liquidación, en la misma ficha de «Ajustes de los choferes».

Todo es ajustable por Gerencia y ``0`` apaga cada alerta. Los números de fábrica son solo un punto de partida
(la dueña no dio cifras): se ven y se cambian en Envíos › Ajustes de los choferes.
"""

from odoo import api, fields, models

MINUTOS_SIN_COBRAR = 30
HORAS_SIN_RENDIR = 24
HORAS_ATRASADA = 6
MAXIMO = 24 * 60 * 14
# Decisión del dueño (2026-12-21): a todos los choferes se les paga cada semana. El día lo escoge Gerencia (vacío de
# fábrica: no se inventa uno); ese día le llega a Caja el aviso con la lista de a quién se le paga y cuánto.
DIAS_DE_PAGO = [('0', 'Lunes'), ('1', 'Martes'), ('2', 'Miércoles'), ('3', 'Jueves'), ('4', 'Viernes'), ('5', 'Sábado'),
                ('6', 'Domingo')]


class DcasaChoferAjustesAuto(models.Model):
    _name = 'dcasa.chofer.ajustes'
    _inherit = ['dcasa.chofer.ajustes', 'mail.activity.mixin']

    minutos_sin_cobrar = fields.Integer(
        'Minutos antes de avisar «entrega sin cobrar»',
        required=True,
        default=MINUTOS_SIN_COBRAR,
        tracking=True,
        help='Si el chofer marcó «Ya entregué» un pedido contra entrega y pasan estos minutos sin que esté cobrado '
        '(efectivo anotado, Yappy o tarjeta), le llega un aviso a Gerencia en la campana. 0 apaga el aviso.',
    )
    horas_sin_rendir = fields.Integer(
        'Horas antes de avisar «efectivo sin entregar»',
        required=True,
        default=HORAS_SIN_RENDIR,
        tracking=True,
        help='Si el chofer cobró efectivo y pasan estas horas sin que lo haya entregado a la tienda, le llega un aviso '
        'a Gerencia. 0 apaga el aviso.',
    )
    horas_atrasada = fields.Integer(
        'Horas antes de avisar «entrega atrasada»',
        required=True,
        default=HORAS_ATRASADA,
        tracking=True,
        help='Si un chofer lleva un pedido más de estas horas sin cerrarlo, o ya pasó la fecha que se le prometió al '
        'cliente, le llega un aviso a Gerencia. 0 apaga el aviso por horas (el de la fecha prometida sigue).',
    )
    cobrar_factura_al_liquidar = fields.Boolean(
        'Al liquidar, registrar el cobro en la factura del cliente',
        default=True,
        tracking=True,
        help='Cuando el chofer entrega el efectivo al liquidar, el sistema registra ese pago en la factura del '
        'pedido (con el diario de efectivo), así la factura queda pagada sin que nadie lo haga a mano. Apágalo '
        'solo si Caja prefiere registrar ese pago por su cuenta.',
    )

    dia_pago = fields.Selection(
        DIAS_DE_PAGO,
        'Día de pago de los choferes',
        tracking=True,
        help='A los choferes se les paga una vez por semana. Ese día le llega a Caja y a Gerencia un aviso en la '
        'campana con la lista de a quién se le paga y cuánto; el aviso se quita solo cuando ya no queda nada por '
        'liquidar. Vacío: no hay aviso.',
    )

    _sin_cobrar_valido = models.Constraint(
        f'CHECK(minutos_sin_cobrar >= 0 AND minutos_sin_cobrar <= {MAXIMO})',
        'Los minutos van de 0 (apagado) a 14 días.',
    )
    _sin_rendir_valido = models.Constraint(
        f'CHECK(horas_sin_rendir >= 0 AND horas_sin_rendir <= {MAXIMO})', 'Las horas van de 0 (apagado) a 14 días.'
    )
    _atrasada_valida = models.Constraint(
        f'CHECK(horas_atrasada >= 0 AND horas_atrasada <= {MAXIMO})', 'Las horas van de 0 (apagado) a 14 días.'
    )

    @api.model
    def _vigentes_auto(self):
        """Los valores que valen hoy (con ``sudo``: los lee el sistema): los de la ficha o, sin ficha, los de
        fábrica."""
        ficha = self.sudo().search([], order='id', limit=1)
        return {
            'minutos_sin_cobrar': ficha.minutos_sin_cobrar if ficha else MINUTOS_SIN_COBRAR,
            'horas_sin_rendir': ficha.horas_sin_rendir if ficha else HORAS_SIN_RENDIR,
            'horas_atrasada': ficha.horas_atrasada if ficha else HORAS_ATRASADA,
            'cobrar_factura_al_liquidar': ficha.cobrar_factura_al_liquidar if ficha else True,
            'dia_pago': ficha.dia_pago if ficha else False,
        }
