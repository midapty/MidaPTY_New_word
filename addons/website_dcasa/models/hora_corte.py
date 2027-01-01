"""El aviso de la hora de corte (pedido de la dueña, 2026-12-30; sábado, domingo, «Días sin envíos», antes de la hora y
agencia: 2027-01-01).

«Nosotros ponemos la hora a la cual ese aviso le dice al cliente que no se envía el mismo día si está tratando de
pagar a determinada hora.» Ajustes del sitio (Sitio web › Configuración › Ajustes › «Aviso de la hora de corte»):

* ``website.dcasa_hora_corte``: la hora de lunes a viernes, en hora de Panamá (America/Panama), con minutos. **SIN
  HORA DE FÁBRICA**: en blanco (0:00) = el aviso no sale en ninguna parte, ningún día;
* ``website.dcasa_hora_corte_sabado``: la hora de los sábados. En blanco = la misma de lunes a viernes (lo único seguro
  sin inventar una hora: es la que ya puso la dueña);
* ``website.dcasa_dias_sin_envios``: las fechas en que no hay envíos (feriados, inventario…), una por renglón,
  ``dd/mm/aaaa``. **VACÍA de fábrica** (no se inventan feriados). Los domingos nunca hay envíos;
* tres textos, con tuteo, que la dueña cambia: ANTES de la hora (en futuro: «si pagas después de…»), DESPUÉS de la hora
  (en presente) y el de un día SIN ENVÍOS (domingo o una fecha de la lista). Vacío = la frase de fábrica;
* ``website.dcasa_hora_corte_avisar_antes``: si el aviso sale también antes de la hora (encendido de fábrica).

En los textos, ``{hora}`` = «1:00 p. m.», ``{la_hora}`` = «la 1:00 p. m.» / «las 2:30 p. m.» y ``{dia}`` = el día en que
sale de verdad: «mañana» si mañana hay envíos; si no, la fecha en hora de Panamá («el lunes 4 de enero»). Con agencia de
transporte, ``{dia}`` dice «hacia la agencia mañana» y al final va que el tiempo de llegada depende de la agencia (sin
prometer días de entrega). Ninguna frase de fábrica promete horas de entrega.

Cuándo sale: solo si el pedido se ENVÍA (a domicilio, por mensajería o a la sucursal de una agencia de transporte) y
nunca con «Retiro en tienda». Cómo se entrega lo dice ``sale.order._dcasa_corte_como`` (aquí, el método de entrega;
``dcasa_zona_ataque`` lo afina con la entrega del enlace de pago, que sabe de la agencia y de «Va a domicilio» sin
método).

Dónde sale: el paso de pago de la tienda (``/shop/payment``), la ventana «Pagar» del pedido a la que lleva el enlace de
pago (``/my/orders/<id>``), la página ``/mi-compra``, el mensaje con el enlace de pago que manda la Zona o una vendedora
y el de Juan (``dcasa_zona_ataque``).

``sale.order._dcasa_aviso_hora_corte_texto`` es la única fuente y **nunca lanza un error**: un fallo se anota y devuelve
``''`` (se lee dentro de una página de pago y del mensaje con el enlace: un aviso no puede tumbar un pago).
"""
import logging
import re
from datetime import date, timedelta
from typing import NamedTuple

import pytz

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .horario_tienda import hora_amable

_logger = logging.getLogger(__name__)

ZONA = pytz.timezone('America/Panama')
MARCA_HORA = '{hora}'
MARCA_LA_HORA = '{la_hora}'
MARCA_DIA = '{dia}'
TEXTO_ANTES = 'Si pagas después de {la_hora}, lo más probable es que tu pedido salga {dia}.'
TEXTO_DESPUES = 'Como pagas después de {la_hora}, lo más probable es que tu pedido salga {dia}.'
TEXTO_SIN_ENVIOS = 'Hoy no hay envíos: lo más probable es que tu pedido salga {dia}.'
NOTA_AGENCIA = 'Desde ahí, el tiempo de llegada depende de la agencia.'
# La frase de fábrica de antes (2026-12-30): la migración 19.0.1.29.0 la cambia por TEXTO_DESPUES donde nadie la editó.
TEXTO_DE_FABRICA_VIEJO = 'Si pagas después de las {hora}, lo más probable es que tu pedido salga al día siguiente.'
# Se conserva el nombre: es la frase de fábrica del texto que ya existía (el de después de la hora).
TEXTO_DE_FABRICA = TEXTO_DESPUES

# Cómo se entrega, para el aviso.
ENVIO, AGENCIA = 'envio', 'agencia'
SABADO, DOMINGO = 5, 6
DIAS = ('lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo')
MESES = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
         'noviembre', 'diciembre')
FECHA = re.compile(r'(\d{1,2})[/-](\d{1,2})[/-](\d{4})')
# Si por un error toda la lista cubre meses enteros, no se busca para siempre.
TOPE_DE_DIAS = 60


