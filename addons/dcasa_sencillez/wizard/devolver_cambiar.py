# ruff: noqa: E501
"""Devolver o cambiar: lo que la dueña dice «el cliente me devolvió esto» o «quiere otro», sin palabras de contabilidad.

La persona elige el pedido (o ya viene de él), marca qué producto vuelve, dice por qué y si el cliente quiere su dinero o
quiere otro producto. Por debajo se usa lo que ya existe y ya está probado (``dcasa_pedidos``):

* la nota de crédito se hace con ``_dcasa_emitir_nota`` (cantidades por línea, ITBMS como en la factura);
* el producto vuelve a la bodega con ``_dcasa_devolver_mercancia`` (la devolución de Odoo, recibida);
* el dinero queda como «Reembolso pendiente» o «ya devuelto» en el libro de reembolsos (``dcasa.reembolso``).

Lo nuevo es el **cambio**: se crea el pedido del producto nuevo, se confirma, se factura y lo que el cliente ya había pagado
se le aplica a esa factura (sin que entre ni salga dinero). Si el producto nuevo vale más, queda por cobrar la
diferencia; si vale menos, la diferencia queda como reembolso pendiente.

El envío NO se devuelve (ni se cobra) a menos que la dueña lo pida en las reglas: así las ventas no se inflan ni se
desinflan por el delivery. Quién autoriza: la nota de crédito la hace solo Gerencia (A7); el equipo puede «pedirle a
Gerencia» y le llega un aviso con lo que se necesita.
"""
from odoo import Command, api, fields, models
from odoo.addons.dcasa_base.models.cobros import exigir_gerencia, mensaje_reembolso, monto
from odoo.addons.dcasa_invoice.models.ventas_sin_envio import es_linea_de_envio
from odoo.addons.dcasa_pedidos.models.reembolso import TOLERANCIA
from odoo.exceptions import UserError


