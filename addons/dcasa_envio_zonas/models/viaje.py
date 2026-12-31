"""Los pedidos de la ciudad se juntan para un viaje (propuesta aprobada por el dueño, 2026-12-23).

* Los lugares marcados «Sale por viaje» en las tarifas del reparto propio esperan a que haya varios paquetes (8 de
  fábrica). **Envíos › Viaje a la ciudad** dice cuántos hay listos y cuáles esperan.
* Si pasa el plazo (24 horas desde que se confirmó el pedido) y no se juntaron, se le avisa a Gerencia. **Nada cambia de
  manos solo**: una persona de Gerencia toca «Pasar a la mensajería».
* Un pedido con saldo no pasa: con la mensajería se paga completo antes de que salga. El cliente no paga más envío.
"""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_envios.motor.texto import dinero
from odoo.exceptions import AccessError, UserError

_logger = logging.getLogger(__name__)

AVISOS = [('vencido', 'Pasó el plazo')]


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_viaje = fields.Boolean('Espera viaje', readonly=True, copy=False, index='btree_not_null',
                                 help='Al confirmarse, el reparto propio salía por viaje a este lugar.')
    dcasa_viaje_desde = fields.Datetime('Espera viaje desde', readonly=True, copy=False)
    dcasa_viaje_aviso = fields.Selection(AVISOS, 'Aviso del viaje', readonly=True, copy=False)

    dcasa_viaje_junto = fields.Boolean('Se avisó que ya hay viaje', readonly=True, copy=False)

    def _action_confirm(self):
        resultado = super()._action_confirm()
        for orden in self.sudo().filtered(lambda o: o._dcasa_zona_sitio()._dcasa_zonas_rige()):
            if orden.carrier_id.dcasa_por_cotizar and orden._dcasa_zona_tarifa(orden.carrier_id).viaje:
                orden.write({'dcasa_viaje': True, 'dcasa_viaje_desde': fields.Datetime.now(),
                             'dcasa_viaje_aviso': False, 'dcasa_viaje_junto': False})
        return resultado

    def _dcasa_salidas_pendientes(self):
        """Las salidas al cliente que todavía no están en manos de nadie."""
        return self.sudo().picking_ids.filtered(
            lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel')
            and not p.dcasa_transportista_id and not p._dcasa_la_lleva_un_chofer())

    def _dcasa_viaje_se_paso(self):
        self.ensure_one()
        horas = self._dcasa_zona_sitio().dcasa_zonas_viaje_horas
        return bool(horas and self.dcasa_viaje_desde
                    and self.dcasa_viaje_desde <= fields.Datetime.now() - timedelta(hours=horas))

    def _dcasa_motivo_no_pasar(self):
        """``''`` si este pedido del reparto propio puede pasar a la mensajería; si no, por qué no."""
        self.ensure_one()
        orden = self.sudo()
        if orden.state != 'sale' or not orden.carrier_id.dcasa_por_cotizar:
            return self.env._('No es un pedido confirmado del reparto propio.')
        if not orden._dcasa_zona_sitio()._dcasa_zonas_rige():
            return self.env._('El envío por provincia está apagado.')
        salidas = orden.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state != 'cancel')
        if not salidas or salidas != orden._dcasa_salidas_pendientes():
            return self.env._('Ya salió o ya lo tiene alguien.')
        if not self.env['dcasa.envio.zona.tarifa']._buscar(
                'mensajeria', orden._dcasa_zona_sitio().dcasa_zonas_origen, *self._dcasa_zona_lugar_plano()):
            return self.env._('%s no llega a ese lugar.', orden._dcasa_zona_sitio()._dcasa_zonas_empresa())
        if orden._dcasa_por_cobrar() > 0:
            return self.env._('Primero el cliente paga lo que falta: %s.', dinero(orden._dcasa_por_cobrar()))
        return ''

    def _dcasa_zona_lugar_plano(self):
        provincia, lugares = self._dcasa_zona_destino()
        return (provincia, *lugares)

    def _dcasa_pasar_a_mensajeria(self):
        """Gerencia pasa este pedido del reparto propio a la mensajería. El precio no cambia. Sigue «por aprobar» en
        Envíos por mensajería."""
        self.ensure_one()
        usuario = self.env.user
        if not (usuario.has_group('dcasa_base.group_gerencia') or usuario.has_group('base.group_system')):
            raise AccessError(self.env._('Solo Gerencia pasa un pedido a la mensajería.'))
        self.check_access('write')
        self._dcasa_bloquear()
        if motivo := self._dcasa_motivo_no_pasar():
            raise UserError(f'{self.name}: {motivo}')
        orden = self.sudo()
        carrier = self.env['delivery.carrier'].sudo().search(
            [('dcasa_zona_mensajeria', '=', True), ('dcasa_zona_agencia', '=', False)], limit=1)
        if not carrier:
            raise UserError(self.env._('Falta el método de entrega de la mensajería.'))
        salidas = orden._dcasa_salidas_pendientes()
        for entrega in self.env['dcasa.chofer.entrega'].sudo().search([
                ('picking_id', 'in', salidas.ids), ('estado', 'in', ('pendiente', 'disponible'))]):
            entrega._transicion('cancelada', entrega.estado, tipo='cancela', origen='sistema',
                                nota=self.env._('Pasó a la empresa de mensajería.'))
        orden.write({'carrier_id': carrier.id, 'dcasa_viaje': False})
        salidas.carrier_id = carrier
        # Ya está pagado completo: no es contra entrega ni espera que nadie lo confirme.
        if orden.dcasa_contra_entrega:
            orden._dcasa_ce_escribir(dcasa_contra_entrega=False, dcasa_contra_entrega_por_confirmar=False)
        self.message_post(body=self.env._('%(quien)s lo pasó del reparto propio a %(empresa)s. El precio no cambia.',
                                          quien=usuario.name, empresa=orden._dcasa_quien_lo_lleva()),
                          subtype_xmlid='mail.mt_note')

    @api.model
    def _dcasa_esperan_viaje(self, sitio=None):
        """Los pedidos que esperan un viaje, del que más lleva al que menos."""
        dominio = [('dcasa_viaje', '=', True), ('state', '=', 'sale'), ('carrier_id.dcasa_por_cotizar', '=', True)]
        if sitio:
            dominio += ['|', ('website_id', '=', sitio.id), ('dcasa_zona_del_chat', '=', True)]
        return self.sudo().search(dominio, order='dcasa_viaje_desde, id').filtered(
            lambda o: o._dcasa_salidas_pendientes())

    @api.model
    def _dcasa_cron_viaje(self):
        """Cada hora: avisa a Gerencia que ya se juntó un viaje o que un pedido pasó su plazo. Una vez cada cosa."""
        for sitio in self.env['website'].sudo().search([('dcasa_zonas_activo', '=', True)]):
            esperan = self._dcasa_esperan_viaje(sitio)
            listas = self.env['dcasa.chofer.entrega']._salidas_listas() & esperan._dcasa_salidas_pendientes()
            if len(listas) >= sitio.dcasa_zonas_viaje_minimo:
                pedidos = listas.sale_id
                if not any(pedidos.mapped('dcasa_viaje_junto')):
                    pedidos[:1]._dcasa_avisar_viaje(self.env._('Ya hay %s paquetes para el viaje a la ciudad',
                                                               len(listas)))
                pedidos.dcasa_viaje_junto = True
                continue
            esperan.dcasa_viaje_junto = False       # salió el viaje (o bajó la cuenta): el próximo se vuelve a avisar
            for orden in esperan.filtered(lambda o: o.dcasa_viaje_aviso != 'vencido' and o._dcasa_viaje_se_paso()):
                orden._dcasa_avisar_viaje(self.env._('%s no juntó viaje a tiempo: decide si va por %s', orden.name,
                                                     sitio._dcasa_zonas_empresa()))
                orden.dcasa_viaje_aviso = 'vencido'

    def _dcasa_avisar_viaje(self, texto, nota=None):
        usuario = self.env['res.users'].sudo().search([
            ('share', '=', False), ('all_group_ids', 'in', self.env.ref('dcasa_base.group_gerencia').ids)], limit=1)
        if not usuario:
            _logger.warning('Viaje a la ciudad: nadie de Gerencia a quien avisarle. %s', texto)
            return
        self.activity_schedule('mail.mail_activity_data_todo', user_id=usuario.id, summary=texto,
                               note=self.env._('Míralo en Envíos › Viaje a la ciudad.') if nota is None else nota)


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _dcasa_la_lleva_un_chofer(self):
        """¿Un chofer ya la tomó? (Estar en la lista para que alguien la tome no cuenta.)"""
        self.ensure_one()
        return bool(self.env['dcasa.chofer.entrega'].sudo().search_count([
            ('picking_id', '=', self.id), ('estado', 'not in', ('pendiente', 'disponible', 'cancelada'))], limit=1))


