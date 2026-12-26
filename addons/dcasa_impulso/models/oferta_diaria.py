"""Oferta del día: una rebaja REAL que dura hasta las 11:59 p. m. de Panamá y rota cada día.

Cómo es de verdad (no es un adorno):

* Cada día se escribe, en las tarifas que el sitio ofrece, una regla de precio (``product.pricelist.item``) con el %
  que decidió la dueña, desde las 00:00 hasta las 23:59:59 de HOY en Panamá. El carrito, la ficha, el pago y las
  cotizaciones cobran ese precio; el tachado y el «-%» salen del mismo cálculo de Odoo (lista contra tarifa).
* La cuenta regresiva cuenta hasta ese mismo instante: no hay un reloj que se reinicie.
* Al día siguiente la regla ya venció: el precio vuelve solo, y el siguiente producto de la lista entra por turno.
  Un cron cada hora deja las reglas al día (si el servidor estuvo apagado a la medianoche, se arregla en la hora
  siguiente) y el último paso antes de cobrar vuelve a calcular el carrito de quien tenía la oferta de ayer.
* Apagada de fábrica: la enciende la dueña (Sitio web › Configuración › Tienda de impulso › Urgencia).
* Un producto que ya tiene otra rebaja vigente (campaña o un precio propio de la tarifa) se salta: nunca se suman dos.
"""
import logging
from datetime import timedelta

import pytz

from odoo import api, fields, models
from odoo.addons.website_dcasa.models.campana import limites_utc
from odoo.exceptions import UserError
from odoo.tools import float_compare

_logger = logging.getLogger(__name__)

ZONA = pytz.timezone('America/Panama')
# Las reglas de días pasados se quedan este tiempo (una cotización de ayer conserva su precio) y luego se borran.
DIAS_DE_RESPALDO = 3
# Una regla que venció hace menos de esto: las páginas guardadas en el borde todavía pueden mostrar su precio.
RECIEN_VENCIDA = timedelta(hours=2)


def hoy_en_panama(ahora=None):
    return pytz.utc.localize(ahora or fields.Datetime.now()).astimezone(ZONA).date()


class ProductPricelistItem(models.Model):
    _inherit = 'product.pricelist.item'

    dcasa_impulso_diaria = fields.Boolean(
        'Regla de la oferta del día', readonly=True, copy=False, index=True,
        help='La crea y la borra la oferta del día (Sitio web › Configuración › Tienda de impulso). No se edita a '
            'mano.')
    dcasa_impulso_id = fields.Many2one('dcasa.impulso', 'Tienda de impulso', readonly=True, copy=False,
                                       ondelete='cascade', index=True)

    def write(self, vals):
        if not self.env.su and any(r.dcasa_impulso_diaria for r in self):
            raise UserError(self.env._('Esta regla la maneja la oferta del día: cambia sus ajustes en Sitio web › '
                                       'Configuración › Tienda de impulso.'))
        return super().write(vals)

    def unlink(self):
        if not self.env.su and any(r.dcasa_impulso_diaria for r in self):
            raise UserError(self.env._('Esta regla la maneja la oferta del día: se quita apagándola en Sitio web › '
                                       'Configuración › Tienda de impulso.'))
        return super().unlink()


