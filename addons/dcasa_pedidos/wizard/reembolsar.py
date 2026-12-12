"""Reembolsar: nota de crédito (parcial o total) de una factura publicada, con el producto que vuelve a la bodega y el
dinero que se devuelve al cliente, los DOS lados a la vista. Solo Gerencia (A7).

* Se eligen las cantidades por línea: así el ITBMS y el envío se calculan como en la factura (nunca a mano).
* Nunca más de lo que queda de la factura; el dinero nunca pasa de lo cobrado (libro ``dcasa.reembolso``).
* El dinero sale «ahora» (con referencia) o queda «Reembolso pendiente» para que Gerencia lo confirme después.
* Una factura con documento electrónico vivo se corrige con esta nota: es el camino que pide la DGI.
"""
from odoo import Command, api, fields, models
from odoo.addons.dcasa_base.models.cobros import exigir_gerencia, mensaje_reembolso, monto
from odoo.exceptions import UserError

from ..models.reembolso import TOLERANCIA


class Reembolsar(models.TransientModel):
    _name = 'dcasa.pedido.reembolsar'
    _inherit = ['dcasa.pedido.asistente']
    _description = 'Reembolsar (nota de crédito) un pedido'

    factura_id = fields.Many2one('account.move', 'Factura', domain="[('id', 'in', facturas_ids)]")
    facturas_ids = fields.Many2many('account.move', compute='_compute_facturas')
    linea_ids = fields.One2many('dcasa.pedido.reembolsar.linea', 'wizard_id', 'Qué se reembolsa',
                                compute='_compute_lineas', store=True, readonly=False)
    total_nota = fields.Monetary(
        'Valor de la nota de crédito', compute='_compute_totales', currency_field='currency_id')
    dinero = fields.Monetary('Dinero que se devuelve', compute='_compute_totales', currency_field='currency_id')
    devolver_stock = fields.Boolean('Devolver también el producto a la bodega', default=True)
    sin_devolver_ok = fields.Boolean('Entiendo que el producto NO vuelve a la bodega')
    hay_producto_afuera = fields.Boolean(compute='_compute_totales')
    ubicacion_id = fields.Many2one('stock.location', 'Dónde queda en la bodega', domain="[('usage', '=', 'internal')]")
    dinero_cuando = fields.Selection(
        [('despues', 'Después: queda como «Reembolso pendiente»'), ('ahora', 'Ahora: ya devolví el dinero')],
        'Devolver el dinero', default='despues', required=True)
    diario_id = fields.Many2one(
        'account.journal', 'De dónde salió el dinero', domain="[('type', 'in', ('bank', 'cash'))]")
    referencia = fields.Char('Referencia de la devolución')

    def _facturas_con_resto(self):
        self.ensure_one()
        orden = self.order_id.sudo()
        return orden._dcasa_facturas_publicadas().filtered(lambda f: orden._dcasa_resto_de(f) > TOLERANCIA)

    @api.depends('order_id')
    def _compute_facturas(self):
        for a in self:
            a.facturas_ids = a._facturas_con_resto()

    @api.model
    def default_get(self, campos):
        valores = super().default_get(campos)
        orden = self.env['sale.order'].browse(self.env.context.get('default_order_id')).sudo()
        factura = orden._dcasa_facturas_publicadas().filtered(lambda f: orden._dcasa_resto_de(f) > TOLERANCIA)[:1]
        if factura:
            valores.setdefault('factura_id', factura.id)
        if 'devolver_stock' in campos and 'devolver_stock' not in valores:
            valores['devolver_stock'] = bool(orden._dcasa_salidas_hechas())
        return valores

    @api.depends('factura_id')
    def _compute_lineas(self):
        # Por la pantalla las llaves del contexto llegan como texto: se normalizan a número.
        pedidas = {int(k): v for k, v in (self.env.context.get('dcasa_cantidades') or {}).items()}
        for a in self:
            comandos = [Command.clear()]
            o = a.order_id.sudo()
            if a.factura_id:
                for linea, resta in o._dcasa_cantidades_pendientes(a.factura_id).items():
                    if resta <= 1e-9:
                        continue
                    cantidad = min(resta, pedidas[linea.product_id.id]) if pedidas.get(linea.product_id.id) else (
                        0.0 if pedidas else resta)
                    comandos.append(Command.create({
                        'linea_id': linea.id, 'vendida': linea.quantity, 'pendiente': resta, 'cantidad': cantidad}))
            a.linea_ids = comandos

    def _volver_a_la_bodega(self):
        """``{movimiento: cantidad}`` que vuelve con este reembolso (por producto, de las entregas que ya salieron)."""
        self.ensure_one()
        o = self.order_id.sudo()
        por_producto = {}
        for linea in self.linea_ids:
            if linea.cantidad > 1e-9 and linea.linea_id.product_id.type == 'consu':
                por_producto[linea.linea_id.product_id.id] = por_producto.get(linea.linea_id.product_id.id, 0.0) \
                    + linea.cantidad
        resultado = {}
        for mov, resta in o._dcasa_pendiente_de_devolver().items():
            falta = por_producto.get(mov.product_id.id, 0.0)
            usa = min(falta, resta)
            if usa > 1e-9:
                resultado[mov] = usa
                por_producto[mov.product_id.id] = falta - usa
        return resultado

    @api.depends('linea_ids.cantidad', 'linea_ids.importe', 'factura_id')
    def _compute_totales(self):
        for a in self:
            total = round(sum(a.linea_ids.mapped('importe')), 2)
            a.total_nota = total
            a.dinero = max(round(total - (a.factura_id.amount_residual if a.factura_id else 0.0), 2), 0.0)
            a.hay_producto_afuera = bool(a.order_id and a._volver_a_la_bodega())

    @api.depends('order_id', 'factura_id', 'linea_ids.cantidad', 'devolver_stock', 'sin_devolver_ok', 'dinero_cuando')
    def _compute_resumen(self):
        super()._compute_resumen()

    def _armar(self):  # noqa: PLR0912 - una lista de negativas seguidas: partirla las esconde
        _ = self.env._
        o = self.order_id.sudo()
        if not o:
            return '', []
        if not self.env.user._dcasa_es_gerencia():
            return mensaje_reembolso(self.env), []
        if o.state not in ('sale', 'cancel'):
            return _('El pedido %s no está confirmado: no hay nada que reembolsar.', o.name), []
        chofer = o._dcasa_motivo_efectivo_o_cobro_chofer()
        if chofer:
            return chofer, []
        if o._dcasa_motivo_dinero_bloqueado():
            return o._dcasa_motivo_dinero_bloqueado(), []
        facturas = o._dcasa_facturas_publicadas()
        dinero = o._dcasa_dinero()
        if not facturas:
            if dinero['cobrado'] > TOLERANCIA:
                return _('El pedido %s tiene dinero cobrado pero ninguna factura publicada: crea la factura y '
                         'publícala (el cobro se une a ella) y después reembolsa con su nota de crédito. Si el pedido '
                         'ya no se va a entregar, usa «Cancelar pedido».', o.name), []
            return _('El pedido %s no tiene factura publicada ni dinero cobrado: no hay nada que reembolsar.',
                     o.name), []
        if not self.factura_id or self.factura_id not in facturas:
            return _('La factura de este pedido ya se reembolsó completa: no queda nada por devolver.'), []
        if self.linea_ids and self.total_nota <= TOLERANCIA:
            return _('Escribe cuántas unidades se reembolsan de cada línea.'), []
        if self.total_nota > o._dcasa_resto_de(self.factura_id) + TOLERANCIA:
            return _('Eso pasa de lo que queda por reembolsar de la factura (%s).',
                     monto(o._dcasa_resto_de(self.factura_id))), []
        factura = self.factura_id
        lineas = [(_('Factura:'), _('%(f)s por %(t)s; se reembolsa %(n)s con su ITBMS.', f=factura.name,
                                    t=monto(factura.amount_total), n=monto(self.total_nota)))]
        if factura.l10n_pa_fe_documento_ids.filtered(lambda d: d.estado in ('por_enviar', 'enviado', 'autorizado',
                                                                           'contingencia')):
            lineas.append(_('La factura tiene documento electrónico: esta nota de crédito es el camino para '
                            'corregirla (la factura no se cancela).'))
        lineas.append((_('Dinero:'), _('cobrado %(c)s, ya reembolsado %(r)s. De esta nota, %(d)s es dinero que se '
                                       'devuelve al cliente y %(b)s solo baja lo que debía.',
                                       c=monto(dinero['cobrado']), r=monto(dinero['reembolsado']), d=monto(self.dinero),
                                       b=monto(self.total_nota - self.dinero))))
        if self.dinero > TOLERANCIA:
            lineas.append(_('El dinero %s.', _('sale ahora, con su referencia') if self.dinero_cuando == 'ahora'
                            else _('queda como «Reembolso pendiente» y Gerencia recibe un aviso')))
        afuera = self._volver_a_la_bodega()
        if self.devolver_stock and afuera:
            lineas.append((_('Producto:'), _('vuelven a la bodega %s unidades.', sum(afuera.values()))))
        elif self.hay_producto_afuera:
            lineas.append((_('Producto:'), _('NO vuelve a la bodega: ya salió y se queda con el cliente. Marca la '
                                             'casilla de abajo para confirmarlo, o elige devolverlo.')))
        else:
            lineas.append((_('Producto:'), _('no hay producto entregado que devolver a la bodega.')))
        return '', lineas

    def action_confirmar(self):
        self.ensure_one()
        exigir_gerencia(self.env, mensaje_reembolso(self.env))
        motivo = self._arrancar()
        self._exigir_sin_bloqueo()
        _ = self.env._
        orden, factura = self.order_id, self.factura_id
        cantidades = {}
        pendientes = orden._dcasa_cantidades_pendientes(factura)
        for linea in self.linea_ids:
            if linea.cantidad < -1e-9 or linea.cantidad > pendientes.get(linea.linea_id, 0.0) + 1e-9:
                raise UserError(_('De %(p)s solo se pueden reembolsar %(m)s unidades.',
                                  p=linea.linea_id.name, m=pendientes.get(linea.linea_id, 0.0)))
            cantidades[linea.linea_id] = linea.cantidad
        afuera = self._volver_a_la_bodega()
        if afuera and not self.devolver_stock and not self.sin_devolver_ok:
            raise UserError(_('El producto ya salió: elige devolverlo a la bodega o marca que entiendes que no '
                              'vuelve.'))
        if self.dinero > TOLERANCIA and self.dinero_cuando == 'ahora' \
                and (not self.diario_id or not (self.referencia or '').strip()):
            raise UserError(_('Para devolver el dinero ahora escribe de dónde salió (el diario) y la referencia.'))
        nota, dinero = orden._dcasa_emitir_nota(factura, cantidades, motivo)
        fila = orden._dcasa_anotar_reembolso(nota, nota.amount_total, dinero, motivo, self.referencia)
        devueltos = ''
        if self.devolver_stock and afuera:
            por_entrega = {}
            for mov, cantidad in afuera.items():
                por_entrega.setdefault(mov.picking_id, {})[mov] = cantidad
            for entrega, c in por_entrega.items():
                orden._dcasa_devolver_mercancia(entrega, c, self.ubicacion_id)
            devueltos = ', '.join(f'{m.product_id.display_name} × {c}' for m, c in afuera.items())
        if fila.estado == 'por_devolver' and self.dinero_cuando == 'ahora':
            orden._dcasa_devolver_dinero(fila, self.diario_id, self.referencia)
        pendiente = fila.monto_dinero if fila.estado == 'por_devolver' else 0.0
        orden._dcasa_nota_accion(
            _('Reembolso'), motivo,
            [_('Nota de crédito %(n)s por %(t)s.', n=nota.name, t=monto(nota.amount_total)),
             _('Dinero devuelto al cliente: %s.', monto(fila.monto_dinero)) if fila.monto_dinero > TOLERANCIA and
             not pendiente else (_('Reembolso pendiente: %s.', monto(pendiente)) if pendiente else
                                 _('No hubo dinero que devolver: solo bajó lo que el cliente debía.')),
             _('Producto devuelto a la bodega: %s.', devueltos) if devueltos else
             (_('El producto que salió NO volvió a la bodega.') if afuera else '')])
        if pendiente > TOLERANCIA:
            orden._dcasa_avisar_gerencia_reembolso(_(
                'Hay %(monto)s por devolver al cliente del pedido %(pedido)s (nota de crédito %(nota)s).',
                monto=monto(pendiente), pedido=orden.name, nota=nota.name))
        return self._terminar()


