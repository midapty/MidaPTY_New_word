"""Cada envío, un solo responsable (pedido del dueño, 2026-12-23: «si lo hace Servientrega que lo hagan ellos, o si lo
hacemos nosotros que lo hagamos nosotros», y que no se traspapele un envío sin autorizar).

* Quién lo lleva lo dice el método de entrega del pedido. Lo de la mensajería no se le ofrece a un chofer
  (``dcasa_choferes.por_mensajeria``) y aquí no se aprueba lo que ya tiene un chofer.
* Nada sale por la mensajería sin que Gerencia lo apruebe: queda quién y cuándo. Sin eso no entra al archivo de guías,
  no se le escribe una guía y la salida no se valida.
* Aprobado, el método de entrega no cambia hasta que Gerencia quite la aprobación.
"""
from odoo import api, fields, models
from odoo.addons.dcasa_envios.motor.texto import dinero
from odoo.addons.website_dcasa.models.transportista import _tomar_filas
from odoo.exceptions import AccessError, UserError

PERMISO = 'dcasa_envio_zonas_aprobar'
APROBAR = object()      # por RPC el contexto es JSON: este objeto nunca llega
PROTEGIDOS = {'dcasa_guia_aprobada_por', 'dcasa_guia_aprobada_el', 'dcasa_guia_archivo'}


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    dcasa_lo_lleva = fields.Char('Quién lo lleva', compute='_compute_dcasa_lo_lleva')
    dcasa_guia_aprobada_por = fields.Many2one('res.users', 'Aprobó la mensajería', readonly=True, copy=False)
    dcasa_guia_aprobada_el = fields.Datetime('Aprobada el', readonly=True, copy=False)
    dcasa_guia_archivo = fields.Datetime('Salió en el archivo de guías', readonly=True, copy=False)

    @api.depends('carrier_id', 'sale_id.carrier_id')
    def _compute_dcasa_lo_lleva(self):
        for entrega in self:
            entrega.dcasa_lo_lleva = entrega.sale_id._dcasa_quien_lo_lleva()

    def _dcasa_es_de_mensajeria(self):
        self.ensure_one()
        return self.picking_type_code == 'outgoing' and any(
            (self.carrier_id | self.sale_id.carrier_id).mapped('dcasa_zona_mensajeria'))

    def _dcasa_mensajeria_motivo(self):
        """``''`` si esta entrega puede salir por la mensajería; si no, por qué no."""
        self.ensure_one()
        orden = self.sale_id
        if self.picking_type_code != 'outgoing' or self.state in ('cancel', 'done') or orden.state != 'sale':
            return self.env._('No es una entrega pendiente de un pedido confirmado.')
        if not orden.carrier_id.dcasa_zona_mensajeria:
            return self.env._('El pedido no va con la empresa de mensajería.')
        if self.carrier_id and self.carrier_id != orden.carrier_id:
            return self.env._('La salida dice otro método de entrega que el pedido.')
        if self.dcasa_transportista_id and self.dcasa_transportista_id.tipo != 'empresa':
            return self.env._('Ya está asignada a %s.', self.dcasa_transportista_id.name)
        if self._dcasa_la_tiene_un_chofer():
            return self.env._('Ya la tiene un chofer.')
        return self._dcasa_falta_cobrar()

    def _dcasa_falta_cobrar(self):
        """``''`` si por el dinero puede salir con la mensajería: pagado completo o, con el recaudo encendido, contra
        entrega a domicilio."""
        self.ensure_one()
        orden = self.sale_id
        if orden._dcasa_por_cobrar() <= 0:
            return ''
        if orden.dcasa_contra_entrega:
            if orden._dcasa_zona_sitio().dcasa_zonas_recaudo and not orden.carrier_id.dcasa_zona_agencia:
                return ''
            if not orden.dcasa_abono_recibido_el:
                return self.env._('Es contra entrega y el recaudo de la mensajería está apagado.')
        return self.env._('Todavía falta cobrar %s: con la mensajería se paga completo antes de que salga.',
                          dinero(orden._dcasa_por_cobrar()))

    def _dcasa_la_tiene_un_chofer(self):
        if 'dcasa.chofer.entrega' not in self.env:
            return False
        return bool(self.env['dcasa.chofer.entrega'].sudo().search_count([
            ('picking_id', '=', self.id), ('estado', 'not in', ('pendiente', 'cancelada'))], limit=1))

    def _dcasa_exigir_gerencia(self):
        usuario = self.env.user
        if not (usuario.has_group('dcasa_base.group_gerencia') or usuario.has_group('base.group_system')):
            raise AccessError(self.env._('Solo Gerencia aprueba los envíos por la mensajería.'))
        self.check_access('write')

    def action_dcasa_aprobar_guia(self):
        """Gerencia autoriza que estas entregas salgan por la mensajería. Una que no puede y no se aprueba ninguna."""
        self._dcasa_exigir_gerencia()
        _tomar_filas(self.sudo())
        nuevas = self.filtered(lambda p: not p.dcasa_guia_aprobada_el)
        problemas = [f'{p.origin or p.name}: {motivo}' for p in nuevas
                     if (motivo := p.sudo()._dcasa_mensajeria_motivo())]
        if problemas:
            raise UserError('\n'.join(problemas))
        nuevas.with_context(**{PERMISO: APROBAR}).write(
            {'dcasa_guia_aprobada_por': self.env.user.id, 'dcasa_guia_aprobada_el': fields.Datetime.now()})
        for entrega in nuevas:
            entrega.message_post(body=self.env._('%(quien)s aprobó que lo lleve %(empresa)s.', quien=self.env.user.name,
                                                 empresa=entrega.dcasa_lo_lleva), subtype_xmlid='mail.mt_note')
        return True

    def action_dcasa_quitar_aprobacion(self):
        """Gerencia retira la autorización (para cambiar quién lo lleva o repetir un archivo que no sirvió)."""
        self._dcasa_exigir_gerencia()
        _tomar_filas(self.sudo())
        for entrega in self.filtered('dcasa_guia_aprobada_el'):
            if entrega.dcasa_guia or entrega.state == 'done':
                raise UserError(self.env._('%s ya tiene guía o ya salió: anula primero la guía en el panel de la '
                                           'empresa y bórrala de la entrega.', entrega.origin or entrega.name))
            salio = entrega.dcasa_guia_archivo
            entrega.with_context(**{PERMISO: APROBAR}).write(dict.fromkeys(PROTEGIDOS, False))
            entrega.message_post(body=self.env._('%s quitó la aprobación de la mensajería.', self.env.user.name) + (
                ' ' + self.env._('Ya había salido en un archivo: revisa en el panel que no quede una guía hecha.')
                if salio else ''), subtype_xmlid='mail.mt_note')
        return True

    @api.model_create_multi
    def create(self, vals_list):
        if any(PROTEGIDOS & set(vals) for vals in vals_list):
            raise UserError(self.env._('La aprobación de la mensajería se da con su botón.'))
        return super().create(vals_list)

    def write(self, vals):
        if PROTEGIDOS & set(vals) and self.env.context.get(PERMISO) is not APROBAR:
            raise UserError(self.env._('La aprobación de la mensajería se da con su botón.'))
        if 'carrier_id' in vals:
            self._dcasa_exigir_sin_aprobar(vals['carrier_id'])
        if vals.get('dcasa_guia'):
            for entrega in self:
                if entrega._dcasa_es_de_mensajeria() and not entrega.dcasa_guia_aprobada_el:
                    raise UserError(self.env._('%s no está aprobada para la mensajería: Gerencia la aprueba antes de '
                                               'ponerle guía.', entrega.origin or entrega.name))
        if vals.get('dcasa_transportista_id'):
            quien = self.env['dcasa.transportista'].browse(vals['dcasa_transportista_id'])
            if quien.tipo != 'empresa' and any(entrega._dcasa_es_de_mensajeria() for entrega in self):
                raise UserError(self.env._('Lo lleva la empresa de mensajería: no se le asigna a %s.', quien.name))
        return super().write(vals)

    def _dcasa_exigir_sin_aprobar(self, carrier_id):
        for entrega in self:
            if entrega.dcasa_guia_aprobada_el and entrega.state != 'cancel' \
                    and carrier_id not in (entrega.carrier_id.id, entrega.sale_id.carrier_id.id):
                raise UserError(self.env._('%s ya está aprobada para la mensajería: Gerencia quita la aprobación antes '
                                           'de cambiar quién la lleva.', entrega.origin or entrega.name))

    def _action_done(self):
        for entrega in self:
            if entrega._dcasa_es_de_mensajeria() and (motivo := entrega.sudo()._dcasa_falta_cobrar()):
                raise UserError(f'{entrega.origin or entrega.name}: {motivo}')
            if entrega._dcasa_es_de_mensajeria() and not entrega.dcasa_guia_aprobada_el:
                raise UserError(self.env._('%s va por la mensajería y Gerencia no la ha aprobado: no puede salir.',
                                           entrega.origin or entrega.name))
        return super()._action_done()


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_lo_lleva = fields.Char('Quién lo lleva', compute='_compute_dcasa_lo_lleva')

    @api.depends('carrier_id')
    def _compute_dcasa_lo_lleva(self):
        for orden in self:
            orden.dcasa_lo_lleva = orden._dcasa_quien_lo_lleva()

    def _dcasa_quien_lo_lleva(self):
        """El único responsable del envío: la mensajería, el reparto de la tienda o nadie (retiro, sin método)."""
        carrier = self.sudo().carrier_id
        if carrier.dcasa_zona_mensajeria:
            return self._dcasa_zona_nombre(carrier)
        return self.env._('Nuestro reparto') if carrier.dcasa_por_cotizar else ''

    def write(self, vals):
        if 'carrier_id' in vals:
            for orden in self:
                if orden.carrier_id.id != vals['carrier_id']:
                    orden.sudo().picking_ids._dcasa_exigir_sin_aprobar(vals['carrier_id'])
        return super().write(vals)