class DevolverCambiar(models.TransientModel):
    _name = 'dcasa.devolver.cambiar'
    _inherit = ['dcasa.sencillez.comun']
    _description = 'Devolver o cambiar un producto'

    def _compute_display_name(self):
        # Sin campo «name», Odoo pinta «modelo,id» como título del registro (test_titulos_ventanas).
        for registro in self:
            registro.display_name = self.env._('Devolver o cambiar')

    order_id = fields.Many2one('sale.order', '¿De qué pedido?', domain="[('state', '=', 'sale')]", ondelete='cascade')
    company_id = fields.Many2one(related='order_id.company_id')
    currency_id = fields.Many2one('res.currency', compute='_compute_moneda')
    factura_id = fields.Many2one('account.move', 'Factura', domain="[('id', 'in', facturas_ids)]")
    facturas_ids = fields.Many2many('account.move', compute='_compute_facturas')
    resultado = fields.Selection(
        [('dinero', 'Quiere su dinero de vuelta'), ('cambio', 'Quiere otro producto')],
        '¿Qué quiere el cliente?', default='dinero', required=True)
    motivo_id = fields.Many2one('dcasa.devolucion.motivo', '¿Por qué lo devuelve?')
    nota = fields.Char('Cuéntanos qué pasó')
    pide_detalle = fields.Boolean(related='motivo_id.pide_detalle')
    incluir_envio = fields.Boolean('También se devuelve el envío', default=lambda s: s._por_defecto_envio())
    linea_ids = fields.One2many('dcasa.devolver.cambiar.linea', 'wizard_id', 'Qué devuelve',
                                compute='_compute_lineas', store=True, readonly=False)
    cambio_ids = fields.One2many('dcasa.devolver.cambiar.nuevo', 'wizard_id', 'Qué se lleva a cambio')
    devolver_stock = fields.Boolean('El producto vuelve a la bodega', default=True)
    sin_devolver_ok = fields.Boolean('Entiendo que el producto NO vuelve a la bodega')
    hay_producto_afuera = fields.Boolean(compute='_compute_totales')
    dinero_cuando = fields.Selection(
        [('despues', 'Después: queda como «Reembolso pendiente»'), ('ahora', 'Ahora: ya le devolví el dinero')],
        'El dinero', default='despues', required=True)
    diario_id = fields.Many2one('account.journal', '¿De dónde salió el dinero?',
                                domain="[('type', 'in', ('bank', 'cash'))]")
    referencia = fields.Char('Referencia (recibo, Yappy o banco)')

    total_nota = fields.Monetary('Valor de lo que devuelve', compute='_compute_totales', currency_field='currency_id')
    dinero = fields.Monetary('Dinero que ya había pagado de eso', compute='_compute_totales', currency_field='currency_id')
    total_cambio = fields.Monetary('Valor de lo que se lleva', compute='_compute_totales', currency_field='currency_id')
    paga_mas = fields.Monetary('El cliente paga', compute='_compute_totales', currency_field='currency_id')
    se_devuelve = fields.Monetary('Se le devuelve', compute='_compute_totales', currency_field='currency_id')
    puede_confirmar = fields.Boolean(compute='_compute_puede', help='Solo Gerencia hace la nota de crédito.')
    estado = fields.Selection([('nuevo', 'Por confirmar'), ('hecho', 'Hecho')], default='nuevo', readonly=True)
    bloqueo = fields.Text('No se puede', compute='_compute_resumen')
    resumen = fields.Html('Qué va a pasar', compute='_compute_resumen', sanitize=False)
    regla_texto = fields.Text(compute='_compute_regla_texto')
    varias_facturas = fields.Boolean(compute='_compute_facturas')
    hay_dinero = fields.Boolean(compute='_compute_totales', help='Al final hay dinero que devolverle al cliente.')

    # ------------------------------------------------------------------------------------------------------------
    # Valores de partida
    # ------------------------------------------------------------------------------------------------------------

    @api.model
    def _por_defecto_envio(self):
        return bool(self.env['dcasa.devolucion.politica']._de_la_empresa().reembolsar_envio)

    @api.model
    def default_get(self, campos):
        valores = super().default_get(campos)
        contexto = self.env.context
        orden = self.env['sale.order']
        if contexto.get('default_order_id'):
            orden = orden.browse(contexto['default_order_id'])
        elif contexto.get('active_model') == 'sale.order' and contexto.get('active_id'):
            orden = orden.browse(contexto['active_id'])
        elif contexto.get('active_model') == 'account.move' and contexto.get('active_id'):
            factura = self.env['account.move'].browse(contexto['active_id'])
            factura.check_access('read')
            orden = factura.sudo().line_ids.sale_line_ids.order_id[:1]
            if factura.exists() and 'factura_id' in campos:
                valores['factura_id'] = factura.id
        if orden.exists():
            orden.check_access('read')
            valores['order_id'] = orden.id
            if not valores.get('factura_id'):
                resto = orden.sudo()
                factura = resto._dcasa_facturas_publicadas().filtered(lambda f: resto._dcasa_resto_de(f) > TOLERANCIA)[:1]
                valores['factura_id'] = factura.id
        return valores

    @api.depends('order_id')
    def _compute_moneda(self):
        for a in self:
            a.currency_id = a.order_id.currency_id or self.env.company.currency_id

    def _facturas_con_resto(self):
        self.ensure_one()
        orden = self.order_id.sudo()
        return orden._dcasa_facturas_publicadas().filtered(lambda f, o=orden: o._dcasa_resto_de(f) > TOLERANCIA)

    @api.depends('order_id')
    def _compute_facturas(self):
        for a in self:
            a.facturas_ids = a._facturas_con_resto() if a.order_id else self.env['account.move']
            a.varias_facturas = len(a.facturas_ids) > 1

    @api.onchange('order_id')
    def _onchange_order_id(self):
        facturas = self._facturas_con_resto() if self.order_id else self.env['account.move']
        self.factura_id = facturas[:1]

    @api.model_create_multi
    def create(self, vals_list):
        for valores in vals_list:
            if valores.get('order_id') and not valores.get('factura_id'):
                orden = self.env['sale.order'].browse(valores['order_id']).sudo()
                factura = orden._dcasa_facturas_publicadas().filtered(lambda f, o=orden: o._dcasa_resto_de(f) > TOLERANCIA)[:1]
                valores['factura_id'] = factura.id
        return super().create(vals_list)

    @api.depends('factura_id', 'incluir_envio')
    def _compute_lineas(self):
        for a in self:
            comandos = [Command.clear()]
            orden = a.order_id.sudo()
            if a.factura_id and orden:
                for linea, resta in orden._dcasa_cantidades_pendientes(a.factura_id).items():
                    if resta <= 1e-9:
                        continue
                    if es_linea_de_envio(linea) and not a.incluir_envio:
                        continue
                    comandos.append(Command.create({
                        'linea_id': linea.id, 'vendida': linea.quantity, 'pendiente': resta, 'cantidad': 0.0,
                        'devolver': False}))
            a.linea_ids = comandos

    @api.onchange('motivo_id')
    def _onchange_motivo_id(self):
        if self.motivo_id and self.order_id and self.order_id.sudo()._dcasa_salidas_hechas():
            self.devolver_stock = self.motivo_id.vuelve_a_la_bodega
            self.sin_devolver_ok = False

    @api.onchange('resultado')
    def _onchange_resultado(self):
        if self.resultado == 'dinero':
            self.cambio_ids = [Command.clear()]

    def _compute_regla_texto(self):
        for a in self:
            a.regla_texto = self.env['dcasa.devolucion.politica']._de_la_empresa(a.order_id.company_id or None).texto or ''

    @api.depends_context('uid')
    def _compute_puede(self):
        gerencia = self.env.user._dcasa_es_gerencia() or self.env.su
        for a in self:
            a.puede_confirmar = bool(gerencia)

    # ------------------------------------------------------------------------------------------------------------
    # Lo que va a pasar
    # ------------------------------------------------------------------------------------------------------------

    def _volver_a_la_bodega(self):
        """``{movimiento: cantidad}`` que vuelve con esta devolución (por producto, de las entregas ya hechas)."""
        self.ensure_one()
        orden = self.order_id.sudo()
        por_producto = {}
        for linea in self.linea_ids:
            if linea.cantidad > 1e-9 and linea.linea_id.product_id.type == 'consu':
                por_producto[linea.linea_id.product_id.id] = por_producto.get(linea.linea_id.product_id.id, 0.0) \
                    + linea.cantidad
        resultado = {}
        for mov, resta in orden._dcasa_pendiente_de_devolver().items():
            falta = por_producto.get(mov.product_id.id, 0.0)
            usa = min(falta, resta)
            if usa > 1e-9:
                resultado[mov] = usa
                por_producto[mov.product_id.id] = falta - usa
        return resultado

    @api.depends('linea_ids.cantidad', 'linea_ids.importe', 'cambio_ids.importe', 'factura_id', 'resultado')
    def _compute_totales(self):
        for a in self:
            total = round(sum(a.linea_ids.mapped('importe')), 2)
            a.total_nota = total
            a.dinero = max(round(total - (a.factura_id.amount_residual if a.factura_id else 0.0), 2), 0.0)
            a.total_cambio = round(sum(a.cambio_ids.mapped('importe')), 2) if a.resultado == 'cambio' else 0.0
            if a.resultado == 'cambio':
                diferencia = round(a.total_cambio - a.dinero, 2)
                a.paga_mas, a.se_devuelve = max(diferencia, 0.0), max(-diferencia, 0.0)
            else:
                a.paga_mas, a.se_devuelve = 0.0, a.dinero
            a.hay_producto_afuera = bool(a.order_id and a._volver_a_la_bodega())
            a.hay_dinero = a.se_devuelve > TOLERANCIA

    def _plazo(self):
        """``(texto, bloquea)``: ``''`` si no hay plazo definido o si todavía está a tiempo."""
        self.ensure_one()
        politica = self.env['dcasa.devolucion.politica']._de_la_empresa(self.order_id.company_id)
        if politica.plazo_dias <= 0:
            return '', False
        desde = False
        if politica.plazo_desde == 'entrega':
            hechas = self.order_id.sudo()._dcasa_salidas_hechas().filtered('date_done')
            desde = max(hechas.mapped('date_done')).date() if hechas else False
        if not desde and self.factura_id:
            desde = self.factura_id.invoice_date
        if not desde:
            return '', False
        dias = (fields.Date.context_today(self) - desde).days
        if dias <= politica.plazo_dias:
            return '', False
        texto = self.env._('Ya pasó el plazo de la tienda: van %(d)s días y el plazo es de %(p)s.',
                           d=dias, p=politica.plazo_dias)
        return texto, politica.plazo_modo == 'bloquear'

    def _motivo_texto(self):
        """El motivo tal como queda escrito en el pedido: el de la lista y lo que la persona contó."""
        self.ensure_one()
        partes = [self.motivo_id.name or '', (self.nota or '').strip()]
        return ' — '.join(p for p in partes if p)

    @api.depends('order_id', 'factura_id', 'resultado', 'linea_ids.cantidad', 'cambio_ids.product_id', 'cambio_ids.cantidad',
                 'devolver_stock', 'sin_devolver_ok', 'dinero_cuando', 'motivo_id', 'nota')
    def _compute_resumen(self):
        for a in self:
            a.bloqueo, renglones = a._armar()
            a.resumen = a._html(renglones)

    def _armar(self):  # noqa: PLR0911, PLR0912 - una lista de negativas seguidas: partirla las esconde
        self.ensure_one()
        _ = self.env._
        o = self.order_id.sudo()
        if not o:
            return _('Elige el pedido del que se devuelve o se cambia algo.'), []
        if o.state != 'sale':
            return _('El pedido %s no está confirmado: no hay nada que devolver. Si el cliente ya no lo quiere, usa '
                     '«Anular o corregir».', o.name), []
        chofer = o._dcasa_motivo_efectivo_o_cobro_chofer()
        if chofer:
            return chofer, []
        if o._dcasa_motivo_dinero_bloqueado():
            return o._dcasa_motivo_dinero_bloqueado(), []
        facturas = o._dcasa_facturas_publicadas()
        if not facturas:
            if o._dcasa_dinero()['cobrado'] > TOLERANCIA:
                return _('El pedido %s tiene dinero cobrado pero todavía no tiene factura publicada. Si el cliente ya '
                         'no lo quiere usa «Anular o corregir».', o.name), []
            return _('El pedido %s todavía no tiene factura: no hay nada que devolver. Si el cliente ya no lo quiere '
                     'usa «Anular o corregir».', o.name), []
        if not self.factura_id or self.factura_id not in facturas:
            return _('Todo lo de este pedido ya se devolvió: no queda nada por devolver.'), []
        if not self.motivo_id and not (self.nota or '').strip():
            return _('Elige por qué lo devuelve: queda escrito en el pedido.'), []
        if self.pide_detalle and not (self.nota or '').strip():
            return _('Cuéntanos qué pasó: ese motivo lo pide.'), []
        if not any(ln.cantidad > 1e-9 for ln in self.linea_ids):
            return _('Marca qué producto devuelve el cliente (o escribe cuántas unidades).'), []
        if self.total_nota > o._dcasa_resto_de(self.factura_id) + TOLERANCIA:
            return _('Eso pasa de lo que queda por devolver de la factura (%s).',
                     monto(o._dcasa_resto_de(self.factura_id))), []
        plazo, bloquea = self._plazo()
        if plazo and bloquea:
            return plazo, []
        if self.resultado == 'cambio':
            if not self.cambio_ids.filtered(lambda n: n.product_id and n.cantidad > 1e-9):
                return _('Elige el producto que el cliente se lleva a cambio.'), []
            if any(n.cantidad <= 0 for n in self.cambio_ids):
                return _('Las unidades del producto nuevo tienen que ser más de cero.'), []
        afuera = self._volver_a_la_bodega()
        if afuera and not self.devolver_stock and not self.sin_devolver_ok:
            return _('El producto ya salió: deja marcado que vuelve a la bodega o confirma que NO vuelve.'), []
        if self._dinero_a_devolver() > TOLERANCIA and self.dinero_cuando == 'ahora' \
                and (not self.diario_id or not (self.referencia or '').strip()):
            return _('Para decir que ya le devolviste el dinero escribe de dónde salió y la referencia.'), []
        return '', self._renglones(plazo, afuera)

    def _dinero_a_devolver(self):
        """El dinero que, al final, hay que darle al cliente (en un cambio, solo lo que sobra)."""
        self.ensure_one()
        return self.dinero if self.resultado == 'dinero' else max(self.dinero - self.total_cambio, 0.0)

    def _renglones(self, plazo, afuera):
        _ = self.env._
        lineas = []
        if plazo:
            lineas.append((_('Ojo:'), plazo))
        devuelve = ', '.join(f'{ln.producto_id.display_name} × {ln.cantidad:g}' for ln in self.linea_ids
                             if ln.cantidad > 1e-9)
        lineas.append((_('Devuelve:'), _('%(q)s, por %(v)s con ITBMS.', q=devuelve, v=monto(self.total_nota))))
        if self.resultado == 'dinero':
            if self.dinero > TOLERANCIA:
                lineas.append((_('Dinero:'), _('se le devuelven %s al cliente.', monto(self.dinero)) + ' ' + (
                    _('Ya lo devolviste: queda anotado con su referencia.') if self.dinero_cuando == 'ahora'
                    else _('Queda como «Reembolso pendiente» y Gerencia recibe un aviso.'))))
            else:
                lineas.append((_('Dinero:'), _('no hay dinero que devolver: el cliente no había pagado esto, solo baja '
                                              'lo que debía.')))
        else:
            se_lleva = ', '.join(f'{n.product_id.display_name} × {n.cantidad:g}' for n in self.cambio_ids
                                 if n.product_id)
            lineas.append((_('Se lleva:'), _('%(q)s, por %(v)s con ITBMS.', q=se_lleva, v=monto(self.total_cambio))))
            if self.paga_mas > TOLERANCIA:
                lineas.append((_('Diferencia:'), _('el cliente paga %s más: queda por cobrar en el pedido nuevo.',
                                                 monto(self.paga_mas))))
            elif self.se_devuelve > TOLERANCIA:
                lineas.append((_('Diferencia:'), _('se le devuelven %s al cliente.', monto(self.se_devuelve)) + ' ' + (
                    _('Ya lo devolviste.') if self.dinero_cuando == 'ahora'
                    else _('Queda como «Reembolso pendiente».'))))
            else:
                lineas.append((_('Diferencia:'), _('ninguna: queda parejo, nadie paga ni recibe dinero.')))
        if afuera and self.devolver_stock:
            lineas.append((_('Producto:'), _('vuelven a la bodega %g unidades.', sum(afuera.values()))))
        elif afuera:
            lineas.append((_('Producto:'), _('NO vuelve a la bodega: se queda con el cliente o se pierde.')))
        else:
            lineas.append((_('Producto:'), _('todavía no había salido de la bodega: no hay nada que devolver ahí.')))
        lineas.append(_('El envío no cuenta como venta: no se mueve en las ventas.') if not self.incluir_envio
                      else _('También se devuelve lo cobrado por el envío.'))
        return lineas

    # ------------------------------------------------------------------------------------------------------------
    # Botones
    # ------------------------------------------------------------------------------------------------------------

    def action_todo(self):
        """«Devolver todo»: marca todas las líneas con todo lo que se puede devolver."""
        self.ensure_one()
        for linea in self.linea_ids:
            linea.write({'devolver': True, 'cantidad': linea.pendiente})
        return self._reabrir()

    def _reabrir(self):
        return {'type': 'ir.actions.act_window', 'name': self.env._('Devolver o cambiar'), 'res_model': self._name,
                'res_id': self.id, 'view_mode': 'form', 'views': [[False, 'form']], 'target': 'new'}

    def action_pedir_a_gerencia(self):
        """Quien no es Gerencia deja el pedido anotado y le avisa a Gerencia, que es quien hace la nota de crédito."""
        self.ensure_one()
        _ = self.env._
        orden = self.order_id
        if not orden:
            raise UserError(_('Elige el pedido primero.'))
        orden._dcasa_exigir_equipo()
        if not self.motivo_id and not (self.nota or '').strip():
            raise UserError(_('Elige por qué lo devuelve: Gerencia lo necesita para decidir.'))
        devuelve = ', '.join(f'{ln.producto_id.display_name} × {ln.cantidad:g}' for ln in self.linea_ids
                             if ln.cantidad > 1e-9)
        se_lleva = ', '.join(f'{n.product_id.display_name} × {n.cantidad:g}' for n in self.cambio_ids
                             if n.product_id and n.cantidad > 0)
        lineas = [_('Devuelve: %s.', devuelve) if devuelve else '',
                  _('Quiere: %s.', _('su dinero de vuelta') if self.resultado == 'dinero'
                    else _('cambiarlo por %s', se_lleva or _('otro producto')))]
        orden._dcasa_nota_accion(_('Se pidió devolver o cambiar'), self._motivo_texto() or '—', lineas)
        texto = _('%(quien)s pide devolver o cambiar algo del pedido %(pedido)s. %(cual)s',
                  quien=self.env.user.name, pedido=orden.name, cual=' '.join(p for p in lineas if p))
        self._avisar_gerencia(orden, texto)
        return self._aviso_listo(_('Listo'), _('Le avisamos a Gerencia: el pedido %s queda con la nota.', orden.name))

    def _arrancar(self):
        self.ensure_one()
        _ = self.env._
        if self.estado == 'hecho':
            raise UserError(_('Esto ya se hizo. Cierra esta ventana y mira el pedido.'))
        self.order_id._dcasa_exigir_equipo()
        self.order_id._dcasa_tomar()
        if self.estado == 'hecho':
            raise UserError(_('Esto ya se hizo. Cierra esta ventana y mira el pedido.'))
        self.invalidate_recordset()

    def action_confirmar(self):  # noqa: PLR0914 - es la secuencia entera, de principio a fin
        self.ensure_one()
        exigir_gerencia(self.env, mensaje_reembolso(self.env))
        self._arrancar()
        bloqueo, _renglones = self._armar()
        if bloqueo:
            raise UserError(bloqueo)
        _ = self.env._
        orden, factura = self.order_id, self.factura_id
        texto = self._motivo_texto()
        cantidades = {}
        pendientes = orden._dcasa_cantidades_pendientes(factura)
        for linea in self.linea_ids:
            if linea.cantidad < -1e-9 or linea.cantidad > pendientes.get(linea.linea_id, 0.0) + 1e-9:
                raise UserError(_('De %(p)s solo se pueden devolver %(m)s unidades.',
                                  p=linea.linea_id.name, m=pendientes.get(linea.linea_id, 0.0)))
            cantidades[linea.linea_id] = linea.cantidad
        afuera = self._volver_a_la_bodega()
        es_cambio = self.resultado == 'cambio'
        # 1. La nota de crédito (cantidades por línea; el ITBMS sale como en la factura).
        nota, _dinero = orden._dcasa_emitir_nota(factura, cantidades, texto)
        if es_cambio:
            nota.sudo().dcasa_cambio_de_id = orden.id
        # 2. El producto vuelve a la bodega (antes del cambio: así el producto devuelto ya cuenta como existencia).
        devueltos = ''
        if self.devolver_stock and afuera:
            por_entrega = {}
            for mov, cantidad in afuera.items():
                por_entrega.setdefault(mov.picking_id, {})[mov] = cantidad
            for entrega, c in por_entrega.items():
                orden._dcasa_devolver_mercancia(entrega, c)
            devueltos = ', '.join(f'{m.product_id.display_name} × {c:g}' for m, c in afuera.items())
        # 3. El cambio: pedido nuevo, factura nueva y lo ya pagado pasa de una a otra.
        nuevo = self.env['sale.order']
        factura_nueva = self.env['account.move']
        if es_cambio:
            nuevo, factura_nueva = self._hacer_el_cambio(orden, nota, texto)
        # 4. El libro de reembolsos: solo lo que sobra después de cambiar es dinero por devolver.
        nota.invalidate_recordset(['amount_residual'])
        sobra = max(round(abs(nota.amount_residual), 2), 0.0)
        fila = orden._dcasa_anotar_reembolso(nota, nota.amount_total, sobra, texto, self.referencia)
        if fila.estado == 'por_devolver' and self.dinero_cuando == 'ahora':
            orden._dcasa_devolver_dinero(fila, self.diario_id, self.referencia)
        pendiente = fila.monto_dinero if fila.estado == 'por_devolver' else 0.0
        self.write({'estado': 'hecho'})
        # 5. El rastro, en palabras sencillas, en los dos pedidos.
        resumen_dinero = (
            _('Dinero devuelto al cliente: %s.', monto(fila.monto_dinero)) if fila.monto_dinero > TOLERANCIA and not pendiente
            else (_('Reembolso pendiente: %s.', monto(pendiente)) if pendiente
                  else _('No hubo dinero que devolver.')))
        orden._dcasa_nota_accion(
            _('Cambio de producto') if es_cambio else _('Devolución'), texto,
            [_('Nota de crédito %(n)s por %(t)s.', n=nota.name, t=monto(nota.amount_total)),
             _('El cambio es el pedido %(p)s (factura %(f)s).', p=nuevo.name, f=factura_nueva.name) if es_cambio else '',
             resumen_dinero,
             _('Producto devuelto a la bodega: %s.', devueltos) if devueltos else
             (_('El producto que salió NO volvió a la bodega.') if afuera else '')])
        if es_cambio:
            nuevo._dcasa_nota_accion(
                _('Nació de un cambio'), texto,
                [_('Viene del pedido %s.', orden.name),
                 _('Lo que el cliente ya había pagado se aplicó a esta factura; faltan por cobrar %s.',
                   monto(factura_nueva.amount_residual)) if factura_nueva.amount_residual > TOLERANCIA else
                 _('La factura quedó cubierta con lo que ya había pagado.')])
        if pendiente > TOLERANCIA:
            orden._dcasa_avisar_gerencia_reembolso(_(
                'Hay %(monto)s por devolver al cliente del pedido %(pedido)s (nota de crédito %(nota)s).',
                monto=monto(pendiente), pedido=orden.name, nota=nota.name))
        return self._abrir_pedido(nuevo if es_cambio else orden)

    def _hacer_el_cambio(self, orden, nota, texto):
        """Crea y confirma el pedido del producto nuevo, lo factura y le aplica lo que el cliente ya había pagado.
        Devuelve ``(pedido nuevo, factura nueva)``."""
        self.ensure_one()
        nuevo = self.env['sale.order'].create({
            'partner_id': orden.partner_id.id, 'partner_invoice_id': orden.partner_invoice_id.id,
            'partner_shipping_id': orden.partner_shipping_id.id, 'pricelist_id': orden.pricelist_id.id,
            'company_id': orden.company_id.id, 'origin': self.env._('Cambio de %s', orden.name),
            'dcasa_cambio_origen_id': orden.id, 'website_id': False,
            'order_line': [Command.create({'product_id': n.product_id.id, 'product_uom_qty': n.cantidad})
                           for n in self.cambio_ids if n.product_id and n.cantidad > 0]})
        nuevo.action_confirm()
        facturas = nuevo._create_invoices(final=True)
        facturas.action_post()
        factura_nueva = facturas[:1]
        credito = nota.sudo().amount_residual
        if abs(credito) > TOLERANCIA:
            lineas = (nota.line_ids | factura_nueva.line_ids).filtered(
                lambda ln: ln.account_id.account_type == 'asset_receivable' and not ln.reconciled)
            if len(lineas.move_id) == 2:
                lineas.reconcile()
        factura_nueva.invalidate_recordset(['amount_residual', 'payment_state'])
        return nuevo, factura_nueva


