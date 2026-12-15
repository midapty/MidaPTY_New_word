# ruff: noqa: E501
"""«Cobrar»: registrar un pago en UN solo paso, desde el pedido o desde la factura (sin ir a Contabilidad).

La persona ve: cuánto falta, cómo pagó el cliente (Efectivo, Yappy, tarjeta, transferencia…), cuánto entró (todo o un
abono) y, si quiere, una referencia. Todo lo demás (diario, método de pago, fecha, memo) se llena solo. El dinero se
registra con el mismo asistente de Odoo (``account.payment.register``) que ya usan «Pagar», Brian y «Marcar como pagado»:
así siguen mandando el permiso de Caja (A5), el primer abono mínimo y el saldo a favor solo para Gerencia
(``dcasa_base/models/cobros.py``, ``dcasa_invoice/models/primer_abono.py``). Lo nuevo de aquí es lo que evita errores:

* **Pedido sin factura publicada**: «Cobrar» la crea y la publica en el mismo paso (todo o nada: si el cobro falla, no
  queda ninguna factura a medias).
* **Cliente**: sin cliente no se factura ni se cobra, y el aviso dice dónde ponerlo.
* **Monto**: nunca mayor que lo que falta (el saldo a favor sigue siendo de Gerencia, por otro camino) y nunca cero.
* **Doble cobro**: el pedido y la factura se toman con ``SELECT … FOR UPDATE`` antes de mirar nada (dos personas a la vez,
  o un doble clic, hacen UNA sola vez lo mismo); un cobro igual (misma factura, mismo medio, mismo monto) de hace pocos
  minutos pide confirmar «sí, es otro pago»; una referencia que ya se usó en ese medio no se repite.
* **Qué falta**: ``bloqueo`` dice, en palabras sencillas, por qué el botón no deja avanzar; ``aviso`` dice lo que conviene
  saber sin frenar (por ejemplo, el abono mínimo de la tabla de abonos, que aquí solo se muestra).
"""
from datetime import timedelta

from markupsafe import Markup

from odoo import api, fields, models
from odoo.addons.dcasa_base.models.cobros import exigir_cobro, mensaje_cobro, monto_tienda
from odoo.addons.dcasa_pedidos.models.reembolso import TOLERANCIA
from odoo.exceptions import UserError

# «Un cobro igual de hace poco»: si pasó más tiempo que esto, ya se puede pensar que es otro pago.
VENTANA_DOBLE_COBRO = timedelta(minutes=15)
SEPARADOR_REFERENCIA = ' · '


