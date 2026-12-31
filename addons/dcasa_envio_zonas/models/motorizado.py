"""Lo que se le debe a cada motorizado, por paquete (propuesta aprobada por el dueño, 2026-12-23).

* Un monto por paquete **entregado**, según el lugar (en la tarifa del reparto propio), y otro si **fue y no pudo
  entregar** (en los ajustes). Sin montos, no se lleva la cuenta. El monto se guarda en el momento: cambiar el ajuste no
  cambia lo ya hecho.
* El libro no se edita ni se borra. Deshacer un «Entregado» agrega un renglón contrario.
* Es una cuenta INTERNA: no hace facturas ni pagos. «Marcar pagado» solo anota quién y cuándo. Si el cliente pagó el
  envío aparte y la contadora puso la cuenta de los envíos por pagar, eso se paga por «Envíos por pagar», no por aquí.
"""
import logging

from odoo import api, fields, models
from odoo.addons.dcasa_envios.models.por_pagar import puede_pagar
from odoo.exceptions import AccessError, ConcurrencyError, UserError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

_logger = logging.getLogger(__name__)

PERMISO = 'dcasa_envio_zonas_libro_motorizado'
ESCRIBIR = object()     # por RPC el contexto es JSON: este objeto nunca llega
TIPOS = [('entregado', 'Entregado'), ('intento', 'Fue y no pudo entregar'), ('deshecho', 'Se deshizo «Entregado»')]