class DevolverCambiarLinea(models.TransientModel):
    _name = 'dcasa.devolver.cambiar.linea'
    _description = 'Línea de «Devolver o cambiar»'

    wizard_id = fields.Many2one('dcasa.devolver.cambiar', required=True, ondelete='cascade')
    linea_id = fields.Many2one('account.move.line', 'Línea de la factura', required=True)
    producto_id = fields.Many2one(related='linea_id.product_id', string='Producto')
    currency_id = fields.Many2one(related='linea_id.currency_id')
    vendida = fields.Float('Compró', readonly=True, digits='Product Unit')
    pendiente = fields.Float('Se puede devolver', readonly=True, digits='Product Unit')
    devolver = fields.Boolean('Devuelve')
    cantidad = fields.Float('Cuántas', digits='Product Unit')
    importe = fields.Monetary('Valor con ITBMS', compute='_compute_importe', currency_field='currency_id')

    @api.onchange('devolver')
    def _onchange_devolver(self):
        for linea in self:
            linea.cantidad = linea.pendiente if linea.devolver else 0.0

    @api.onchange('cantidad')
    def _onchange_cantidad(self):
        for linea in self:
            linea.cantidad = min(linea.cantidad, linea.pendiente)
            linea.devolver = linea.cantidad > 0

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


