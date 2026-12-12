"""El estado simple del pedido y sus campos de apoyo (solo lectura, calculados y guardados).

Las reglas viven en ``motor/estado.py`` (Python puro). Aquí solo se arma la «foto» del pedido leyendo la realidad de
ESTE sistema: facturas publicadas y sus pagos, notas de crédito, transacciones de la pasarela (también las del cobro del
chofer con Yappy o tarjeta), el abono congelado, las marcas de contra entrega y las salidas de bodega.

El dinero se cuenta como lo cuenta ``_dcasa_ya_cobrado`` (website_dcasa): lo pagado de las facturas publicadas o lo
confirmado por la pasarela, lo que sea MAYOR (el pago de una pasarela concilia la factura: sumar los dos contaría el
mismo dinero dos veces). Aquí además se descuentan los pagos que en realidad fueron una nota de crédito aplicada a la
factura.
"""
from odoo import api, fields, models

from ..motor import estado as motor

EPSILON = 0.0001


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_estado_simple = fields.Selection(
        motor.ESTADOS, 'Estado', compute='_compute_dcasa_estado', store=True, index=True, readonly=True,
        help='Una sola palabra para saber en qué va el pedido. Se calcula de la factura, los pagos, la entrega y el '
             'abono; nadie lo escribe a mano.')
    dcasa_origen_web = fields.Boolean(
        'Vino de la tienda en línea', compute='_compute_dcasa_estado', store=True, index=True, readonly=True)
    dcasa_tiene_abono = fields.Boolean(
        'Con abono', compute='_compute_dcasa_estado', store=True, index=True, readonly=True,
        help='Ya se cobró una parte y falta otra (sin devoluciones de dinero de por medio).')
    dcasa_cobrado = fields.Monetary(
        'Cobrado', compute='_compute_dcasa_estado', store=True, readonly=True, currency_field='currency_id',
        help='Lo que ya entró y se quedó en la tienda: lo cobrado menos lo devuelto.')
    dcasa_por_cobrar = fields.Monetary(
        'Por cobrar', compute='_compute_dcasa_estado', store=True, readonly=True, currency_field='currency_id',
        help='Lo que todavía falta cobrar del total. Es cero si el pedido se canceló, se devolvió o se reembolsó.')
    dcasa_pago_pasarela = fields.Boolean(
        'Cobrado por la pasarela', compute='_compute_dcasa_estado', store=True, index=True, readonly=True,
        help='Hay un pago confirmado de Tilopay, Yappy u otra pasarela (también el cobro del chofer con Yappy o '
             'tarjeta).')
    dcasa_reembolso_pendiente = fields.Boolean(
        'Reembolso por ejecutar', compute='_compute_dcasa_estado', store=True, index=True, readonly=True,
        help='Hay una nota de crédito publicada cuyo dinero todavía no se devuelve al cliente.')
    dcasa_chofer_entrega_ids = fields.One2many(
        'dcasa.chofer.entrega', 'order_id', string='Entregas con chofer', copy=False, readonly=True)

    @api.depends(
        'state', 'amount_total', 'currency_id', 'website_id',
        'dcasa_contra_entrega', 'dcasa_contra_entrega_por_confirmar',
        'invoice_ids.state', 'invoice_ids.move_type', 'invoice_ids.amount_total', 'invoice_ids.amount_residual',
        'invoice_ids.payment_state', 'invoice_ids.reversal_move_ids.state',
        'invoice_ids.reversal_move_ids.amount_total', 'invoice_ids.reversal_move_ids.amount_residual',
        'transaction_ids.state', 'transaction_ids.amount', 'transaction_ids.operation',
        'transaction_ids.child_transaction_ids.state', 'transaction_ids.child_transaction_ids.amount',
        'transaction_ids.child_transaction_ids.operation',
        'picking_ids.state', 'picking_ids.picking_type_id',
        'picking_ids.move_ids.state', 'picking_ids.move_ids.quantity', 'picking_ids.move_ids.returned_move_ids.state',
        'picking_ids.move_ids.returned_move_ids.quantity',
        'order_line.product_uom_qty', 'order_line.product_id',
        'dcasa_chofer_entrega_ids.estado')
    def _compute_dcasa_estado(self):
        for orden in self:
            dinero = orden._dcasa_dinero()
            resultado = motor.calcular(orden._dcasa_foto_estado(dinero))
            orden.dcasa_estado_simple = resultado['estado']
            orden.dcasa_origen_web = bool(orden.website_id)
            orden.dcasa_tiene_abono = resultado['tiene_abono']
            orden.dcasa_cobrado = resultado['cobrado']
            orden.dcasa_por_cobrar = resultado['por_cobrar']
            orden.dcasa_pago_pasarela = dinero['pasarela'] > 0
            orden.dcasa_reembolso_pendiente = dinero['reembolso_pendiente']

    # ------------------------------------------------------------------------
    # La foto: de dónde sale cada dato
    # ------------------------------------------------------------------------

    def _dcasa_dinero(self):
        """``{'cobrado', 'reembolsado', 'pasarela', 'reembolso_pendiente'}`` de este pedido (una sola lectura)."""
        self.ensure_one()
        orden = self.sudo()
        moneda = orden.currency_id
        facturas = orden.invoice_ids.filtered(lambda f: f.move_type == 'out_invoice' and f.state == 'posted')
        # Las notas de crédito: las del pedido y las que nacieron de reversar una de sus facturas.
        notas = (orden.invoice_ids | orden.invoice_ids.reversal_move_ids).filtered(
            lambda f: f.move_type == 'out_refund' and f.state == 'posted')
        en_facturas = 0.0
        for factura in facturas:
            pagado = factura.amount_total - factura.amount_residual
            if pagado > 0:
                # Una nota de crédito aplicada a la factura la deja «pagada» sin que entre dinero.
                pagado -= factura._dcasa_aplicado_por_notas()
            en_facturas += max(pagado, 0.0)
        cobradas = orden.transaction_ids.filtered(
            lambda t: t.state in ('authorized', 'done') and t.operation != 'refund')
        # Las devoluciones de la pasarela son transacciones HIJAS de la del cobro: el pedido no las enlaza directo.
        devueltas = (orden.transaction_ids | orden.transaction_ids.child_transaction_ids).filtered(
            lambda t: t.state == 'done' and t.operation == 'refund')
        en_pasarela = sum(abs(t.amount) for t in cobradas)
        reembolsado_pasarela = sum(abs(t.amount) for t in devueltas)
        en_notas = sum(notas.mapped('amount_total'))
        return {
            'cobrado': moneda.round(max(en_facturas, en_pasarela)),
            'reembolsado': moneda.round(max(en_notas, reembolsado_pasarela)),
            'pasarela': moneda.round(en_pasarela),
            'reembolso_pendiente': bool(notas.filtered(lambda n: not moneda.is_zero(n.amount_residual))),
        }

    def _dcasa_salidas(self):
        """``{'pendientes', 'hechas', 'faltante', 'devuelto_todo'}`` de las salidas de bodega de este pedido."""
        self.ensure_one()
        orden = self.sudo()
        salidas = orden.picking_ids.filtered(lambda p: p.picking_type_id.code == 'outgoing' and p.state != 'cancel')
        hechas = salidas.filtered(lambda p: p.state == 'done')
        pendientes = salidas - hechas
        movimientos = hechas.move_ids.filtered(lambda m: m.state == 'done')
        entregado = sum(movimientos.mapped('quantity'))
        devuelto = sum(m.quantity for m in movimientos.returned_move_ids if m.state == 'done')
        pedido = sum(linea.product_uom_qty for linea in orden.order_line
                     if not linea.display_type and linea.product_id.type == 'consu')
        return {
            'pendientes': len(pendientes),
            'hechas': len(hechas),
            'faltante': bool(hechas) and not pendientes and entregado < pedido - EPSILON,
            'devuelto_todo': entregado > EPSILON and devuelto >= entregado - EPSILON,
        }

    def _dcasa_foto_estado(self, dinero=None):
        """El diccionario que lee ``motor.estado.calcular`` (``dinero`` evita leerlo dos veces)."""
        self.ensure_one()
        orden = self.sudo()
        dinero = dinero or orden._dcasa_dinero()
        salidas = orden._dcasa_salidas()
        return {
            'state': orden.state,
            'total': orden.amount_total,
            'cobrado': dinero['cobrado'],
            'reembolsado': dinero['reembolsado'],
            'contra_entrega': orden.dcasa_contra_entrega,
            'por_confirmar': orden.dcasa_contra_entrega_por_confirmar,
            'salidas_pendientes': salidas['pendientes'],
            'salidas_hechas': salidas['hechas'],
            'faltante': salidas['faltante'],
            'devuelto_todo': salidas['devuelto_todo'],
            'chofer_en_camino': any(entrega.estado == 'tomada' for entrega in orden.dcasa_chofer_entrega_ids),
        }


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _dcasa_aplicado_por_notas(self):
        """Cuánto de lo «pagado» de esta factura es en realidad una nota de crédito aplicada (no entró dinero)."""
        self.ensure_one()
        lineas = self.sudo().line_ids.filtered(lambda linea: linea.account_type == 'asset_receivable')
        aplicado = 0.0
        for parcial in lineas.matched_credit_ids:
            if parcial.credit_move_id.move_id.move_type == 'out_refund':
                aplicado += parcial.debit_amount_currency
        return aplicado
