"""Cancelar pedido: un solo botón, el camino lo elige el estado real del pedido (§3.4 del diseño).

* Sin factura publicada, sin cobro y sin entrega hecha: se cancela (se liberan las existencias y se anulan las facturas
  en borrador). Lo puede hacer el equipo.
* Con factura publicada o con cobro: nota de crédito completa por lo que falta reembolsar y, si hay dinero cobrado, se
  devuelve «ahora» o queda «Reembolso pendiente» para Gerencia. Solo Gerencia (A6/A7).
* Entrega ya hecha, documento electrónico vivo, efectivo anotado o cobro del chofer abierto: NO se cancela y se explica
  el camino correcto.
"""
from odoo import api, fields, models
from odoo.addons.dcasa_base.models.cobros import monto
from odoo.exceptions import UserError

from ..models.reembolso import TOLERANCIA


class CancelarPedido(models.TransientModel):
    _name = 'dcasa.pedido.cancelar'
    _inherit = ['dcasa.pedido.asistente']
    _description = 'Cancelar un pedido'

    dinero_cuando = fields.Selection(
        [('despues', 'Después: queda como «Reembolso pendiente»'), ('ahora', 'Ahora: ya devolví el dinero')],
        'Devolver el dinero cobrado', default='despues', required=True)
    diario_id = fields.Many2one('account.journal', 'De dónde salió el dinero',
                                domain="[('type', 'in', ('bank', 'cash'))]")
    referencia = fields.Char('Referencia de la devolución')
    a_devolver = fields.Monetary('Dinero cobrado por devolver', compute='_compute_resumen',
                                 currency_field='currency_id')
    a_reembolsar = fields.Monetary('Facturas por revertir', compute='_compute_resumen', currency_field='currency_id')
    necesita_dinero = fields.Boolean(compute='_compute_resumen')

    @api.depends('order_id', 'dinero_cuando')
    def _compute_resumen(self):
        for asistente in self:
            plan = asistente._plan()
            asistente.a_devolver = plan['dinero']
            asistente.a_reembolsar = plan['neto']
            asistente.necesita_dinero = plan['dinero'] > TOLERANCIA
        super()._compute_resumen()

    def _plan(self):
        """Lo que haría el botón y por qué no podría. Solo lee."""
        self.ensure_one()
        _ = self.env._
        o = self.order_id.sudo()
        plan = {'bloqueo': '', 'camino': 'simple', 'neto': 0.0, 'dinero': 0.0, 'cobrado': 0.0, 'facturas': [],
                'gerencia': False}
        if not o:
            return plan
        if o.state == 'cancel':
            plan['bloqueo'] = _('El pedido %s ya está cancelado.', o.name)
            return plan
        if o.state not in ('draft', 'sent', 'sale'):
            plan['bloqueo'] = _('El pedido %s no se puede cancelar en este estado.', o.name)
            return plan
        if o.locked:
            plan['bloqueo'] = _('El pedido %s está bloqueado: desbloquéalo primero (Gerencia) y vuelve a intentarlo.',
                                o.name)
            return plan
        if o.state != 'sale':
            return plan                                      # cotización: no hay nada más que mirar
        motivo = o._dcasa_motivo_efectivo_o_cobro_chofer()
        if motivo:
            plan['bloqueo'] = motivo
            return plan
        if o._dcasa_salidas_hechas():
            plan['bloqueo'] = _(
                'El pedido %s ya tiene una entrega hecha: no se cancela. Usa «Devolver al stock» para que el '
                'producto vuelva a la bodega y «Reembolsar» para devolver el dinero.', o.name)
            return plan
        facturas = o._dcasa_facturas_publicadas()
        restos = {f: o._dcasa_resto_de(f) for f in facturas}
        por_revertir = facturas.filtered(lambda f: restos[f] > TOLERANCIA)
        vivas = o._dcasa_fe_vivas(por_revertir)
        if vivas:
            plan['bloqueo'] = _(
                'La factura %s ya tiene documento electrónico ante la DGI: no se cancela ni vuelve a borrador. El '
                'camino es una nota de crédito: usa «Reembolsar». Cuando la factura quede en cero, vuelve a pulsar '
                '«Cancelar pedido».', ', '.join(vivas.mapped('name')))
            return plan
        cobrado = o._dcasa_dinero()['cobrado']
        vendido = sum(restos.values()) if facturas else o.amount_total
        # Lo que se debe devolver de más al dejar de vender todo = min(cobrado, vendido): lo ya debido por notas
        # anteriores (cobrado − vendido, si es positivo) no se cuenta dos veces.
        dinero = max(round(min(cobrado, vendido), 2), 0.0)
        plan.update(cobrado=cobrado, neto=round(sum(restos[f] for f in por_revertir), 2), dinero=dinero,
                    facturas=por_revertir.ids)
        if por_revertir:
            plan['camino'] = 'nota'
        elif dinero > TOLERANCIA:
            plan['camino'] = 'dinero'
        plan['gerencia'] = bool(por_revertir) or dinero > TOLERANCIA
        if plan['gerencia'] and o._dcasa_motivo_dinero_bloqueado():
            plan['bloqueo'] = o._dcasa_motivo_dinero_bloqueado()
            return plan
        if plan['gerencia'] and not self.env.user._dcasa_es_gerencia():
            plan['bloqueo'] = _(
                'Este pedido ya tiene factura publicada o dinero cobrado: cancelarlo hace una nota de crédito y un '
                'reembolso, y eso lo hace solo Gerencia. Pídeselo a Gerencia.')
        return plan

    def _armar(self):
        plan = self._plan()
        if plan['bloqueo']:
            return plan['bloqueo'], []
        _ = self.env._
        o = self.order_id
        lineas = [(_('Pedido:'), _('%(pedido)s por %(total)s.', pedido=o.name, total=monto(o.amount_total)))]
        if plan['camino'] == 'simple':
            lineas.append(_('Se cancela el pedido y quedan libres las existencias. Las facturas en borrador se '
                            'anulan. No hay cobro ni factura publicada que devolver.'))
        else:
            lineas.append((_('Facturas:'), _('se hace la nota de crédito completa por %s y se cruza con la '
                                             'factura.', monto(plan['neto']))) if plan['neto'] else
                          _('No hay factura publicada: no hay nota de crédito que hacer.'))
            lineas.append((_('Dinero:'), _('de lo cobrado (%(cobrado)s) hay que devolver %(dev)s al cliente.',
                                           cobrado=monto(plan['cobrado']), dev=monto(plan['dinero']))
                           if plan['dinero'] > TOLERANCIA else _('no hay dinero cobrado que devolver.')))
            if plan['dinero'] > TOLERANCIA:
                lineas.append(_('Si eliges «Después», el pedido queda cancelado con «Reembolso pendiente» y Gerencia '
                                'recibe un aviso. El pedido no pierde de vista el dinero.'))
            lineas.append((_('Producto:'), _('no ha salido de la bodega; las existencias vuelven a quedar libres.')))
        return '', lineas

    def action_confirmar(self):
        self.ensure_one()
        motivo = self._arrancar()
        plan = self._plan()
        if plan['bloqueo']:
            raise UserError(plan['bloqueo'])
        orden = self.order_id
        _ = self.env._
        if plan['dinero'] > TOLERANCIA and self.dinero_cuando == 'ahora' \
                and (not self.diario_id or not (self.referencia or '').strip()):
            raise UserError(_('Para devolver el dinero ahora escribe de dónde salió (el diario) y la referencia.'))
        filas = self.env['dcasa.reembolso']
        notas = self.env['account.move']
        for factura in orden.env['account.move'].browse(plan['facturas']):
            pendientes = orden._dcasa_cantidades_pendientes(factura)
            nota, dinero = orden._dcasa_emitir_nota(factura, pendientes, motivo)
            notas |= nota
            filas |= orden._dcasa_anotar_reembolso(nota, nota.amount_total, dinero, motivo)
        suelto = round(plan['dinero'] - sum(filas.mapped('monto_dinero')), 2)
        if suelto > TOLERANCIA:
            # Dinero cobrado que no está en ninguna factura (la pasarela cobró y el pedido nunca se facturó).
            filas |= orden._dcasa_anotar_reembolso(self.env['account.move'], suelto, suelto, motivo)
        if self.dinero_cuando == 'ahora':
            for fila in filas.filtered(lambda f: f.estado == 'por_devolver'):
                orden._dcasa_devolver_dinero(fila, self.diario_id, self.referencia)
        orden._action_cancel()
        pendiente = sum(filas.filtered(lambda f: f.estado == 'por_devolver').mapped('monto_dinero'))
        orden._dcasa_nota_accion(
            _('Pedido cancelado'), motivo,
            [_('Notas de crédito: %s.', ', '.join(notas.mapped('name'))) if notas else '',
             _('Dinero por devolver: %(dev)s. %(estado)s.', dev=monto(plan['dinero']),
               estado=_('Reembolso pendiente: %s', monto(pendiente)) if pendiente > TOLERANCIA
               else _('Ya se devolvió'))
             if plan['dinero'] > TOLERANCIA else _('Sin dinero cobrado.')])
        if pendiente > TOLERANCIA:
            orden._dcasa_avisar_gerencia_reembolso(_(
                'Se canceló el pedido %(pedido)s y hay %(monto)s cobrados por devolver al cliente. Motivo: %(motivo)s',
                pedido=orden.name, monto=monto(pendiente), motivo=motivo))
        return self._terminar()
