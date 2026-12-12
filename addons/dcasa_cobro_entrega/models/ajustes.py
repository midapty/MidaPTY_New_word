"""El interruptor y los límites de «Cobrar contra entrega con Yappy o tarjeta» (Ajustes › Sitio web).

TODO nace APAGADO: sin ``dcasa_cobro_entrega.activo`` no sale ningún botón, no se pone ninguna cookie y las rutas
contestan 404. Los límites son TÉCNICOS (que un enlace filtrado no llene la cuenta de Yappy o de Tilopay), no cifras del
negocio: la dueña decide los números definitivos.
"""
from odoo import fields, models

PARAM_ACTIVO = 'dcasa_cobro_entrega.activo'
PARAM_ABRIR_AQUI = 'dcasa_cobro_entrega.abrir_aqui'
PARAM_MAX_PEDIDO = 'dcasa_cobro_entrega.max_intentos_pedido'
PARAM_MAX_HORA = 'dcasa_cobro_entrega.max_cobros_por_hora'
MAX_PEDIDO_DE_FABRICA = 5      # cobros cerrados sin pagar por pedido (después: «llama a Caja»)
MAX_HORA_DE_FABRICA = 20       # cobros que abre un mismo repartidor en una hora


def _param(env, nombre):
    return env['ir.config_parameter'].sudo().get_param(nombre)


def activo(env):
    return _param(env, PARAM_ACTIVO) in ('True', 'true', '1')


def abrir_aqui(env):
    """«Abrir aquí»: el cliente teclea la tarjeta en el celular del chofer (respaldo; apagado de fábrica)."""
    return _param(env, PARAM_ABRIR_AQUI) in ('True', 'true', '1')


def _entero(env, nombre, de_fabrica):
    try:
        valor = int(float(_param(env, nombre)))
    except (TypeError, ValueError):
        return de_fabrica
    return valor if valor > 0 else de_fabrica


def max_intentos_por_pedido(env):
    return _entero(env, PARAM_MAX_PEDIDO, MAX_PEDIDO_DE_FABRICA)


def max_cobros_por_hora(env):
    return _entero(env, PARAM_MAX_HORA, MAX_HORA_DE_FABRICA)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dcasa_cobro_entrega_activo = fields.Boolean(
        'Cobrar contra entrega con Yappy o tarjeta', config_parameter=PARAM_ACTIVO,
        help='Enciende los botones «Cobrar con Yappy» y «Cobrar con tarjeta» en la página del QR de la factura, solo '
             'para el chofer que abrió antes su enlace de repartidor y solo en pedidos contra entrega sin pagar. '
             'Apagado: no sale nada. Yappy y Tilopay tienen que estar encendidos en Proveedores de pago.')
    dcasa_cobro_entrega_abrir_aqui = fields.Boolean(
        '«Abrir aquí»: que el cliente teclee la tarjeta en el celular del chofer', config_parameter=PARAM_ABRIR_AQUI,
        help='Apagado de fábrica. Con el QR el cliente paga en SU celular y el chofer nunca ve la tarjeta; '
             '«Abrir aquí» pone el celular del chofer en medio.')
    dcasa_cobro_entrega_max_pedido = fields.Integer(
        'Intentos sin pagar por pedido', config_parameter=PARAM_MAX_PEDIDO, default=MAX_PEDIDO_DE_FABRICA,
        help='Pasado este número de cobros cerrados sin pagar en un pedido, el chofer ve «llama a Caja». Es un límite '
             'técnico; el número lo decide la dueña.')
    dcasa_cobro_entrega_max_hora = fields.Integer(
        'Cobros por repartidor y por hora', config_parameter=PARAM_MAX_HORA, default=MAX_HORA_DE_FABRICA,
        help='Tope de cobros que abre un mismo repartidor en una hora (un enlace filtrado no llena la cuenta de Yappy '
             'o de Tilopay). Es un límite técnico; el número lo decide la dueña.')