def ahora_en_panama():
    """La hora de Panamá ahora mismo (sin zona). Las pruebas la cambian por una fija."""
    return pytz.utc.localize(fields.Datetime.now()).astimezone(ZONA).replace(tzinfo=None)


def leer_dias_sin_envios(texto):
    """Las fechas de «Días sin envíos» (una por renglón; también sirven comas o punto y coma), ``dd/mm/aaaa``. Una que
    no se entiende lanza ``ValueError`` con ese pedazo."""
    fechas = set()
    for crudo in re.split(r'[\n,;]+', texto or ''):
        pedazo = crudo.strip()
        if not pedazo:
            continue
        partes = FECHA.fullmatch(pedazo)
        if not partes:
            raise ValueError(pedazo)
        dia, mes, ano = map(int, partes.groups())
        try:
            fechas.add(date(ano, mes, dia))
        except ValueError:
            raise ValueError(pedazo) from None
    return frozenset(fechas)


def hay_envios(dia, sin_envios):
    return dia.weekday() != DOMINGO and dia not in sin_envios


def siguiente_dia_de_envios(hoy, sin_envios):
    """El próximo día con envíos, sin contar hoy."""
    dia = hoy + timedelta(days=1)
    for _intento in range(TOPE_DE_DIAS):
        if hay_envios(dia, sin_envios):
            break
        dia += timedelta(days=1)
    return dia


def cuando_sale(hoy, sale):
    """«mañana» o «el lunes 4 de enero»."""
    if sale == hoy + timedelta(days=1):
        return 'mañana'
    return f'el {DIAS[sale.weekday()]} {sale.day} de {MESES[sale.month - 1]}'


def la_hora(valor):
    """13.0 → «la 1:00 p. m.» · 14.5 → «las 2:30 p. m.»"""
    texto = hora_amable(valor)
    return f"{'la' if texto.startswith('1:') else 'las'} {texto}"


def hora_valida(valor):
    return bool(valor) and 0 < valor < 24


class Reglas(NamedTuple):
    """Lo que la dueña puso en el sitio, ya leído."""
    hora: float
    hora_sabado: float = 0.0
    sin_envios: frozenset = frozenset()
    antes: str = ''
    despues: str = ''
    sin_envios_texto: str = ''
    avisar_antes: bool = True


def armar_aviso(reglas, ahora, como=ENVIO):
    """El aviso armado para pagar ``ahora`` (hora de Panamá, sin zona), o ``''``. Función pura (sin base de datos).

    Sin hora de lunes a viernes, o si no se envía (``como`` vacío = retiro o nada que entregar), no sale nada. Un día
    sin envíos (domingo o de la lista) sale todo el día; un día con envíos, antes de la hora (si ``avisar_antes``) y
    desde la hora hasta la medianoche."""
    if not hora_valida(reglas.hora) or como not in (ENVIO, AGENCIA):
        return ''
    hoy = ahora.date()
    dia = cuando_sale(hoy, siguiente_dia_de_envios(hoy, reglas.sin_envios))
    if como == AGENCIA:
        dia = f'hacia la agencia {dia}'
    corte = reglas.hora_sabado if hoy.weekday() == SABADO and hora_valida(reglas.hora_sabado) else reglas.hora
    if not hay_envios(hoy, reglas.sin_envios):
        texto = reglas.sin_envios_texto or TEXTO_SIN_ENVIOS
    elif ahora.hour + ahora.minute / 60.0 + ahora.second / 3600.0 >= corte:
        texto = reglas.despues or TEXTO_DESPUES
    elif reglas.avisar_antes:
        texto = reglas.antes or TEXTO_ANTES
    else:
        return ''
    texto = ' '.join(texto.split())
    texto = (texto.replace(MARCA_LA_HORA, la_hora(corte)).replace(MARCA_HORA, hora_amable(corte))
             .replace(MARCA_DIA, dia))
    return f'{texto} {NOTA_AGENCIA}' if como == AGENCIA else texto


def _limpio(texto):
    return ' '.join((texto or '').split())


