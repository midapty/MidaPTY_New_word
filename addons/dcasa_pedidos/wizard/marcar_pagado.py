"""Marcar como pagado: el asistente de cobro de Odoo (``account.payment.register``) con el monto y el diario sugeridos.
Solo Caja y Gerencia (A5). No inventa nada: respeta el primer abono mínimo y no deja saldo a favor."""
from odoo import api, fields, models
from odoo.addons.dcasa_base.models.cobros import exigir_cobro, mensaje_cobro, monto
from odoo.exceptions import UserError

from ..models.reembolso import TOLERANCIA


class MarcarPagado(models.TransientModel):
    _name = 'dcasa.pedido.pagar'
    _inherit = ['dcasa.pedido.asistente']
    _description = 'Marcar un pedido como pagado'

    factura_id = fields.Many2one('account.move', 'Factura', domain="[('id', 'in', facturas_ids)]")
    facturas_ids = fields.Many2many('account.move', compute='_compute_facturas')
    monto = fields.Monetary('Monto que entró', currency_field='currency_id')
    diario_id = fields.Many2one('account.journal', 'Dónde entró el dinero', domain="[('type', 'in', ('bank', 'cash'))]")
    fecha = fields.Date('Fecha', default=fields.Date.context_today, required=True)
    referencia = fields.Char('Referencia o nota del cobro')

    @api.depends('order_id')
    def _compute_facturas(self):
        for a in self:
            a.facturas_ids = a.order_id.sudo()._dcasa_facturas_publicadas().filtered(
                lambda f: f.currency_id.compare_amounts(f.amount_residual, 0) > 0)

    @api.model
    def default_get(self, campos):
        valores = super().default_get(campos)
        orden = self.env['sale.order'].browse(self.env.context.get('default_order_id')).sudo()
        pendientes = orden._dcasa_facturas_publicadas().filtered(lambda f: f.amount_residual > TOLERANCIA)[:1]
        if pendientes:
            valores.setdefault('factura_id', pendientes.id)
            valores.setdefault('monto', pendientes.amount_residual)
        diario = self.env['account.journal'].search([('type', 'in', ('cash', 'bank')),
                                                     ('company_id', '=', orden.company_id.id)], limit=1)
        valores.setdefault('diario_id', diario.id)
        return valores

    @api.onchange('factura_id')
    def _onchange_factura(self):
        if self.factura_id:
            self.monto = self.factura_id.amount_residual

    @api.depends('order_id', 'factura_id', 'monto')
    def _compute_resumen(self):
        super()._compute_resumen()

    def _armar(self):
        _ = self.env._
        o = self.order_id.sudo()
        if not o:
            return '', []
        if not self.env.user._dcasa_puede_cobrar():
            return mensaje_cobro(self.env), []
        if o.state != 'sale':
            return _('El pedido %s no está confirmado: no se marca como pagado.', o.name), []
        chofer = o._dcasa_motivo_efectivo_o_cobro_chofer() or o._dcasa_motivo_dinero_bloqueado()
        if chofer:
            return chofer, []
        facturas = o._dcasa_facturas_publicadas()
        if not facturas:
            return _('El pedido %s no tiene factura publicada: primero crea la factura y publícala, y después '
                     'registra el pago. Así el cobro queda unido a su factura.', o.name), []
        if not any(f.amount_residual > TOLERANCIA for f in facturas):
            pasarelas = ', '.join(sorted(set(o.transaction_ids.filtered(
                lambda t: t.state in ('authorized', 'done')).provider_id.mapped('name'))))
            if pasarelas:
                return _('Ya está pagado por %s: mira el pago en la factura. No hay nada que marcar.', pasarelas), []
            return _('Este pedido ya está pagado: no falta nada por cobrar.'), []
        factura = self.factura_id
        if not factura or factura not in facturas:
            return _('Elige la factura que se paga.'), []
        lineas = [
            (_('Factura:'), _('%(f)s, falta cobrar %(r)s de %(t)s.', f=factura.name, r=monto(factura.amount_residual),
                              t=monto(factura.amount_total))),
            (_('Dinero:'), _('se registra el cobro de %s. Si es menos de lo que falta, queda como abono.',
                            monto(self.monto))),
            (_('Producto:'), _('esto no mueve la entrega.')),
        ]
        return '', lineas

    def action_confirmar(self):
        self.ensure_one()
        exigir_cobro(self.env)
        motivo = self._arrancar()
        self._exigir_sin_bloqueo()
        _ = self.env._
        factura = self.factura_id
        if not self.diario_id:
            raise UserError(_('Elige dónde entró el dinero (el diario).'))
        moneda = factura.currency_id
        if moneda.compare_amounts(self.monto, 0) <= 0:
            raise UserError(_('El monto tiene que ser mayor que cero.'))
        if moneda.compare_amounts(self.monto, factura.amount_residual) > 0:
            raise UserError(_('El monto (%(m)s) pasa de lo que falta cobrar (%(r)s): no se deja saldo a favor desde '
                              'aquí.', m=monto(self.monto), r=monto(factura.amount_residual)))
        registro = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids).create({
                'amount': self.monto, 'journal_id': self.diario_id.id, 'payment_date': self.fecha,
                'communication': ((self.referencia or '').strip() or motivo)[:200]})
        registro._create_payments()
        self.order_id._dcasa_nota_accion(
            _('Pago registrado'), motivo,
            [_('%(m)s en %(d)s para la factura %(f)s.', m=monto(self.monto), d=self.diario_id.name, f=factura.name),
             _('Referencia: %s', self.referencia) if self.referencia else ''])
        return self._terminar()
