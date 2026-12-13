# ruff: noqa: E501
"""Un cambio de producto une DOS pedidos: el de antes (se le hace nota de crédito a lo que vuelve) y el nuevo (lleva lo
que el cliente se lleva). Lo que el cliente ya había pagado pasa de uno al otro sin que entre ni salga dinero.

Para que el pedido nuevo no diga «por cobrar» lo que ya está cubierto, la nota de crédito del cambio se marca
(``dcasa_cambio_de_id``) y su valor aplicado a la factura nueva cuenta como cobrado de ESE pedido
(``_dcasa_aplicado_por_notas`` no lo resta). Una nota de crédito normal sigue contando como antes, y la que se aplica a
SU PROPIA factura (la que se corrige) tampoco cambia: ahí no entró dinero.
"""
from odoo import fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_cambio_origen_id = fields.Many2one(
        'sale.order', 'Es el cambio de', copy=False, readonly=True, index='btree_not_null', ondelete='set null',
        help='El pedido de donde salió este cambio.')
    dcasa_cambio_ids = fields.One2many('sale.order', 'dcasa_cambio_origen_id', 'Cambios', readonly=True)


class AccountMove(models.Model):
    _inherit = 'account.move'

    dcasa_cambio_de_id = fields.Many2one(
        'sale.order', 'Nota de crédito de un cambio', copy=False, readonly=True, index='btree_not_null',
        ondelete='set null',
        help='Si esta nota de crédito nació de un cambio de producto, el pedido que se cambió.')

    def _compute_payment_state(self):
        """Una factura cubierta SOLO con la nota de crédito de un cambio no está «Revertida»: está pagada (con lo que el
        cliente ya había pagado del pedido que cambió)."""
        super()._compute_payment_state()
        for factura in self.filtered(lambda m: m.payment_state == 'reversed' and m.move_type == 'out_invoice'):
            notas = factura.line_ids.filtered(lambda ln: ln.account_type == 'asset_receivable') \
                .matched_credit_ids.credit_move_id.move_id
            if notas and all(n.dcasa_cambio_de_id and n.reversed_entry_id != factura for n in notas):
                factura.payment_state = 'paid'

    def _dcasa_aplicado_por_notas(self):
        aplicado = super()._dcasa_aplicado_por_notas()
        if not aplicado:
            return aplicado
        lineas = self.sudo().line_ids.filtered(lambda linea: linea.account_type == 'asset_receivable')
        del_cambio = sum(parcial.debit_amount_currency for parcial in lineas.matched_credit_ids
                         if parcial.credit_move_id.move_id.move_type == 'out_refund'
                         and parcial.credit_move_id.move_id.dcasa_cambio_de_id
                         and parcial.credit_move_id.move_id.reversed_entry_id != self)
        return aplicado - del_cambio


def _abrir(env, modelo, titulo, **contexto):
    return {'type': 'ir.actions.act_window', 'name': titulo, 'res_model': modelo, 'view_mode': 'form',
            'views': [[False, 'form']], 'target': 'new', 'context': contexto}


class SaleOrderBotones(models.Model):
    _inherit = 'sale.order'

    def action_dcasa_devolver_cambiar(self):
        """«Devolver o cambiar» desde el pedido: abre la pantalla guiada (solo abre; lo que hace lo comprueba ella)."""
        self.ensure_one()
        self._dcasa_exigir_equipo()
        return _abrir(self.env, 'dcasa.devolver.cambiar', self.env._('Devolver o cambiar'), default_order_id=self.id)

    def action_dcasa_anular_corregir(self):
        """«Anular o corregir» desde el pedido: abre la pantalla guiada."""
        self.ensure_one()
        self._dcasa_exigir_equipo()
        return _abrir(self.env, 'dcasa.anular.corregir', self.env._('Anular o corregir'), default_order_id=self.id)


class AccountMoveBotones(models.Model):
    _inherit = 'account.move'

    def action_dcasa_devolver_cambiar(self):
        """«Devolver o cambiar» desde la factura de un cliente."""
        self.ensure_one()
        self.check_access('read')
        return _abrir(self.env, 'dcasa.devolver.cambiar', self.env._('Devolver o cambiar'),
                      active_model='account.move', active_id=self.id)

    def action_dcasa_anular_corregir(self):
        """«Anular o corregir» desde la factura de un cliente."""
        self.ensure_one()
        self.check_access('read')
        return _abrir(self.env, 'dcasa.anular.corregir', self.env._('Anular o corregir'),
                      active_model='account.move', active_id=self.id)