class Website(models.Model):
    _inherit = 'website'

    dcasa_hora_corte = fields.Float(
        string='Hora de corte del envío',
        help='Hora de Panamá, de lunes a viernes. Si el cliente paga a esta hora o después (hasta la medianoche), ve '
             'que su pedido probablemente sale el siguiente día con envíos. Solo con envío (domicilio, mensajería o '
             'agencia), nunca con «Retiro en tienda». En blanco (0:00) = el aviso no sale ningún día.')
    dcasa_hora_corte_sabado = fields.Float(
        string='Hora de corte de los sábados',
        help='Hora de Panamá. En blanco (0:00) = la misma de lunes a viernes. Los domingos nunca hay envíos.')
    dcasa_dias_sin_envios = fields.Text(
        string='Días sin envíos',
        help='Las fechas en que no salen pedidos (feriados, inventario…), una por renglón, con el año: 04/01/2027. Ese '
             'día y la víspera, el aviso dice qué día sale el pedido. Vacío = solo los domingos.')
    dcasa_hora_corte_avisar_antes = fields.Boolean(
        string='Avisar también antes de la hora', default=True,
        help='Encendido: antes de la hora de corte el cliente ya lee que, si paga después, su pedido probablemente '
             'sale otro día. Apagado: el aviso sale solo desde la hora de corte.')
    dcasa_hora_corte_texto_antes = fields.Char(
        string='Aviso antes de la hora', default=TEXTO_ANTES,
        help='Lo que lee el cliente antes de la hora de corte. {la_hora} = «la 1:00 p. m.», {hora} = «1:00 p. m.», '
             '{dia} = el día en que sale («mañana» o «el lunes 4 de enero»). Vacío = la frase de fábrica.')
    dcasa_hora_corte_texto = fields.Char(
        string='Aviso después de la hora', default=TEXTO_DESPUES,
        help='Lo que lee el cliente desde la hora de corte hasta la medianoche. {la_hora} = «la 1:00 p. m.», {hora} '
             '= «1:00 p. m.», {dia} = el día en que sale («mañana» o «el lunes 4 de enero»). Vacío = la frase de '
             'fábrica.')
    dcasa_hora_corte_texto_sin_envios = fields.Char(
        string='Aviso de un día sin envíos', default=TEXTO_SIN_ENVIOS,
        help='Lo que lee el cliente un domingo o un día de la lista «Días sin envíos». {dia} = el día en que '
             'sale. Vacío = la frase de fábrica.')

    @api.constrains('dcasa_hora_corte', 'dcasa_hora_corte_sabado')
    def _dcasa_revisar_hora_corte(self):
        for sitio in self:
            for hora in (sitio.dcasa_hora_corte, sitio.dcasa_hora_corte_sabado):
                if hora and not 0 <= hora < 24:
                    raise ValidationError(self.env._('La hora de corte va de 0:00 a 23:59 (0:00 = sin aviso).'))

    @api.constrains('dcasa_dias_sin_envios')
    def _dcasa_revisar_dias_sin_envios(self):
        for sitio in self:
            try:
                leer_dias_sin_envios(sitio.dcasa_dias_sin_envios)
            except ValueError as error:
                raise ValidationError(self.env._(
                    'No entiendo la fecha «%s» en «Días sin envíos». Escribe una por renglón, con el año, así: '
                    '04/01/2027.', error)) from None

    def _dcasa_reglas_hora_corte(self):
        self.ensure_one()
        sitio = self.sudo()
        return Reglas(
            hora=sitio.dcasa_hora_corte, hora_sabado=sitio.dcasa_hora_corte_sabado,
            sin_envios=leer_dias_sin_envios(sitio.dcasa_dias_sin_envios),
            antes=_limpio(sitio.dcasa_hora_corte_texto_antes), despues=_limpio(sitio.dcasa_hora_corte_texto),
            sin_envios_texto=_limpio(sitio.dcasa_hora_corte_texto_sin_envios),
            avisar_antes=sitio.dcasa_hora_corte_avisar_antes)

    def _dcasa_aviso_hora_corte(self, ahora=None, como=ENVIO):
        """El aviso de este sitio a esta hora de Panamá, o ``''`` (sin hora de corte o sin envío)."""
        self.ensure_one()
        return armar_aviso(self._dcasa_reglas_hora_corte(), ahora or ahora_en_panama(), como)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _dcasa_corte_como(self):
        """Cómo sale el pedido, para el aviso: ``'agencia'`` (sucursal de una empresa de transporte), ``'envio'`` (a
        domicilio o mensajería) o ``''`` (retiro en la tienda o sin método). Aquí, por el método de entrega;
        ``dcasa_zona_ataque`` lo afina con la entrega del enlace de pago."""
        self.ensure_one()
        carrier = self.sudo().carrier_id
        if not carrier:
            return ''
        if 'dcasa_transporte' in carrier._fields and carrier.dcasa_transporte:
            return AGENCIA
        if 'dcasa_mensajeria' in carrier._fields and carrier.dcasa_mensajeria:
            return ENVIO
        return ENVIO if carrier._dcasa_es_domicilio() else ''

    def _dcasa_corte_es_envio(self):
        """¿El pedido sale de la tienda (a domicilio, mensajería o agencia) y no se retira en la tienda?"""
        return bool(self._dcasa_corte_como())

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
        """El aviso de la hora de corte para pagar ESTE pedido ahora, o ``''`` si no toca: sin hora de corte, sin envío
        (retiro en tienda), antes de la hora con «Avisar también antes» apagado o un pedido cancelado. Nunca lanza un
        error: un fallo se anota y devuelve ``''``."""
        try:
            self.ensure_one()
            orden = self.sudo()
            if orden.state == 'cancel':
                return ''
            como = orden._dcasa_corte_como()
            if not como:
                return ''
            sitio = orden._dcasa_sitio_del_corte()
            return sitio._dcasa_aviso_hora_corte(ahora, como) if sitio else ''
        except Exception:  # noqa: BLE001 - nunca tumba una página de pago ni el mensaje con el enlace
            _logger.warning('No se pudo armar el aviso de la hora de corte.', exc_info=True)
            return ''
