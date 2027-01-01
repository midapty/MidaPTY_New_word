"""La fecha estimada de entrega y «Paga al recibir». Las dos salen de ajustes reales; si falta un dato, no se dicen."""
from datetime import timedelta

import pytz

from odoo import fields, models
from odoo.addons.dcasa_abono_precio.models import calculo
from odoo.addons.dcasa_impulso.models.website import ZONA
from odoo.addons.website_dcasa.models.black_weekend import _MESES
from odoo.addons.website_dcasa.models.contra_entrega import tope_de_contra_entrega

DIAS = ('lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo')


def rango_de_entrega(ahora, desde, hasta, *, corte=0, sabados=False, sin_entrega=()):
    """``(primer día, último día)`` contando días hábiles a partir del día en que se recibe el pedido.

    ``ahora`` es la hora de Panamá. Un pedido que entra pasada la hora de corte, o en un día en que no se entrega,
    cuenta como recibido el siguiente día hábil."""
    def habil(dia):
        return dia.weekday() < (6 if sabados else 5) and dia not in sin_entrega

    def siguiente(dia):
        dia += timedelta(days=1)
        while not habil(dia):
            dia += timedelta(days=1)
        return dia

    dia = ahora.date()
    if not habil(dia) or (corte and ahora.hour >= corte):
        dia = siguiente(dia)
    dias = [dia]
    while len(dias) <= hasta:
        dias.append(siguiente(dias[-1]))
    return dias[desde], dias[hasta]


def texto_del_rango(primero, ultimo):
    """«el lunes 4 de enero» o «entre el lunes 28 y el miércoles 30 de diciembre»."""
    def dia(fecha, con_mes=True):
        mes = f' de {_MESES[fecha.month - 1]}' if con_mes else ''
        return f'el {DIAS[fecha.weekday()]} {fecha.day}{mes}'

    if primero == ultimo:
        return dia(primero)
    return f'entre {dia(primero, primero.month != ultimo.month)} y {dia(ultimo)}'


class DcasaDiaSinEntrega(models.Model):
    _name = 'dcasa.dia.sin.entrega'
    _description = 'Día en que no se entrega'
    _order = 'fecha'
    _rec_name = 'fecha'

    impulso_id = fields.Many2one('dcasa.impulso', required=True, ondelete='cascade', index=True)
    fecha = fields.Date('Día', required=True)
    motivo = fields.Char('Motivo')

    _un_dia = models.Constraint('UNIQUE(impulso_id, fecha)', 'Ese día ya está en la lista.')


class Website(models.Model):
    _inherit = 'website'

    def _entrega_estimada(self, ahora=None):
        """«entre el lunes 28 y el miércoles 30 de diciembre en Ciudad de Panamá», o ``''`` si no hay días escritos."""
        ajuste = self._impulso()
        if not self._impulso_on('fecha_entrega') or not ajuste.entrega_dias_max:
            return ''
        ahora = pytz.utc.localize(ahora or fields.Datetime.now()).astimezone(ZONA)
        texto = texto_del_rango(*rango_de_entrega(
            ahora, ajuste.entrega_dias_min, ajuste.entrega_dias_max, corte=ajuste.entrega_hora_corte,
            sabados=ajuste.entrega_sabados, sin_entrega=set(ajuste.dia_sin_entrega_ids.mapped('fecha'))))
        return f"{texto} {(ajuste.entrega_zona or '').strip()}".strip()

    def _contra_entrega_encendido(self):
        """¿Hay un pago contra entrega encendido y una entrega a domicilio que lo acepte?"""
        self.ensure_one()
        propio = [('website_id', 'in', (False, self.id))]
        return bool(self.env['payment.provider'].sudo().search_count(
            [('dcasa_contra_entrega', '=', True), ('state', '=', 'enabled'), ('is_published', '=', True),
             ('company_id', '=', self.company_id.id), *propio], limit=1)
            and self.env['delivery.carrier'].sudo().search_count(
                [('dcasa_por_cotizar', '=', True), ('allow_cash_on_delivery', '=', True),
                 ('is_published', '=', True), ('company_id', 'in', (False, self.company_id.id)), *propio], limit=1))


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _entrega_estimada(self, website, variante=None):
        """La fecha de este producto (o de una de sus tallas): solo si se entrega y no está agotado."""
        self.ensure_one()
        if self.type == 'service' or self._dcasa_disponibilidad(variante) == 'agotado':
            return ''
        return website._entrega_estimada()

    def _paga_al_recibir(self, website, precio, total=None):
        """¿Este producto, comprado solo, se puede pagar completo al recibirlo? Mira lo mismo que la pantalla de pago:
        que ese pago esté encendido, que no rija «Pagar al recibir solo con abono» (con él nadie pide sin pagar nada, en
        ningún lugar), el monto máximo (contra ``total``, con impuesto) y la tabla del abono por precio (contra
        ``precio``, sin impuesto)."""
        self.ensure_one()
        if (not website._impulso_on('paga_al_recibir') or self.type == 'service' or not precio
                or not website._contra_entrega_encendido() or self.env['sale.order']._dcasa_abono_es_exigido()):
            return False
        tope = tope_de_contra_entrega(self.env)
        if tope and (total or precio) > tope:
            return False
        abono = self.env['dcasa.abono.reglas'].sudo()._vigentes()
        return not (abono['activo'] and calculo.abono_del_precio(
            calculo.normalizar(abono['rangos']), calculo.a_centavos(precio)))

    def _get_additionnal_combination_info(self, product_or_template, quantity, uom, date, website):
        """La ficha guardada en el borde puede ser de ayer: la fecha llega con la medida elegida, siempre al día."""
        info = super()._get_additionnal_combination_info(product_or_template, quantity, uom, date, website)
        if website and self.env.context.get('website_sale_stock_get_quantity'):
            plantilla = (product_or_template.product_tmpl_id if product_or_template.is_product_variant
                         else product_or_template)
            variante = product_or_template if product_or_template.is_product_variant else None
            info['entrega_estimada'] = plantilla._entrega_estimada(website, variante)
            info['paga_al_recibir'] = website._impulso_on('paga_al_recibir') and plantilla._paga_al_recibir(
                website, *plantilla._ficha_importes(product_or_template))
        return info