class ReembolsarLinea(models.TransientModel):
    _name = 'dcasa.pedido.reembolsar.linea'
    _description = 'Línea del asistente de reembolsar'

    wizard_id = fields.Many2one('dcasa.pedido.reembolsar', required=True, ondelete='cascade')
    linea_id = fields.Many2one('account.move.line', 'Línea de la factura', required=True)
    producto_id = fields.Many2one(related='linea_id.product_id', string='Producto')
    currency_id = fields.Many2one(related='linea_id.currency_id')
    vendida = fields.Float('Facturadas', readonly=True, digits='Product Unit')
    pendiente = fields.Float('Se pueden reembolsar', readonly=True, digits='Product Unit')
    cantidad = fields.Float('Reembolsar', digits='Product Unit')
    importe = fields.Monetary('Valor con ITBMS', compute='_compute_importe', currency_field='currency_id')

    @api.depends('cantidad', 'linea_id')
    def _compute_importe(self):
        for ln in self:
            origen = ln.linea_id
            if origen and ln.cantidad > 0:
                precio = origen.price_unit * (1 - (origen.discount or 0.0) / 100.0)
                calculo = origen.tax_ids.compute_all(precio, origen.currency_id, ln.cantidad, origen.product_id,
                                                     origen.move_id.partner_id)
                ln.importe = calculo['total_included']
            else:
                ln.importe = 0.0