class EnvioMotorizado(models.Model):
    _name = 'dcasa.envio.motorizado'
    _description = 'Pago a un motorizado por paquete'
    _order = 'id desc'

    entrega_id = fields.Many2one('dcasa.chofer.entrega', 'Entrega', required=True, readonly=True, ondelete='restrict',
                                 index=True)
    chofer_id = fields.Many2one('dcasa.chofer', 'Motorizado', required=True, readonly=True, ondelete='restrict',
                                index=True)
    order_id = fields.Many2one(related='entrega_id.order_id', string='Pedido', store=True)
    company_id = fields.Many2one(related='entrega_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    tipo = fields.Selection(TIPOS, 'Qué pasó', required=True, readonly=True)
    monto = fields.Monetary('Monto', required=True, readonly=True)
    anula_id = fields.Many2one('dcasa.envio.motorizado', 'Deshace', readonly=True, ondelete='restrict')
    pagado_el = fields.Datetime('Pagado el', readonly=True)
    pagado_por = fields.Many2one('res.users', 'Lo marcó pagado', readonly=True)

    _se_deshace_una_vez = models.UniqueIndex('(anula_id) WHERE anula_id IS NOT NULL', 'Eso ya se deshizo.')

    @api.depends('tipo', 'entrega_id')
    def _compute_display_name(self):
        for renglon in self:
            renglon.display_name = f'{renglon.sudo().entrega_id.name}: {dict(TIPOS).get(renglon.tipo, "")}'

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get(PERMISO) is not ESCRIBIR:
            raise UserError(self.env._('El libro de los motorizados lo escribe el sistema.'))
        return super().create(vals_list)

    def write(self, vals):
        if self.env.context.get(PERMISO) is not ESCRIBIR:
            raise UserError(self.env._('El libro de los motorizados no se edita.'))
        return super().write(vals)

    def unlink(self):
        raise UserError(self.env._('El libro de los motorizados no se borra.'))

    def action_marcar_pagado(self):
        """Contabilidad o Gerencia anota que ya se le pagó lo marcado. No mueve dinero."""
        if not puede_pagar(self.env.user):
            raise AccessError(self.env._('Lo marcan pagado Gerencia o contabilidad.'))
        self.check_access('read')
        self.env.cr.execute('SELECT id FROM dcasa_envio_motorizado WHERE id IN %s FOR UPDATE', [tuple(self.ids)])
        self.invalidate_recordset()
        if ya := self.filtered('pagado_el'):
            raise UserError(self.env._('Ya estaba pagado: %s.', ', '.join(ya.mapped('display_name'))))
        entregados = self.filtered(lambda r: r.tipo == 'entregado')
        if por_otro_lado := self.env['dcasa.envio.por.pagar'].sudo().search(
                [('orden_id', 'in', entregados.order_id.ids), ('estado', '=', 'pagado')]):
            raise UserError(self.env._('Ese envío ya se pagó por «Envíos por pagar»: %s.',
                                       ', '.join(por_otro_lado.orden_id.mapped('name'))))
        if any(chofer_total < 0 for _chofer, chofer_total in self.sudo()._read_group(
                [('id', 'in', self.ids)], ['chofer_id'], ['monto:sum'])):
            raise UserError(self.env._('Lo marcado da menos de cero: marca también lo que se le debe.'))
        self.sudo().with_context(**{PERMISO: ESCRIBIR}).write(
            {'pagado_el': fields.Datetime.now(), 'pagado_por': self.env.user.id})
        return True


class EnvioPorPagar(models.Model):
    _inherit = 'dcasa.envio.por.pagar'

    def _pagar(self, chofer=None):
        Libro = self.env['dcasa.envio.motorizado'].sudo()
        ya = Libro.search([('order_id', 'in', self.sudo().orden_id.ids), ('tipo', '=', 'entregado'),
                           ('pagado_el', '!=', False)])
        ya -= Libro.search([('anula_id', 'in', ya.ids)]).anula_id     # lo deshecho ya se le descuenta allá
        if puede_pagar(self.env.user) and ya:
            raise UserError(self.env._('Ese envío ya se le pagó al motorizado en «Pago a los motorizados»: %s.',
                                       ', '.join(ya.order_id.mapped('name'))))
        return super()._pagar(chofer=chofer)


class ChoferEntrega(models.Model):
    _inherit = 'dcasa.chofer.entrega'

    def _transicion(self, a, de, **kw):
        resultado = super()._transicion(a, de, **kw)
        try:
            with self.env.cr.savepoint():
                self.sudo()._dcasa_anotar_motorizado(a, de, kw['tipo'], kw.get('chofer_a') or kw.get('chofer_de'))
        except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
            raise       # se le pagó o se movió a la vez: que Odoo lo repita, o el renglón se pierde
        except Exception:  # noqa: BLE001 - la cuenta es interna: nunca frena una entrega
            _logger.exception('Motorizados: no se pudo anotar el pago de %s.', self.name)
        return resultado

    def _dcasa_anotar_motorizado(self, a, de, tipo, chofer):
        self.ensure_one()
        Libro = self.env['dcasa.envio.motorizado'].with_context(**{PERMISO: ESCRIBIR})
        # «No estuvo» corregido a «entregada» sin otro viaje: fue la misma visita, no se pagan las dos.
        corrige = {'deshace': 'entregado'}.get(tipo) or ('intento' if (de, a) == ('no_estuvo', 'entregada') else '')
        if corrige:
            libro = Libro.search([('entrega_id', '=', self.id)], order='id')
            vivos = libro.filtered(lambda r: r.tipo == corrige) - libro.anula_id
            for renglon in vivos if tipo == 'deshace' else vivos[-1:]:
                Libro.create({'entrega_id': self.id, 'chofer_id': renglon.chofer_id.id, 'tipo': 'deshecho',
                              'monto': -renglon.monto, 'anula_id': renglon.id})
        orden = self.order_id
        sitio = orden._dcasa_zona_sitio()
        if a not in ('entregada', 'no_estuvo', 'devuelta') or not chofer or not sitio._dcasa_zonas_rige():
            return
        monto = orden._dcasa_zona_tarifa(orden.carrier_id).pago if a == 'entregada' else sitio.dcasa_zonas_pago_intento
        if monto > 0 and orden.carrier_id.dcasa_por_cotizar:
            Libro.create({'entrega_id': self.id, 'chofer_id': chofer.id, 'monto': monto,
                          'tipo': 'entregado' if a == 'entregada' else 'intento'})