class EnvioViaje(models.TransientModel):
    _name = 'dcasa.envio.viaje'
    _description = 'Viaje a la ciudad'

    resumen = fields.Char(readonly=True)
    linea_ids = fields.One2many('dcasa.envio.viaje.linea', 'viaje_id', 'Los que esperan', readonly=True)

    def _compute_display_name(self):
        self.display_name = self.env._('Viaje a la ciudad')

    @api.model
    def default_get(self, fields_list):
        valores = super().default_get(fields_list)
        self.env['sale.order'].check_access('read')
        listas = self.env['dcasa.chofer.entrega']._salidas_listas()
        lineas, cuantos = [], 0
        esperan = self.env['sale.order']._dcasa_esperan_viaje()
        for orden in esperan:
            salidas = orden._dcasa_salidas_pendientes()
            paquetes = len(salidas & listas)
            cuantos += paquetes
            lineas.append(fields.Command.create({
                'order_id': orden.id, 'desde': orden.dcasa_viaje_desde, 'paquetes': paquetes or len(salidas),
                'listo': bool(paquetes), 'se_paso': orden._dcasa_viaje_se_paso(),
                'falta': orden._dcasa_por_cobrar(), 'motivo': orden._dcasa_motivo_no_pasar()}))
        minimo = max((esperan.website_id or self.env['website'].sudo().search([], limit=1)).mapped(
            'dcasa_zonas_viaje_minimo') or [1])
        faltan = minimo - cuantos
        resumen = self.env._('Hay %s paquetes listos: ya sale un viaje.', cuantos) if faltan <= 0 else self.env._(
            'Hay %(hay)s de %(minimo)s paquetes listos: faltan %(faltan)s para el viaje.', hay=cuantos, minimo=minimo,
            faltan=faltan)
        valores.update({c: v for c, v in (('resumen', resumen), ('linea_ids', lineas)) if c in fields_list})
        return valores