class DcasaImpulsoOfertaDiaria(models.Model):
    _inherit = 'dcasa.impulso'

    def _oferta_diaria_candidatos(self):
        """Los productos de la lista que pueden entrar hoy, en orden estable."""
        self.ensure_one()
        return self.oferta_diaria_producto_ids.sudo().filtered(
            lambda p: p.active and p.sale_ok and p.is_published and p.type != 'combo').sorted('id')

    def _oferta_diaria_otra_rebaja(self, tarifas, producto, momento):
        """¿El producto ya tiene otra rebaja vigente en alguna de las tarifas (campaña o precio propio)?"""
        Regla = self.env['product.pricelist.item'].sudo()
        return bool(Regla.search_count([
            ('pricelist_id', 'in', tarifas.ids), ('dcasa_impulso_diaria', '=', False), ('min_quantity', '<=', 1),
            '|', ('date_start', '=', False), ('date_start', '<=', momento),
            '|', ('date_end', '=', False), ('date_end', '>=', momento),
            '|', ('product_tmpl_id', '=', producto.id), ('product_id', 'in', producto.product_variant_ids.ids)],
            limit=1))

    def _oferta_diaria_de_hoy(self, ahora=None):
        """Los productos que tienen la oferta HOY (turnos: el día de hoy decide por dónde empieza la lista)."""
        self.ensure_one()
        ahora = ahora or fields.Datetime.now()
        candidatos = self._oferta_diaria_candidatos()
        if not candidatos or not (self.activo and self.usar_oferta_diaria):
            return self.env['product.template']
        tarifas = self.env['product.template']._dcasa_campana_tarifas(self.website_id)
        quiero = min(self.oferta_diaria_cuantas, len(candidatos))
        inicio = (hoy_en_panama(ahora).toordinal() * quiero) % len(candidatos)
        elegidos = self.env['product.template']
        for paso in range(len(candidatos)):
            producto = candidatos[(inicio + paso) % len(candidatos)]
            if self._oferta_diaria_otra_rebaja(tarifas, producto, ahora):
                continue
            elegidos |= producto
            if len(elegidos) >= quiero:
                break
        return elegidos

    def _oferta_diaria_fin(self, ahora=None):
        """El instante en que termina la oferta de hoy (23:59:59 de Panamá), en UTC sin zona."""
        return limites_utc(hoy_en_panama(ahora), hoy_en_panama(ahora))[1]

    def _oferta_diaria_sincronizar(self, ahora=None):
        """Deja las reglas de la oferta del día iguales a lo que toca hoy, tocando solo lo que cambió. Devuelve las
        plantillas cuyo precio pudo cambiar (para poner al día los carritos)."""
        Regla = self.env['product.pricelist.item'].sudo().with_context(active_test=False)
        ahora = ahora or fields.Datetime.now()
        tocadas = set()
        for registro in self.sudo():
            existentes = Regla.search([('dcasa_impulso_diaria', '=', True), ('dcasa_impulso_id', '=', registro.id)])
            deseadas = {}
            if self.env['res.groups']._is_feature_enabled('product.group_product_pricelist'):
                desde, hasta = limites_utc(hoy_en_panama(ahora), hoy_en_panama(ahora))
                tarifas = self.env['product.template']._dcasa_campana_tarifas(registro.website_id)
                for producto in registro._oferta_diaria_de_hoy(ahora):
                    for tarifa in tarifas:
                        if tarifa.currency_id != registro.website_id.company_id.currency_id:
                            continue
                        deseadas[(tarifa.id, producto.id)] = {
                            'pricelist_id': tarifa.id, 'applied_on': '1_product', 'product_tmpl_id': producto.id,
                            'compute_price': 'percentage', 'percent_price': registro.oferta_diaria_pct,
                            'date_start': desde, 'date_end': hasta, 'min_quantity': 0,
                            'dcasa_impulso_diaria': True, 'dcasa_impulso_id': registro.id}
            sobran = Regla
            for regla in existentes:
                clave = (regla.pricelist_id.id, regla.product_tmpl_id.id)
                querida = deseadas.get(clave)
                if querida and regla.date_end == querida['date_end'] \
                        and not float_compare(regla.percent_price, querida['percent_price'], precision_digits=2):
                    deseadas.pop(clave)
                elif regla.date_end and regla.date_end >= ahora - timedelta(days=DIAS_DE_RESPALDO) \
                        and regla.date_end < ahora and not querida:
                    continue   # de ayer o antier: se queda un rato por las cotizaciones de ese día
                else:
                    sobran |= regla
                    tocadas.add(regla.product_tmpl_id.id)
            if sobran:
                sobran.unlink()
            for valores in deseadas.values():
                Regla.create(valores)
                tocadas.add(valores['product_tmpl_id'])
            registro._oferta_diaria_paginas_al_dia(existentes.exists(), deseadas.values(), ahora)
        if tocadas:
            self._oferta_diaria_carritos_al_dia(tocadas)
        return tocadas

    def _oferta_diaria_paginas_al_dia(self, reglas, nuevas, ahora):
        """Las páginas guardadas en el borde no pueden mostrar el precio de ayer: la tarea corre justo al vencer la
        oferta (no hasta una hora después) y, si una acaba de vencer, avisa aunque hoy no entre otro producto."""
        tarea = self.env.ref('dcasa_impulso.cron_oferta_diaria', raise_if_not_found=False)
        for fin in {valores['date_end'] for valores in nuevas} if tarea else ():
            tarea.sudo()._trigger(at=fin + timedelta(seconds=1))
        if any(regla.date_end and ahora - RECIEN_VENCIDA <= regla.date_end < ahora for regla in reglas):
            self._avisar_borde()

    def _oferta_diaria_apagar(self):
        """Fuera todas las reglas de este ajuste (al apagarlo o borrarlo)."""
        Regla = self.env['product.pricelist.item'].sudo().with_context(active_test=False)
        reglas = Regla.search([('dcasa_impulso_diaria', '=', True), ('dcasa_impulso_id', 'in', self.ids)])
        tocadas = set(reglas.product_tmpl_id.ids)
        reglas.unlink()
        if tocadas:
            self._oferta_diaria_carritos_al_dia(tocadas)

    @api.model
    def _oferta_diaria_carritos_al_dia(self, plantillas):
        """Vuelve a calcular el precio de esos productos en los carritos de la tienda (borrador): quien tenía la oferta
        de
        ayer ya no la conserva. Lo mismo que hace la campaña en sus bordes."""
        Orden = self.env['sale.order'].sudo()
        ordenes = Orden.search([('state', '=', 'draft'), ('website_id', '!=', False),
                                ('order_line.product_id.product_tmpl_id', 'in', list(plantillas))])
        if ordenes and hasattr(ordenes, '_dcasa_campana_al_dia'):
            ordenes._dcasa_campana_al_dia(plantillas)

    @api.model
    def _cron_oferta_diaria(self):
        """Cada hora: las reglas de hoy existen (y las de ayer se retiran cuando toca)."""
        for registro in self.sudo().search([]):
            if registro.usar_oferta_diaria and registro.activo:
                registro._oferta_diaria_sincronizar()
            else:
                registro._oferta_diaria_apagar()
