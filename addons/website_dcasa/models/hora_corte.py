"""El aviso de la hora de corte (pedido de la dueña, 2026-12-30).

«Nosotros ponemos la hora a la cual ese aviso le dice al cliente que no se envía el mismo día si está tratando de
pagar a determinada hora.» Dos ajustes del sitio (Ajustes › Tienda en línea › «Aviso de la hora de corte»):

* ``website.dcasa_hora_corte``: la hora, en hora de Panamá (America/Panama), con minutos. **SIN HORA DE FÁBRICA**: en
  blanco (0:00) = el aviso no sale en ninguna parte;
* ``website.dcasa_hora_corte_texto``: lo que lee el cliente. ``{hora}`` se cambia sola por la hora en 12 h
  («1:00 p. m.»). Vacío = la frase de fábrica (``TEXTO_DE_FABRICA``), que no promete ningún día.

Cuándo sale: solo si el pedido se ENVÍA (a domicilio, por mensajería o a la sucursal de una agencia de transporte: en
los tres casos el paquete tiene que salir de la tienda ese día) y nunca con «Retiro en tienda»; y solo si la hora de
Panamá es igual o posterior a la hora de corte de ese día (hasta la medianoche). Qué cuenta como envío lo decide
``sale.order._dcasa_corte_es_envio`` (aquí, el método de entrega; ``dcasa_zona_ataque`` lo afina con la entrega del
enlace de pago, que sabe de la agencia y de «Va a domicilio» sin método).

Dónde sale: el paso de pago de la tienda (``/shop/payment``), la ventana «Pagar» del pedido a la que lleva el enlace de
pago (``/my/orders/<id>``), la página ``/mi-compra`` y el mensaje con el enlace de pago que manda la Zona o una
vendedora (``dcasa_zona_ataque``, que además lo devuelve en ``aviso_hora_corte``).

``sale.order._dcasa_aviso_hora_corte_texto`` es la única fuente y **nunca lanza un error**: un fallo se anota y devuelve
``''`` (se lee dentro de una página de pago y del mensaje con el enlace: un aviso no puede tumbar un pago).
"""
import logging

import pytz

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .horario_tienda import hora_amable

_logger = logging.getLogger(__name__)

ZONA = pytz.timezone('America/Panama')
MARCA_HORA = '{hora}'
TEXTO_DE_FABRICA = 'Si pagas después de las {hora}, lo más probable es que tu pedido salga al día siguiente.'


def ahora_en_panama():
    """La hora de Panamá ahora mismo (sin zona). Las pruebas la cambian por una fija."""
    return pytz.utc.localize(fields.Datetime.now()).astimezone(ZONA).replace(tzinfo=None)


def armar_aviso(hora_corte, texto, ahora):
    """El aviso armado si ``ahora`` (hora de Panamá) ya pasó la hora de corte, o ``''``. ``hora_corte`` en horas
    (13.5 = 1:30 p. m.); 0 o vacío = apagado. Función pura (sin base de datos)."""
    if not hora_corte or hora_corte <= 0 or hora_corte >= 24:
        return ''
    if ahora.hour + ahora.minute / 60.0 + ahora.second / 3600.0 < hora_corte:
        return ''
    texto = ' '.join((texto or '').split()) or TEXTO_DE_FABRICA
    return texto.replace(MARCA_HORA, hora_amable(hora_corte))


class Website(models.Model):
    _inherit = 'website'

    dcasa_hora_corte = fields.Float(
        string='Hora de corte del envío',
        help='Hora de Panamá. Si el cliente paga a esta hora o después (hasta la medianoche), ve un aviso de que su '
             'pedido probablemente sale al día siguiente. Solo con envío (domicilio, mensajería o agencia), nunca con '
             '«Retiro en tienda». En blanco (0:00) = el aviso no sale.')
    dcasa_hora_corte_texto = fields.Char(
        string='Aviso de la hora de corte', default=TEXTO_DE_FABRICA,
        help='Lo que lee el cliente después de la hora de corte. Escribe {hora} donde va la hora: se pone sola '
             '(«1:00 p. m.»). Vacío = la frase de fábrica.')

    @api.constrains('dcasa_hora_corte')
    def _dcasa_revisar_hora_corte(self):
        for sitio in self:
            if sitio.dcasa_hora_corte and not 0 <= sitio.dcasa_hora_corte < 24:
                raise ValidationError(self.env._('La hora de corte va de 0:00 a 23:59 (0:00 = sin aviso).'))

    def _dcasa_aviso_hora_corte(self, ahora=None):
        """El aviso de este sitio a esta hora de Panamá, o ``''`` (sin hora de corte o todavía antes de ella)."""
        self.ensure_one()
        sitio = self.sudo()
        return armar_aviso(sitio.dcasa_hora_corte, sitio.dcasa_hora_corte_texto, ahora or ahora_en_panama())


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _dcasa_corte_es_envio(self):
        """¿El pedido sale de la tienda (a domicilio, mensajería o agencia) y no se retira en la tienda? Aquí, por el
        método de entrega (``_dcasa_es_domicilio``: «Retiro…» o marcado como retiro no cuenta); sin método, no.
        ``dcasa_zona_ataque`` lo afina con la entrega del enlace de pago."""
        self.ensure_one()
        carrier = self.sudo().carrier_id
        return bool(carrier) and carrier._dcasa_es_domicilio()

    def _dcasa_sitio_del_corte(self):
        """El sitio cuyo ajuste vale: el de la orden o, para una venta de la Zona o de una vendedora (sin sitio), el
        primero de su empresa."""
        self.ensure_one()
        orden = self.sudo()
        if orden.website_id:
            return orden.website_id
        Sitio = self.env['website'].sudo()
        return Sitio.search([('company_id', '=', orden.company_id.id)], limit=1) or Sitio.search([], limit=1)

    def _dcasa_aviso_hora_corte_texto(self, ahora=None):
        """El aviso de la hora de corte para pagar ESTE pedido ahora, o ``''`` si no toca: sin hora de corte, antes de
        la hora, sin envío (retiro en tienda) o un pedido cancelado. Nunca lanza un error: un fallo se anota y devuelve
        ``''``."""
        try:
            self.ensure_one()
            orden = self.sudo()
            if orden.state == 'cancel' or not orden._dcasa_corte_es_envio():
                return ''
            sitio = orden._dcasa_sitio_del_corte()
            return sitio._dcasa_aviso_hora_corte(ahora) if sitio else ''
        except Exception:  # noqa: BLE001 - nunca tumba una página de pago ni el mensaje con el enlace
            _logger.warning('No se pudo armar el aviso de la hora de corte.', exc_info=True)
            return ''
