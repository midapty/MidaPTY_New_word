"""Devolver al stock: la mercancía que ya salió vuelve a la bodega (devolución de Odoo, recibida de una vez).

No mueve dinero por sí sola. Por eso el resumen muestra SIEMPRE los dos lados: el producto que vuelve y lo cobrado y
reembolsado, y avisa si el dinero queda sin devolver. Gerencia puede seguir de una vez con «Reembolsar».
"""
from odoo import Command, api, fields, models
from odoo.addons.dcasa_base.models.cobros import monto
from odoo.exceptions import UserError

from ..models.reembolso import TOLERANCIA


class DevolverStock(models.TransientModel):
    _name = 'dcasa.pedido.devolver'
    _inherit = ['dcasa.pedido.asistente']
    _description = 'Devolver mercancía de un pedido al stock'

    picking_id = fields.Many2one('stock.picking', 'Entrega', domain="[('sale_id', '=', order_id), "
                                 "('picking_type_code', '=', 'outgoing'), ('state', '=', 'done')]")
    linea_ids = fields.One2many('dcasa.pedido.devolver.linea', 'wizard_id', 'Productos', compute='_compute_lineas',
                                store=True, readonly=False)
    ubicacion_id = fields.Many2one('stock.location', 'Dónde queda en la bodega',
                                   domain="[('usage', '=', 'internal')]",
                                   help='Vacío: donde Odoo la recibe de fábrica. Un producto dañado se manda donde '
                                        'decida la dueña.')
    reembolsar_tambien = fields.Boolean('Seguir con «Reembolsar» al terminar')
    es_gerencia = fields.Boolean(compute='_compute_es_gerencia')

    @api.model
    def default_get(self, campos):
        valores = super().default_get(campos)
        orden = self.env['sale.order'].browse(self.env.context.get('default_order_id'))
        if orden and 'picking_id' in campos:
            for entrega in orden._dcasa_salidas_hechas().sorted('id', reverse=True):
                if any(c > 1e-9 for m, c in orden._dcasa_pendiente_de_devolver().items() if m.picking_id == entrega):
                    valores['picking_id'] = entrega.id
                    break
        return valores

    @api.depends_context('uid')
    def _compute_es_gerencia(self):
        for a in self:
            a.es_gerencia = self.env.user._dcasa_es_gerencia()

    @api.depends('picking_id')
    def _compute_lineas(self):
        for a in self:
            comandos = [Command.clear()]
            for mov, resta in a.order_id.sudo()._dcasa_pendiente_de_devolver().items():
                if mov.picking_id == a.picking_id:
                    comandos.append(Command.create({'move_id': mov.id, 'entregado': mov.quantity,
                                                    'pendiente': resta, 'cantidad': resta}))
            a.linea_ids = comandos

    @api.depends('order_id', 'picking_id', 'linea_ids.cantidad')
    def _compute_resumen(self):
        super()._compute_resumen()

    def _armar(self):
        _ = self.env._
        o = self.order_id.sudo()
        if not o:
            return '', []
        if not (self.env.user.has_group('stock.group_stock_user') or self.env.user._dcasa_es_gerencia()):
            return _('Devolver al stock lo hace quien trabaja con Inventario o Gerencia.'), []
        if o.state not in ('sale', 'cancel'):
            return _('El pedido %s no está confirmado: no hay mercancía que devolver.', o.name), []
        if not o._dcasa_salidas_hechas():
            return _('La entrega del pedido %s todavía no salió: no hay nada que devolver. Si ya no se va a '
                     'entregar, usa «Cancelar pedido».', o.name), []
        if not any(c > 1e-9 for c in o._dcasa_pendiente_de_devolver().values()):
            return _('Todo lo que salió del pedido %s ya volvió a la bodega.', o.name), []
        if any(m.product_id.tracking != 'none' for m in o._dcasa_pendiente_de_devolver()):
            return _('Hay productos con lote o número de serie: devuélvelos desde la entrega en Inventario para '
                     'elegir cuál lote vuelve.'), []
        dinero = o._dcasa_dinero()
        pendiente = max(dinero['cobrado'] - dinero['reembolsado'], 0.0)
        cantidad = sum(l.cantidad for l in self.linea_ids)
        lineas = [
            (_('Producto:'), _('vuelven %(n)s unidades a la bodega y quedan disponibles para vender.', n=cantidad)),
            (_('Dinero:'), _('este botón NO devuelve dinero. Cobrado %(cobrado)s, ya reembolsado %(reem)s.',
                            cobrado=monto(dinero['cobrado']), reem=monto(dinero['reembolsado']))),
        ]
        if pendiente > TOLERANCIA:
            lineas.append(_('Ojo: después de devolver el producto todavía hay %s cobrados. Si el cliente debe '
                            'recibirlos, Gerencia usa «Reembolsar».', monto(pendiente)))
        return '', lineas

    def action_confirmar(self):
        self.ensure_one()
        motivo = self._arrancar()
        self._exigir_sin_bloqueo()
        orden = self.order_id
        _ = self.env._
        pendientes = orden._dcasa_pendiente_de_devolver()
        cantidades = {}
        for linea in self.linea_ids:
            if linea.cantidad < -1e-9:
                raise UserError(_('Las cantidades no pueden ser negativas.'))
            if linea.cantidad > pendientes.get(linea.move_id, 0.0) + 1e-9:
                raise UserError(_(
                    'De %(producto)s solo pueden volver %(max)s unidades (salieron %(sal)s y ya volvieron las demás).',
                    producto=linea.move_id.product_id.display_name, max=pendientes.get(linea.move_id, 0.0),
                    sal=linea.move_id.quantity))
            cantidades[linea.move_id] = linea.cantidad
        if self.picking_id not in orden._dcasa_salidas_hechas():
            raise UserError(_('Elige una entrega que ya salió.'))
        devolucion = orden._dcasa_devolver_mercancia(self.picking_id, cantidades, self.ubicacion_id)
        dinero = orden._dcasa_dinero()
        pendiente = max(dinero['cobrado'] - dinero['reembolsado'], 0.0)
        orden._dcasa_nota_accion(
            _('Producto devuelto a la bodega'), motivo,
            [', '.join('%s × %s' % (m.product_id.display_name, c) for m, c in cantidades.items() if c > 1e-9),
             _('Recibido en %(dev)s.', dev=devolucion.name),
             _('Dinero: este paso no lo devolvió. Cobrado %(cobrado)s, reembolsado %(reem)s.',
               cobrado=monto(dinero['cobrado']), reem=monto(dinero['reembolsado']))])
        if pendiente > TOLERANCIA and all(
                c <= 1e-9 for c in orden._dcasa_pendiente_de_devolver().values()):
            orden._dcasa_avisar_gerencia_reembolso(_(
                'Ya volvió todo el producto del pedido %(pedido)s y todavía hay %(monto)s cobrados sin reembolsar. '
                'Revisa si hay que usar «Reembolsar».', pedido=orden.name, monto=monto(pendiente)))
        self.write({'estado': 'hecho'})
        if self.reembolsar_tambien and self.env.user._dcasa_es_gerencia():
            return orden.with_context(
                dcasa_cantidades={m.product_id.id: c for m, c in cantidades.items() if c > 1e-9},
                default_motivo=motivo, default_devolver_stock=False).action_dcasa_reembolsar()
        return {'type': 'ir.actions.act_window_close'}


class DevolverStockLinea(models.TransientModel):
    _name = 'dcasa.pedido.devolver.linea'
    _description = 'Línea del asistente de devolver al stock'

    wizard_id = fields.Many2one('dcasa.pedido.devolver', required=True, ondelete='cascade')
    move_id = fields.Many2one('stock.move', 'Movimiento', required=True)
    producto_id = fields.Many2one(related='move_id.product_id', string='Producto')
    entregado = fields.Float('Salió', readonly=True, digits='Product Unit')
    pendiente = fields.Float('Puede volver', readonly=True, digits='Product Unit')
    cantidad = fields.Float('Devolver', digits='Product Unit')
