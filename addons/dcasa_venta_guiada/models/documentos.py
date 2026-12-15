"""Los botones «Cobrar» y el aviso «Qué sigue» del pedido y de la factura.

«Qué sigue» dice en una frase el próximo paso de ESE documento (y por qué todavía no se puede avanzar). Solo lee.
"""
from odoo import api, fields, models
from odoo.addons.dcasa_base.models.cobros import monto_tienda
from odoo.addons.dcasa_pedidos.models.reembolso import TOLERANCIA


def _accion_cobrar(env, **contexto):
    return {'type': 'ir.actions.act_window', 'name': env._('Cobrar'), 'res_model': 'dcasa.cobro.rapido',
            'view_mode': 'form', 'target': 'new', 'context': contexto}


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_siguiente_paso = fields.Char('Qué sigue', compute='_compute_dcasa_siguiente_paso')

    @api.depends('state', 'partner_id', 'order_line', 'invoice_status', 'invoice_ids.state', 'dcasa_por_cobrar')
    @api.depends_context('uid')
    def _compute_dcasa_siguiente_paso(self):
        puede = self.env.user._dcasa_puede_cobrar()
        for orden in self:
            orden.dcasa_siguiente_paso = orden._dcasa_paso(puede)

    def _dcasa_paso(self, puede_cobrar):
        self.ensure_one()
        _ = self.env._
        if not self.id:
            return False
        if self.state in ('draft', 'sent'):
            if not self.partner_id:
                return _('Falta el cliente: elígelo para poder confirmar.')
            if not self.order_line.filtered(lambda ln: not ln.display_type):
                return _('Agrega al menos un producto.')
            return _('Cuando el cliente acepte, pulsa «Confirmar».')
        if self.state != 'sale':
            return False
        facturas = self.invoice_ids.filtered(lambda f: f.move_type == 'out_invoice' and f.state != 'cancel')
        if self.invoice_status == 'to invoice' and not facturas:
            return _('Pulsa «Crear factura».')
        if facturas.filtered(lambda f: f.state == 'draft'):
            return _('La factura está en borrador: ábrela y pulsa «Publicar factura».')
        if self.dcasa_por_cobrar > TOLERANCIA:
            return (_('Falta cobrar %s: pulsa «Cobrar».', monto_tienda(self.env, self.dcasa_por_cobrar)) if puede_cobrar
                    else _('Falta cobrar %s: el cobro lo registra Caja.', monto_tienda(self.env,
                        self.dcasa_por_cobrar)))
        return False

    def action_dcasa_cobrar(self):
        self.ensure_one()
        return _accion_cobrar(self.env, default_order_id=self.id)


class AccountMove(models.Model):
    _inherit = 'account.move'

    dcasa_siguiente_paso = fields.Char('Qué sigue', compute='_compute_dcasa_siguiente_paso')

    @api.depends('state', 'move_type', 'payment_state', 'amount_residual', 'partner_id')
    @api.depends_context('uid')
    def _compute_dcasa_siguiente_paso(self):
        puede = self.env.user._dcasa_puede_cobrar()
        _ = self.env._
        for factura in self:
            texto = False
            if factura.move_type == 'out_invoice' and factura.id:
                if factura.state == 'draft':
                    texto = (_('Falta el cliente: elígelo para poder publicar.') if not factura.partner_id
                             else _('Pulsa «Publicar factura»: queda lista para cobrar y ya no se edita.'))
                elif factura.state == 'posted' and factura.payment_state in ('not_paid', 'partial') \
                        and factura.amount_residual > TOLERANCIA:
                    texto = (_('Falta cobrar %s: pulsa «Cobrar».', monto_tienda(self.env,
                        factura.amount_residual)) if puede
                             else _('Falta cobrar %s: el cobro lo registra Caja.', monto_tienda(self.env,
                                 factura.amount_residual)))
            factura.dcasa_siguiente_paso = texto

    def action_dcasa_cobrar(self):
        self.ensure_one()
        return _accion_cobrar(self.env, default_move_id=self.id)