class EnvioViajeLinea(models.TransientModel):
    _name = 'dcasa.envio.viaje.linea'
    _description = 'Un pedido que espera viaje'

    viaje_id = fields.Many2one('dcasa.envio.viaje', required=True, ondelete='cascade')
    order_id = fields.Many2one('sale.order', 'Pedido', required=True, readonly=True, ondelete='cascade')
    partner_id = fields.Many2one(related='order_id.partner_id', string='Cliente')
    currency_id = fields.Many2one(related='order_id.currency_id')
    desde = fields.Datetime('Espera desde', readonly=True)
    paquetes = fields.Integer('Paquetes', readonly=True)
    listo = fields.Boolean('Listo para salir', readonly=True, help='Armado y pagado, o con su abono ya confirmado.')
    se_paso = fields.Boolean('Pasó el plazo', readonly=True)
    falta = fields.Monetary('Falta por cobrar', readonly=True)
    motivo = fields.Char('Para pasarlo a la mensajería', readonly=True)

    def action_enlace(self):
        """El enlace para que el cliente pague lo que falta (el de Odoo, con el monto ya puesto)."""
        self.ensure_one()
        self.order_id.check_access('write')
        accion = self.env['ir.actions.act_window']._for_xml_id('sale.action_sale_order_generate_link')
        return dict(accion, context={'active_model': 'sale.order', 'active_id': self.order_id.id})

    def action_pasar(self):
        """Gerencia pasa este pedido a la mensajería. El servidor revisa todo otra vez."""
        self.ensure_one()
        self.order_id._dcasa_pasar_a_mensajeria()
        return self.env['ir.actions.act_window']._for_xml_id('dcasa_envio_zonas.accion_viaje')