class CobroRapido(models.TransientModel):
    _name = 'dcasa.cobro.rapido'
    _description = 'Cobrar en un solo paso'

    order_id = fields.Many2one('sale.order', 'Pedido', readonly=True, ondelete='cascade')
    move_id = fields.Many2one(
        'account.move', 'Factura', domain="[('id', 'in', facturas_ids)]", ondelete='cascade',
        help='La factura que se paga. Si el pedido todavía no tiene factura publicada, se crea y se publica al cobrar.')
    facturas_ids = fields.Many2many('account.move', compute='_compute_facturas')
    varias_facturas = fields.Boolean(compute='_compute_facturas', help='Hay más de una factura con saldo: se elige cuál.')
    currency_id = fields.Many2one('res.currency', compute='_compute_cifras')
    partner_id = fields.Many2one('res.partner', 'Cliente', compute='_compute_cifras')
    total = fields.Monetary('Total', compute='_compute_cifras', currency_field='currency_id')
    pagado = fields.Monetary('Ya pagado', compute='_compute_cifras', currency_field='currency_id')
    saldo = fields.Monetary('Falta cobrar', compute='_compute_cifras', currency_field='currency_id')
    factura_nueva = fields.Boolean('Se crea la factura al cobrar', compute='_compute_cifras')

    tipo = fields.Selection([('todo', 'Todo lo que falta'), ('parcial', 'Solo un abono')],
                            string='¿Cuánto paga?', default='todo', required=True)
    monto = fields.Monetary('Monto que entra', currency_field='currency_id')
    diario_id = fields.Many2one('account.journal', '¿Cómo pagó el cliente?', domain="[('id', 'in', diarios_ids)]")
    diarios_ids = fields.Many2many('account.journal', compute='_compute_diarios')
    referencia = fields.Char('Referencia', help='Número de confirmación de Yappy, de la tarjeta o de la transferencia. '
                                                'Ayuda a no cobrar dos veces lo mismo.')
    fecha = fields.Date('Fecha del cobro', default=fields.Date.context_today)
    es_otro_pago = fields.Boolean('Sí, es otro pago distinto')
    estado = fields.Selection([('nuevo', 'Por cobrar'), ('hecho', 'Cobrado')], default='nuevo', readonly=True)

    bloqueo = fields.Text('No se puede cobrar', compute='_compute_aviso')
    aviso = fields.Text('Ojo', compute='_compute_aviso')
    repetido = fields.Boolean('Parece un cobro repetido', compute='_compute_aviso')
    resumen = fields.Html('Cómo queda', compute='_compute_resumen', sanitize=False)

    # ------------------------------------------------------------------------------------------------------------
    # Valores de partida
    # ------------------------------------------------------------------------------------------------------------

    @api.model
    def default_get(self, campos):
        valores = super().default_get(campos)
        contexto = self.env.context
        if contexto.get('active_model') == 'account.move' and contexto.get('active_id') and 'move_id' not in valores:
            valores['move_id'] = contexto['active_id']
        if contexto.get('active_model') == 'sale.order' and contexto.get('active_id') and 'order_id' not in valores:
            valores['order_id'] = contexto['active_id']
        factura = self.env['account.move'].browse(valores.get('move_id')).sudo()
        orden = self.env['sale.order'].browse(valores.get('order_id')).sudo()
        if factura and not orden:
            orden = factura.line_ids.sale_line_ids.order_id[:1]
            if orden:
                valores['order_id'] = orden.id
        if orden and not factura:
            pendientes = orden._dcasa_facturas_publicadas().filtered(
                lambda f: f.currency_id.compare_amounts(f.amount_residual, 0) > 0)[:1]
            if pendientes:
                valores['move_id'] = pendientes.id
        if valores.get('order_id'):
            self.env['sale.order'].browse(valores['order_id']).check_access('read')
        if valores.get('move_id'):
            self.env['account.move'].browse(valores['move_id']).check_access('read')
        return valores

    @api.depends('order_id', 'move_id')
    def _compute_facturas(self):
        for cobro in self:
            facturas = cobro.order_id.sudo()._dcasa_facturas_publicadas() | cobro.move_id.sudo()
            cobro.facturas_ids = facturas.filtered(
                lambda f: f.state == 'posted' and f.currency_id.compare_amounts(f.amount_residual, 0) > 0)
            cobro.varias_facturas = len(cobro.facturas_ids) > 1

    @api.depends('order_id', 'move_id', 'move_id.amount_residual', 'move_id.payment_state')
    def _compute_cifras(self):
        for cobro in self:
            factura = cobro.move_id.sudo()
            orden = cobro.order_id.sudo()
            cobro.factura_nueva = bool(not factura and orden)
            cobro.currency_id = (factura or orden).currency_id or self.env.company.currency_id
            cobro.partner_id = (factura.partner_id if factura else orden.partner_id) or False
            if factura:
                cobro.total = factura.amount_total
                cobro.saldo = factura.amount_residual if factura.state == 'posted' else factura.amount_total
            elif orden:
                cobro.total = orden.amount_total
                cobro.saldo = max(orden.dcasa_por_cobrar, 0.0)
            else:
                cobro.total = cobro.saldo = 0.0
            cobro.pagado = max(cobro.total - cobro.saldo, 0.0)

    @api.depends('order_id', 'move_id')
    def _compute_diarios(self):
        # Los diarios de efectivo y banco (Efectivo, Yappy, Tarjeta, Banco…). El de la pasarela de tarjeta en línea no
        # se ofrece: ese dinero lo registra solo la pasarela, y a mano se contaría dos veces.
        pasarela = self.env['payment.provider'].sudo().search([('code', '=', 'tilopay')]).journal_id
        for cobro in self:
            empresa = (cobro.move_id or cobro.order_id).company_id or self.env.company
            cobro.diarios_ids = self.env['account.journal'].search([
                ('type', 'in', ('cash', 'bank')), ('company_id', '=', empresa.id), ('id', 'not in', pasarela.ids)])

    @api.onchange('tipo', 'move_id', 'order_id')
    def _onchange_tipo(self):
        if self.tipo == 'todo':
            self.monto = self.saldo
        elif self.currency_id.compare_amounts(self.monto, self.saldo) >= 0:
            self.monto = 0.0

    # ------------------------------------------------------------------------------------------------------------
    # Qué falta, por qué no se puede y qué conviene saber
    # ------------------------------------------------------------------------------------------------------------

    def _monto_a_cobrar(self):
        self.ensure_one()
        return self.saldo if self.tipo == 'todo' else self.monto

    def _bloqueo_de_fondo(self):
        """Por qué NO se puede cobrar este pedido o esta factura, sin mirar lo que la persona escribió. ``''`` si sí."""
        self.ensure_one()
        _ = self.env._
        if not self.env.su and not self.env.user._dcasa_puede_cobrar():
            return mensaje_cobro(self.env)
        orden = self.order_id.sudo()
        factura = self.move_id.sudo()
        if not orden and not factura:
            return _('Abre el cobro desde un pedido o desde una factura.')
        if orden and orden.state != 'sale':
            return _('El pedido %s todavía no está confirmado. Confírmalo primero y luego cóbralo.', orden.name)
        partner = factura.partner_id if factura else orden.partner_id
        if not partner:
            return _('Falta el cliente. Ponle cliente %s antes de cobrar: sin cliente no se puede facturar.',
                     _('a la factura') if factura else _('al pedido'))
        if factura and factura.move_type != 'out_invoice':
            return _('Esto no es una factura de cliente. Los cobros se hacen sobre facturas de clientes.')
        if factura and factura.state == 'draft':
            return _('La factura %s está en borrador. Publícala primero (o cóbrala desde el pedido).', factura.name)
        if factura and factura.state != 'posted':
            return _('La factura %s no está publicada (está %s).', factura.name,
                     dict(factura._fields['state']._description_selection(self.env)).get(factura.state, factura.state))
        if orden:
            motivo = orden._dcasa_motivo_efectivo_o_cobro_chofer() or orden._dcasa_motivo_dinero_bloqueado()
            if motivo:
                return motivo
        if not factura and not orden.order_line.filtered(lambda linea: not linea.display_type):
            return _('El pedido %s no tiene productos.', orden.name)
        if self.currency_id.compare_amounts(self.saldo, 0) <= 0:
            return _('Ya está todo pagado: no falta nada por cobrar.')
        return ''

    def _abono_minimo_de_la_tabla(self):
        """El abono mínimo que da la tabla de abonos (``dcasa_abono_precio``) para este pedido: SOLO se muestra, no se
        exige (en mostrador el mínimo lo decide ``dcasa_invoice.anticipo_minimo``, que ya manda en «Pagar»). ``0`` si no
        hay tabla, no aplica o ya hubo pagos."""
        self.ensure_one()
        orden = self.order_id.sudo()
        if not orden or self.pagado > TOLERANCIA:
            return 0.0
        propuesta = orden._dcasa_abono_propuesta()
        return propuesta['abono'] if propuesta else 0.0

    @api.depends('tipo', 'monto', 'diario_id', 'referencia', 'es_otro_pago', 'order_id', 'move_id', 'saldo', 'total')
    @api.depends_context('uid')
    def _compute_aviso(self):
        for cobro in self:
            cobro.bloqueo, cobro.aviso, cobro.repetido = cobro._armar()

    def _armar(self):
        """``(bloqueo, aviso, repetido)``: ``bloqueo`` es lo que impide cobrar; ``aviso`` lo que conviene saber."""
        self.ensure_one()
        _ = self.env._
        bloqueo = self._bloqueo_de_fondo()
        if bloqueo:
            return bloqueo, '', False
        moneda = self.currency_id
        cuanto = self._monto_a_cobrar()
        if not self.diario_id:
            return _('Elige cómo pagó el cliente: efectivo, Yappy, tarjeta o transferencia.'), '', False
        if moneda.compare_amounts(cuanto, 0) <= 0:
            return _('Escribe cuánto entró: tiene que ser más de cero.'), '', False
        if moneda.compare_amounts(cuanto, self.saldo) > 0:
            return _('El monto (%(m)s) es mayor que lo que falta (%(f)s). Cobra hasta %(f)s: dejarle saldo a favor al '
                     'cliente lo autoriza solo Gerencia.', m=monto_tienda(self.env, cuanto), f=monto_tienda(self.env, self.saldo)), '', False
        factura = self.move_id.sudo()
        if factura and self.tipo == 'parcial' and not self.env.su and not self.env.user._dcasa_es_gerencia() \
                and not factura._dcasa_tiene_pagos() \
                and moneda.compare_amounts(cuanto, factura._dcasa_minimo_primer_abono()) < 0:
            return factura._dcasa_mensaje_primer_abono(), '', False
        referencia = (self.referencia or '').strip()
        if referencia:
            repetida = self._pago_con_la_misma_referencia(referencia)
            if repetida:
                return _('Esa referencia (%(r)s) ya está registrada en %(medio)s, en el pago %(p)s. Revísala: si es la '
                         'misma, ese cobro ya se hizo.', r=referencia, medio=self.diario_id.name,
                         p=repetida.name), '', True
        igual = self._cobro_igual_reciente()
        if igual and not self.es_otro_pago:
            minutos = max(int((fields.Datetime.now() - igual.create_date).total_seconds() // 60), 0)
            return _('Hace %(min)s min ya se registró un cobro igual de %(m)s en %(medio)s (%(p)s). Para no cobrar '
                     'dos veces, revisa la factura. Si de verdad es otro pago, marca «Sí, es otro pago distinto».',
                     min=minutos, m=monto_tienda(self.env, cuanto), medio=self.diario_id.name, p=igual.name), '', True
        avisos = []
        minimo = self._abono_minimo_de_la_tabla()
        if self.tipo == 'parcial' and minimo and moneda.compare_amounts(cuanto, minimo) < 0:
            avisos.append(_('Es menos del abono mínimo de la tabla de abonos (%s). Puedes registrarlo, pero revisa '
                            'que la dueña lo permita.', monto_tienda(self.env, minimo)))
        elif self.tipo == 'todo' and minimo and self.pagado <= TOLERANCIA:
            avisos.append(_('Si el cliente solo deja un abono, el mínimo de la tabla es %s.', monto_tienda(self.env, minimo)))
        if self.factura_nueva:
            avisos.append(_('Este pedido todavía no tiene factura: se crea y se publica al cobrar.'))
        return '', ' '.join(avisos), False

    def _movimientos_de_pago(self):
        """Los pagos de clientes ya registrados sobre la factura (publicados, no cancelados)."""
        self.ensure_one()
        factura = self.move_id.sudo()
        return factura._get_reconciled_payments().filtered(
            lambda pago: pago.payment_type == 'inbound' and pago.state not in ('draft', 'canceled')) \
            if factura else self.env['account.payment']

    def _cobro_igual_reciente(self):
        """Un pago de esta factura, por el mismo medio y el mismo monto, de hace menos de 15 minutos."""
        self.ensure_one()
        if not self.diario_id:
            return self.env['account.payment']
        limite = fields.Datetime.now() - VENTANA_DOBLE_COBRO
        cuanto = self._monto_a_cobrar()
        return self._movimientos_de_pago().filtered(
            lambda pago: pago.journal_id == self.diario_id and pago.create_date >= limite
            and self.currency_id.compare_amounts(pago.amount, cuanto) == 0)[:1]

    def _pago_con_la_misma_referencia(self, referencia):
        """Un pago de cliente de ESTE medio que ya lleva esa referencia (en cualquier factura)."""
        self.ensure_one()
        # sudo-contable-ok: cobro-repetido: avisar de un cobro repetido aunque la vendedora no vea esa factura; solo
        # mira pagos recibidos de clientes (inbound/customer, nunca proveedores ni banco) y solo devuelve el número.
        return self.env['account.payment'].sudo().search([
            ('payment_type', '=', 'inbound'), ('partner_type', '=', 'customer'), ('journal_id', '=', self.diario_id.id),
            ('state', 'not in', ('draft', 'canceled')), ('memo', '=like', f'%{SEPARADOR_REFERENCIA}{referencia}')],
            limit=1)

    @api.depends('tipo', 'monto', 'saldo', 'total', 'pagado', 'diario_id', 'bloqueo')
    def _compute_resumen(self):
        for cobro in self:
            if cobro.bloqueo and not cobro.total:
                cobro.resumen = Markup('')
                continue
            cuanto = cobro._monto_a_cobrar() if not cobro.bloqueo or cobro.diario_id else cobro.saldo
            queda = max(cobro.saldo - (cuanto or 0.0), 0.0)
            filas = [(cobro.env._('Total'), monto_tienda(self.env, cobro.total)), ]
            if cobro.pagado > TOLERANCIA:
                filas.append((cobro.env._('Ya pagado'), monto_tienda(self.env, cobro.pagado)))
            filas.append((cobro.env._('Este cobro'), monto_tienda(self.env, cuanto or 0.0)))
            if cobro.currency_id.compare_amounts(cuanto or 0.0, cobro.saldo) > 0:
                despues = '—'
            else:
                despues = monto_tienda(self.env, queda) if queda > TOLERANCIA else cobro.env._('Nada: queda pagada')
            filas.append((cobro.env._('Después falta'), despues))
            cobro.resumen = Markup('<dl class="o_dcasa_vg_resumen">%s</dl>') % Markup('').join(
                Markup('<dt>%s</dt><dd>%s</dd>') % fila for fila in filas)

    # ------------------------------------------------------------------------------------------------------------
    # Cobrar
    # ------------------------------------------------------------------------------------------------------------

    def _tomar(self):
        """Candado: el pedido y la factura, siempre en el mismo orden (primero el pedido), así dos personas a la vez o un
        doble clic hacen UNA sola vez lo mismo y nunca se traban entre sí."""
        self.ensure_one()
        ordenes = (self.order_id | self.move_id.line_ids.sale_line_ids.order_id).sudo()
        if ordenes:
            ordenes.flush_recordset()
            self.env.cr.execute('SELECT id FROM sale_order WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(ordenes.ids)])
        facturas = self.move_id.sudo() | ordenes.invoice_ids.filtered(lambda f: f.state != 'cancel')
        if facturas:
            facturas.flush_recordset()
            self.env.cr.execute('SELECT id FROM account_move WHERE id IN %s ORDER BY id FOR UPDATE',
                                [tuple(facturas.ids)])
        self.env.invalidate_all()

    def _factura_lista(self):
        """La factura publicada que se va a pagar. Si el pedido no la tiene todavía, la crea y la publica (en la misma
        operación: si el cobro falla, se deshace todo)."""
        self.ensure_one()
        if self.move_id:
            return self.move_id
        orden = self.order_id
        publicada = orden.sudo()._dcasa_facturas_publicadas().filtered(
            lambda f: f.currency_id.compare_amounts(f.amount_residual, 0) > 0)[:1]
        if publicada:
            return publicada
        borrador = orden.sudo().invoice_ids.filtered(lambda f: f.move_type == 'out_invoice' and f.state == 'draft')[:1]
        if not borrador:
            if orden.invoice_status != 'to invoice':
                raise UserError(self.env._('El pedido %s no tiene nada por facturar.', orden.name))
            # Quien llega aquí ya pasó ``exigir_cobro`` (Caja, Gerencia, contabilidad): crear y publicar la factura de lo
            # que cobra es parte del cobro, aunque su rol no cotice.
            borrador = orden.sudo()._create_invoices(final=True)
        borrador.sudo().action_post()
        return borrador

    def _registrar(self, factura, cuanto):
        """El pago de verdad, con el asistente de Odoo (como la persona que cobra: sin ``sudo``)."""
        self.ensure_one()
        referencia = (self.referencia or '').strip()
        memo = f'{factura.name}{SEPARADOR_REFERENCIA}{referencia}' if referencia else factura.name
        registro = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids, dont_redirect_to_payments=True).create({
                'amount': cuanto, 'journal_id': self.diario_id.id, 'payment_date': self.fecha or fields.Date.today(),
                'communication': memo[:200]})
        # ``action_create_payments`` (no ``_create_payments``): así también se ofrece el cuadro «Imprimir documentos»
        # que Caja ya conoce, si la empresa lo tiene encendido (dcasa_invoice).
        return registro.action_create_payments()

    def action_cobrar(self):
        """El botón «Cobrar». Revisa TODO otra vez ya con el candado puesto (lo que otra persona haya hecho mientras
        tanto cuenta), registra el pago y deja una nota clara en el pedido y en la factura."""
        self.ensure_one()
        exigir_cobro(self.env)
        if self.estado == 'hecho':
            raise UserError(self.env._('Este cobro ya se registró. Cierra esta ventana y mira la factura.'))
        self._tomar()
        if self.estado == 'hecho':
            raise UserError(self.env._('Este cobro ya se registró. Cierra esta ventana y mira la factura.'))
        # Con el candado puesto se vuelve a calcular el saldo: si otra persona cobró primero, aquí ya no cabe.
        self.invalidate_recordset()
        bloqueo, _aviso, _repetido = self._armar()
        if bloqueo:
            raise UserError(bloqueo)
        cuanto = self._monto_a_cobrar()
        factura = self._factura_lista()
        # La factura recién publicada puede traer un saldo distinto al del pedido (p. ej. notas de crédito): se revisa.
        if self.currency_id.compare_amounts(cuanto, factura.amount_residual) > 0:
            raise UserError(self.env._(
                'El monto (%(m)s) es mayor que lo que falta de la factura %(f)s (%(r)s). Cobra hasta %(r)s.',
                m=monto_tienda(self.env, cuanto), f=factura.name, r=monto_tienda(self.env, factura.amount_residual)))
        siguiente = self._registrar(factura, cuanto)
        factura.invalidate_recordset()
        self.write({'estado': 'hecho'})
        queda = factura.currency_id.round(factura.amount_residual)
        texto = self.env._('Cobro registrado: %(m)s en %(d)s para la factura %(f)s.', m=monto_tienda(self.env, cuanto),
                           d=self.diario_id.name, f=factura.name)
        texto += ' ' + (self.env._('Faltan %s.', monto_tienda(self.env, queda)) if queda > TOLERANCIA
                        else self.env._('La factura quedó pagada.'))
        if (self.referencia or '').strip():
            texto += ' ' + self.env._('Referencia: %s.', self.referencia.strip())
        cuerpo = Markup('<p>%s</p>') % texto
        for documento in (factura, factura.line_ids.sale_line_ids.order_id | self.order_id):
            documento.sudo().message_post(body=cuerpo, subtype_xmlid='mail.mt_note',
                                          author_id=self.env.user.partner_id.id)
        # Si la empresa ofrece imprimir al pagar, el cuadro viene como siguiente pantalla; si no, se vuelve a la factura.
        cierre = siguiente if isinstance(siguiente, dict) and siguiente.get('res_model') else {
            'type': 'ir.actions.act_window_close'}
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'title': self.env._('Listo'), 'message': texto, 'type': 'success', 'sticky': False, 'next': cierre}}
