"""«Ya devolví el dinero»: cierra los «Reembolso pendiente» de un pedido con su pago de salida y su referencia. Solo
Gerencia. También recoge el dinero por devolver que no pasó por los botones (una nota de crédito hecha a mano o un
pedido cancelado por otro camino) y lo pone en el libro antes de pagarlo."""
from odoo import fields, models
from odoo.addons.dcasa_base.models.cobros import exigir_gerencia, mensaje_reembolso, monto
from odoo.exceptions import UserError

from ..models.reembolso import TOLERANCIA


class DineroDevuelto(models.TransientModel):
    _name = 'dcasa.pedido.devuelto'
    _inherit = ['dcasa.pedido.asistente']
    _description = 'Registrar que ya se devolvió el dinero de un reembolso'

    diario_id = fields.Many2one('account.journal', 'De dónde salió el dinero', required=True,
                                domain="[('type', 'in', ('bank', 'cash'))]")
    referencia = fields.Char('Referencia (pasarela, banco o recibo)', required=True)
    fecha = fields.Date('Fecha', default=fields.Date.context_today, required=True)

    def _armar(self):
        _ = self.env._
        o = self.order_id.sudo()
        if not o:
            return '', []
        if not self.env.user._dcasa_es_gerencia():
            return mensaje_reembolso(self.env), []
        if o._dcasa_motivo_dinero_bloqueado():
            return o._dcasa_motivo_dinero_bloqueado(), []
        por_nota, sin_nota = o._dcasa_partes_por_hacer()
        if por_nota + sin_nota <= TOLERANCIA:
            return _('Este pedido no tiene dinero por devolver.'), []
        return '', [(_('Dinero:'), _('%s salen de la tienda hacia el cliente.', monto(por_nota + sin_nota))),
                    (_('Producto:'), _('este paso no mueve la bodega.'))]

    def action_confirmar(self):
        self.ensure_one()
        exigir_gerencia(self.env, mensaje_reembolso(self.env))
        motivo = self._arrancar()
        self._exigir_sin_bloqueo()
        orden = self.order_id
        filas = orden._dcasa_asegurar_filas_pendientes(motivo)
        if not filas:
            raise UserError(self.env._('Este pedido no tiene dinero por devolver.'))
        total = 0.0
        for fila in filas:
            total += fila.monto_dinero
            orden._dcasa_devolver_dinero(fila, self.diario_id, self.referencia, self.fecha)
        orden._dcasa_nota_accion(
            self.env._('Dinero devuelto al cliente'), motivo,
            [self.env._('%(monto)s. Referencia: %(ref)s.', monto=monto(total), ref=self.referencia)])
        return self._terminar()