class DevolverCambiarNuevo(models.TransientModel):
    _name = 'dcasa.devolver.cambiar.nuevo'
    _description = 'Producto nuevo de un cambio'

    wizard_id = fields.Many2one('dcasa.devolver.cambiar', required=True, ondelete='cascade')
    currency_id = fields.Many2one(related='wizard_id.currency_id')
    product_id = fields.Many2one('product.product', 'Producto', domain="[('sale_ok', '=', True)]")
    cantidad = fields.Float('Cuántas', default=1.0, digits='Product Unit')
    precio = fields.Monetary('Precio', compute='_compute_importe', currency_field='currency_id')
    importe = fields.Monetary('Valor con ITBMS', compute='_compute_importe', currency_field='currency_id')

    @api.depends('product_id', 'cantidad', 'wizard_id.order_id')
    def _compute_importe(self):
        for ln in self:
            orden = ln.wizard_id.order_id
            ln.precio = ln.importe = 0.0
            if not (ln.product_id and orden):
                continue
            cantidad = ln.cantidad or 1.0
            precio = orden.pricelist_id._get_product_price(ln.product_id, cantidad, currency=orden.currency_id)
            impuestos = orden.fiscal_position_id.map_tax(ln.product_id.taxes_id.filtered(
                lambda t, o=orden: t.company_id == o.company_id))
            ln.precio = precio
            if ln.cantidad > 0:
                ln.importe = impuestos.compute_all(precio, orden.currency_id, ln.cantidad, ln.product_id,
                                                   orden.partner_id)['total_included']
