"""Los botones seguros del pedido (paquete C): Cancelar, Devolver al stock, Reembolsar, Marcar como pagado, Duplicar y
Crear factura.

Regla común: ningún botón escribe un estado a mano. Todo pasa por lo que ya trae Odoo (``_action_cancel``, la nota de
crédito de ``account.move.reversal``, ``stock.return.picking``, ``account.payment.register``) y SIEMPRE como la persona
que pulsa (sin ``sudo`` en el dinero), así que los permisos de A5, A6 y A7 (``dcasa_base/models/cobros.py``) siguen
mandando aunque alguien llame el método por RPC. Cada operación toma el pedido con ``SELECT … FOR UPDATE`` antes de
mirar nada, deja una nota en el pedido (quién, cuándo, por qué y cuánto) y rechaza lo que no se puede con un mensaje
claro.
"""
from markupsafe import Markup

from odoo import api, fields, models
from odoo.addons.dcasa_base.models.cobros import exigir_cobro, exigir_gerencia, mensaje_nota, mensaje_reembolso, monto
from odoo.addons.dcasa_fe_pa.models.account_move import VIVOS as FE_VIVOS
from odoo.exceptions import UserError

from .reembolso import CLAVE_ESCRIBIR, ESCRIBIR, TOLERANCIA


def _redondo(valor):
    return round(float(valor or 0.0) + 1e-9, 2)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_reembolso_ids = fields.One2many('dcasa.reembolso', 'order_id', 'Reembolsos', copy=False, readonly=True)
    dcasa_reembolso_por_hacer = fields.Monetary(
        'Reembolso pendiente', compute='_compute_dcasa_reembolso_por_hacer', store=True, readonly=True,
        currency_field='currency_id', index=True,
        help='Dinero que ya se le debe al cliente y todavía no salió: notas de crédito sin pagar y, en un pedido '
             'cancelado, lo cobrado que nadie ha devuelto. Se calcula; no se escribe a mano.')
    dcasa_hay_entrega_hecha = fields.Boolean('Ya salió una entrega', compute='_compute_dcasa_hay_entrega_hecha')

    # ------------------------------------------------------------------------------------------------------------
    # Lo que se ve
    # ------------------------------------------------------------------------------------------------------------

    @api.depends('state', 'dcasa_cobrado', 'invoice_ids.state', 'invoice_ids.reversal_move_ids.state',
                 'invoice_ids.reversal_move_ids.amount_residual', 'dcasa_reembolso_ids.estado',
                 'dcasa_reembolso_ids.monto_dinero')
    def _compute_dcasa_reembolso_por_hacer(self):
        for orden in self:
            por_nota, sin_nota = orden._dcasa_partes_por_hacer()
            orden.dcasa_reembolso_por_hacer = _redondo(por_nota + sin_nota)

    def _dcasa_partes_por_hacer(self):
        """``(por nota, sin nota)``: dinero que ya se le debe al cliente y no ha salido. Por nota: lo que falta pagar de
        las notas de crédito publicadas. Sin nota: en un pedido cancelado, lo cobrado que nadie ha devuelto (no importa
        con qué botón se canceló)."""
        o = self.sudo()
        notas = (o.invoice_ids | o.invoice_ids.reversal_move_ids).filtered(
            lambda n: n.move_type == 'out_refund' and n.state == 'posted')
        por_nota = sum(abs(n.amount_residual) for n in notas)
        sin_nota = 0.0
        if o.state == 'cancel':
            devuelto = sum(f.monto_dinero for f in o.dcasa_reembolso_ids if not f.nota_id and f.estado == 'devuelto')
            sin_nota = max(o.dcasa_cobrado - devuelto, 0.0)
        return por_nota, sin_nota

    def _dcasa_asegurar_filas_pendientes(self, motivo):
        """Pone en el libro el dinero por devolver que todavía no está (una nota de crédito hecha a mano o un pedido
        cancelado por otro camino) para poder darlo por devuelto con su referencia. Devuelve las filas por devolver."""
        self.ensure_one()
        o = self.sudo()
        por_nota, sin_nota = o._dcasa_partes_por_hacer()
        enlazadas = o.dcasa_reembolso_ids.nota_id
        notas = (o.invoice_ids | o.invoice_ids.reversal_move_ids).filtered(
            lambda n: n.move_type == 'out_refund' and n.state == 'posted' and n not in enlazadas
            and abs(n.amount_residual) > TOLERANCIA)
        for nota in notas:
            self._dcasa_anotar_reembolso(nota, nota.amount_total, abs(nota.amount_residual), motivo)
        if sin_nota > TOLERANCIA and not o.dcasa_reembolso_ids.filtered(lambda f: not f.nota_id):
            self._dcasa_anotar_reembolso(self.env['account.move'], sin_nota, sin_nota, motivo)
        o.invalidate_recordset(['dcasa_reembolso_ids'])
        return o.dcasa_reembolso_ids.filtered(lambda f: f.estado == 'por_devolver')

    def _compute_dcasa_hay_entrega_hecha(self):
        for orden in self:
            orden.dcasa_hay_entrega_hecha = bool(orden.sudo()._dcasa_salidas_hechas())

    # ------------------------------------------------------------------------------------------------------------
    # Lo común: candado, permisos, lecturas del dinero y de la entrega
    # ------------------------------------------------------------------------------------------------------------

    def _dcasa_tomar(self):
        """Toma el pedido para esta operación: ``SELECT … FOR UPDATE`` y un toque a la fila. Quien llega después espera
        y, como PostgreSQL trabaja con la foto de cuando empezó, recibe «no pude serializar» y Odoo repite la petición
        entera viendo ya lo que hizo el primero (el doble clic y dos personas a la vez hacen UNA sola cosa)."""
        self._dcasa_bloquear()
        self.env.cr.execute('UPDATE sale_order SET write_date = write_date WHERE id IN %s', (tuple(self.ids),))
        self.env.invalidate_all()

    def _dcasa_exigir_equipo(self):
        self._dcasa_exigir_persona_del_equipo()

    def _dcasa_salidas_hechas(self):
        return self.sudo().picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state == 'done')

    def _dcasa_facturas_publicadas(self):
        return self.sudo().invoice_ids.filtered(lambda f: f.move_type == 'out_invoice' and f.state == 'posted')

    def _dcasa_notas_de(self, factura):
        """Las notas de crédito publicadas de una factura (las de este módulo y las que alguien hizo a mano)."""
        return self.env['account.move'].sudo().search([
            ('reversed_entry_id', '=', factura.id), ('move_type', '=', 'out_refund'), ('state', '=', 'posted')])

    def _dcasa_resto_de(self, factura):
        """Lo que todavía se le puede bajar a una factura con notas de crédito: total − notas publicadas."""
        return max(_redondo(factura.amount_total - sum(self._dcasa_notas_de(factura).mapped('amount_total'))), 0.0)

    def _dcasa_fe_vivas(self, facturas):
        """Las facturas (o notas) con documento electrónico vivo ante la DGI: ya no se tocan, se corrigen con nota."""
        return facturas.sudo().filtered(
            lambda f: f.l10n_pa_fe_documento_ids.filtered(lambda d: d.estado in FE_VIVOS))

    def _dcasa_motivo_moneda(self):
        """``''`` o por qué no se mueve dinero: las cuentas de este módulo se probaron en UNA sola moneda (la de la
        empresa); en otra moneda no se arriesga un reembolso con el cambio mal hecho."""
        self.ensure_one()
        if self.currency_id != self.company_id.currency_id:
            return self.env._(
                'Este pedido está en %(m)s y la empresa lleva sus cuentas en %(e)s: el cambio de moneda no se '
                'maneja desde estos botones. Hazlo desde Contabilidad.',
                m=self.currency_id.name, e=self.company_id.currency_id.name)
        return ''

    def _dcasa_motivo_dinero_bloqueado(self):
        """``''`` o por qué hoy no se puede escribir en contabilidad: el mes está cerrado (bloqueo de ventas, de
        impuestos o del año). Los botones de dinero se niegan con un mensaje claro en vez de reabrir nada."""
        self.ensure_one()
        if self._dcasa_motivo_moneda():
            return self._dcasa_motivo_moneda()
        hoy = fields.Date.context_today(self)
        empresa = self.env['res.company'].browse(self.company_id.id)
        if empresa._get_lock_date_violations(hoy, fiscalyear=True, sale=True, purchase=False, tax=True, hard=True):
            return self.env._(
                'El mes de hoy está cerrado en contabilidad: no se puede registrar una nota de crédito ni un cobro '
                'con fecha de hoy. Pídele a contabilidad que lo reabra en «Cerrar el mes» y vuelve a intentarlo.')
        return ''

    def _dcasa_motivo_efectivo_o_cobro_chofer(self):
        """``''`` o por qué el pedido tiene dinero en manos del chofer (efectivo anotado o cobro con Yappy o tarjeta
        abierto o pagado): eso se corrige primero con su asiento contrario, no se «cancela» por encima."""
        self.ensure_one()
        orden = self.sudo()
        if abs(orden._dcasa_cobro_efectivo_anotado()) > 0.004:
            return self.env._(
                'El pedido %s tiene efectivo anotado en el libro de la entrega: corrígelo primero con su asiento '
                'contrario (Caja) y después vuelve a intentarlo.', orden.name)
        if orden._dcasa_cobro_en_curso() or orden._dcasa_cobro_con_dinero():
            return self.env._(
                'El pedido %s tiene un cobro del chofer con Yappy o tarjeta abierto o pagado: ciérralo o devuélvelo '
                'primero (pestaña «Cobros del chofer») y después vuelve a intentarlo.', orden.name)
        return ''

    def _dcasa_cantidades_pendientes(self, factura):
        """``{línea de factura: cantidad que todavía se puede reembolsar}``. Las notas de crédito publicadas de la
        factura (también las hechas a mano) gastan la cantidad de las líneas de su mismo producto y precio, en orden."""
        factura = factura.sudo()
        lineas = factura.invoice_line_ids.filtered(lambda ln: ln.display_type == 'product').sorted(
            lambda ln: (ln.sequence, ln.id))
        gastado = {}
        for nota in self._dcasa_notas_de(factura):
            for ln in nota.invoice_line_ids.filtered(lambda x: x.display_type == 'product'):
                llave = (ln.product_id.id, _redondo(ln.price_unit), _redondo(ln.discount))
                gastado[llave] = gastado.get(llave, 0.0) + ln.quantity
        pendientes = {}
        for ln in lineas:
            llave = (ln.product_id.id, _redondo(ln.price_unit), _redondo(ln.discount))
            usa = min(gastado.get(llave, 0.0), ln.quantity)
            gastado[llave] = gastado.get(llave, 0.0) - usa
            pendientes[ln] = ln.quantity - usa
        return pendientes

    # ------------------------------------------------------------------------------------------------------------
    # La nota de crédito (reusa account.move.reversal)
    # ------------------------------------------------------------------------------------------------------------

    def _dcasa_emitir_nota(self, factura, cantidades, motivo):
        """Crea, publica y cruza con su factura una nota de crédito por ``cantidades``
        (``{línea de factura: cantidad}``)
        con el asistente de Odoo. Corre como quien pulsa: el servidor exige Gerencia (A7) para la nota, para publicarla
        y para cruzarla. Si algo no cuadra, falla y no queda nada. Devuelve ``(nota, dinero)``: el dinero es lo que la
        nota deja por devolver al cliente después de bajarle lo que todavía debía."""
        self.ensure_one()
        exigir_gerencia(self.env, mensaje_nota(self.env))
        asistente = self.env['account.move.reversal'].with_context(
            active_model='account.move', active_ids=factura.ids).create({
                'journal_id': factura.journal_id.id, 'reason': motivo[:200], 'date': fields.Date.context_today(self)})
        nota = self.env['account.move'].browse(asistente.refund_moves()['res_id'])
        originales = factura.invoice_line_ids.filtered(lambda ln: ln.display_type == 'product').sorted(
            lambda ln: (ln.sequence, ln.id))
        de_nota = nota.invoice_line_ids.filtered(lambda ln: ln.display_type == 'product').sorted(
            lambda ln: (ln.sequence, ln.id))
        if len(originales) != len(de_nota):
            raise UserError(self.env._('No pude armar la nota de crédito de %s: las líneas no coinciden.',
                                       factura.name))
        for original, copia in zip(originales, de_nota, strict=True):
            if original.product_id != copia.product_id or abs(original.price_unit - copia.price_unit) > 1e-6:
                raise UserError(self.env._('No pude armar la nota de crédito de %s: las líneas no coinciden.',
                                           factura.name))
        for original, copia in zip(originales, de_nota, strict=True):
            cantidad = cantidades.get(original, 0.0)
            if cantidad <= 1e-9:
                copia.unlink()
            elif abs(cantidad - copia.quantity) > 1e-9:
                copia.quantity = cantidad
        if not nota.invoice_line_ids.filtered(lambda ln: ln.display_type == 'product'):
            raise UserError(self.env._('No hay nada que reembolsar en %s.', factura.name))
        if _redondo(nota.amount_total) > self._dcasa_resto_de(factura) + TOLERANCIA:
            raise UserError(self.env._(
                'La nota de crédito (%(nota)s) pasaría de lo que queda por reembolsar de la factura %(factura)s '
                '(%(resto)s).', nota=monto(nota.amount_total), factura=factura.name,
                resto=monto(self._dcasa_resto_de(factura))))
        nota.action_post()
        por_cruzar = (factura.line_ids | nota.line_ids).filtered(
            lambda ln: ln.account_id.account_type == 'asset_receivable' and not ln.reconciled)
        if len(por_cruzar.move_id) == 2:
            por_cruzar.reconcile()
        return nota, max(_redondo(abs(nota.amount_residual)), 0.0)

    def _dcasa_anotar_reembolso(self, nota, total, dinero, motivo, referencia=None):
        """Una fila en el libro (la crea el sistema; el tope y la unicidad los vigila el modelo)."""
        self.ensure_one()
        return self.env['dcasa.reembolso'].sudo().with_context(**{CLAVE_ESCRIBIR: ESCRIBIR}).create({
            'order_id': self.id, 'nota_id': nota.id or False, 'monto': total, 'monto_dinero': dinero,
            'estado': 'por_devolver' if dinero > TOLERANCIA else 'sin_dinero', 'motivo': motivo,
            'referencia': referencia or False, 'usuario_id': self.env.user.id})

    def _dcasa_devolver_dinero(self, fila, diario, referencia, fecha=None):
        """Saca el dinero: pago de salida contra la nota de crédito (``account.payment.register``) o, si no hay nota
        (pedido cobrado y cancelado sin factura), un pago de salida cruzado con el cobro que entró. Solo Gerencia (el
        servidor lo exige en el pago). Deja la fila en «Dinero devuelto»."""
        fila.ensure_one()
        exigir_gerencia(self.env, mensaje_reembolso(self.env))
        if fila.estado != 'por_devolver' or fila.monto_dinero <= TOLERANCIA:
            raise UserError(self.env._('Ese reembolso ya no tiene dinero por devolver.'))
        if not diario or not (referencia or '').strip():
            raise UserError(self.env._('Para dar el dinero por devuelto escribe de dónde salió (el diario) y el '
                                       'número de referencia (pasarela, banco o recibo).'))
        fecha = fecha or fields.Date.context_today(self)
        if fila.nota_id:
            importe = min(fila.monto_dinero, abs(fila.nota_id.sudo().amount_residual))
            if importe <= TOLERANCIA:
                raise UserError(self.env._('La nota de crédito %s ya no tiene saldo por devolver.', fila.nota_id.name))
            registro = self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=fila.nota_id.ids).create({
                    'amount': importe, 'journal_id': diario.id, 'payment_date': fecha,
                    'communication': referencia.strip()[:200]})
            pagos = registro._create_payments()
        else:
            pago = self.env['account.payment'].create({
                'payment_type': 'outbound', 'partner_type': 'customer', 'partner_id': self.partner_id.id,
                'amount': fila.monto_dinero, 'journal_id': diario.id, 'date': fecha,
                'memo': referencia.strip()[:200], 'currency_id': self.currency_id.id})
            pago.action_post()
            entrantes = self.sudo().transaction_ids.payment_id.filtered(
                lambda p: p.state in ('paid', 'in_process') and p.payment_type == 'inbound')
            lineas = (pago | entrantes).move_id.line_ids.filtered(
                lambda ln: ln.account_id.account_type == 'asset_receivable' and not ln.reconciled)
            if len(lineas.move_id) > 1:
                lineas.reconcile()
            pagos = pago
        fila.sudo().with_context(**{CLAVE_ESCRIBIR: ESCRIBIR}).write({
            'estado': 'devuelto', 'pago_id': pagos[:1].id, 'referencia': referencia.strip()[:200],
            'devuelto_por_id': self.env.user.id, 'devuelto_el': fields.Datetime.now()})
        return pagos

    # ------------------------------------------------------------------------------------------------------------
    # La mercancía (reusa stock.return.picking)
    # ------------------------------------------------------------------------------------------------------------

    def _dcasa_pendiente_de_devolver(self):
        """``{movimiento de salida hecho: cantidad que todavía puede volver}``."""
        self.ensure_one()
        resultado = {}
        for entrega in self._dcasa_salidas_hechas():
            for mov in entrega.move_ids.filtered(lambda m: m.state == 'done' and m.product_id.type == 'consu'):
                devuelto = sum(m.quantity for m in mov.returned_move_ids if m.state == 'done')
                resultado[mov] = max(mov.quantity - devuelto, 0.0)
        return resultado

    def _dcasa_devolver_mercancia(self, entrega, cantidades, ubicacion=None):
        """Devuelve a la bodega ``cantidades`` (``{movimiento: cantidad}``) de una entrega hecha: crea la devolución con
        el asistente de Odoo y la recibe (valida). Corre como quien pulsa (Inventario). Devuelve la devolución."""
        self.ensure_one()
        if not any(c > 1e-9 for c in cantidades.values()):
            raise UserError(self.env._('Escribe cuántas unidades vuelven a la bodega.'))
        asistente = self.env['stock.return.picking'].with_context(
            active_id=entrega.id, active_model='stock.picking').create({})
        for linea in asistente.product_return_moves:
            linea.quantity = cantidades.get(linea.move_id, 0.0)
        devolucion = self.env['stock.picking'].browse(asistente.action_create_returns()['res_id'])
        if ubicacion and ubicacion != devolucion.location_dest_id:
            devolucion.location_dest_id = ubicacion
            devolucion.move_ids.location_dest_id = ubicacion
            devolucion.move_ids.move_line_ids.location_dest_id = ubicacion
        for mov in devolucion.move_ids:
            mov.quantity = mov.product_uom_qty
        devolucion.move_ids.picked = True
        devolucion.with_context(skip_sms=True, skip_backorder=True, skip_immediate=True).button_validate()
        if devolucion.state != 'done':
            raise UserError(self.env._('No pude recibir la devolución en la bodega: revísala en Inventario.'))
        return devolucion

    # ------------------------------------------------------------------------------------------------------------
    # Nota en el pedido y aviso a Gerencia
    # ------------------------------------------------------------------------------------------------------------

    def _dcasa_nota_accion(self, titulo, motivo, lineas):
        """Una nota interna en la línea de tiempo: qué se hizo, quién, por qué y cuánto."""
        self.ensure_one()
        items = Markup('').join(Markup('<li>%s</li>') % linea for linea in lineas if linea)
        self.message_post(
            body=Markup('<p><b>%s</b> (%s)</p><p>%s %s</p><ul>%s</ul>') % (
                titulo, self.env.user.name, self.env._('Motivo:'), motivo, items),
            subtype_xmlid='mail.mt_note')

    def _dcasa_avisar_gerencia_reembolso(self, texto):
        """Una actividad para Gerencia (o quien administra) por dinero que hay que devolver. No repite la abierta."""
        self.ensure_one()
        resumen = self.env._('Reembolso pendiente')
        Usuarios = self.env['res.users'].sudo()
        destino = Usuarios
        for xmlid in ('dcasa_base.group_gerencia', 'base.group_system'):
            grupo = self.env.ref(xmlid, raise_if_not_found=False)
            if grupo:
                destino = Usuarios.search([
                    ('share', '=', False), ('active', '=', True), ('all_group_ids', 'in', grupo.ids)])
                if destino:
                    break
        orden = self.sudo()
        for usuario in destino:
            if self.env['mail.activity'].sudo().search_count([
                    ('res_model', '=', 'sale.order'), ('res_id', '=', orden.id), ('user_id', '=', usuario.id),
                    ('summary', '=', resumen)], limit=1):
                continue
            orden.activity_schedule('mail.mail_activity_data_todo', summary=resumen,
                                    note=Markup('<p>%s</p>') % texto, user_id=usuario.id)

    # ------------------------------------------------------------------------------------------------------------
    # Botones que abren un asistente
    # ------------------------------------------------------------------------------------------------------------

    def _dcasa_abrir_asistente(self, modelo, titulo, contexto=None):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': titulo, 'res_model': modelo, 'view_mode': 'form',
            'target': 'new', 'context': dict(
                contexto or {}, default_order_id=self.id,
                **{k: v for k, v in self.env.context.items() if k in ('dcasa_cantidades', 'default_motivo',
                                                                      'default_devolver_stock')})}

    def action_dcasa_cancelar_pedido(self):
        self._dcasa_exigir_equipo()
        return self._dcasa_abrir_asistente('dcasa.pedido.cancelar', self.env._('Cancelar pedido'))

    def action_dcasa_descartar_cotizacion(self):
        """«Descartar»: una cotización (borrador o enviada) se cancela de un clic, sin asistente ni motivo escrito.
        Sirve para una o para varias desde la lista. Se deshace con «Establecer como cotización» (menú Acciones). Si
        ya hay dinero cobrado por la pasarela, no se toca: ese camino es «Cancelar pedido» (con reembolso)."""
        self._dcasa_exigir_equipo()
        self._dcasa_bloquear()
        _ = self.env._
        for orden in self:
            if orden.state not in ('draft', 'sent'):
                raise UserError(_('%s ya no es una cotización: usa «Cancelar pedido» desde Acciones.', orden.name))
            if orden.locked:
                raise UserError(_('La cotización %s está bloqueada: desbloquéala primero.', orden.name))
            if orden._dcasa_dinero()['cobrado'] > TOLERANCIA:
                raise UserError(_('La cotización %s ya tiene dinero cobrado: usa «Cancelar pedido» desde Acciones '
                                  'para devolverlo.', orden.name))
        for orden in self:
            orden._action_cancel()
            orden._dcasa_nota_accion(_('Cotización descartada'), _('descartada desde el botón «Descartar».'),
                                     [_('Se puede recuperar con «Establecer como cotización» (menú Acciones).')])
        return True

    def action_dcasa_devolver_stock(self):
        self._dcasa_exigir_equipo()
        return self._dcasa_abrir_asistente('dcasa.pedido.devolver', self.env._('Devolver al stock'))

    def action_dcasa_reembolsar(self):
        self._dcasa_exigir_equipo()
        exigir_gerencia(self.env, mensaje_reembolso(self.env))
        return self._dcasa_abrir_asistente('dcasa.pedido.reembolsar', self.env._('Reembolsar'))

    def action_dcasa_marcar_pagado(self):
        self._dcasa_exigir_equipo()
        exigir_cobro(self.env)
        return self._dcasa_abrir_asistente('dcasa.pedido.pagar', self.env._('Marcar como pagado'))

    def action_dcasa_registrar_devuelto(self):
        self._dcasa_exigir_equipo()
        exigir_gerencia(self.env, mensaje_reembolso(self.env))
        return self._dcasa_abrir_asistente('dcasa.pedido.devuelto', self.env._('Dinero devuelto'))

    # ------------------------------------------------------------------------------------------------------------
    # Duplicar y Crear factura (sin asistente: una sola pregunta de confirmación en el botón)
    # ------------------------------------------------------------------------------------------------------------

    def action_dcasa_duplicar(self):
        """Copia el pedido a un borrador NUEVO: mismas líneas y cliente, sin cobros, facturas, entregas, marcas de
        contra entrega ni abono. Avisa si algún precio cambió."""
        self.ensure_one()
        self._dcasa_exigir_equipo()
        self.env['sale.order'].check_access('create')
        nueva = self.copy()
        cambiados = []
        for linea in nueva.order_line.filtered(lambda ln: not ln.display_type and ln.product_id):
            hoy = linea._get_pricelist_price()
            if abs(hoy - linea.price_unit) > 0.005:
                cambiados.append(self.env._(
                    '%(producto)s: el pedido tenía %(antes)s y la lista de precios de hoy dice %(ahora)s',
                    producto=linea.product_id.display_name, antes=monto(linea.price_unit), ahora=monto(hoy)))
        self._dcasa_nota_accion(
            self.env._('Se duplicó este pedido'), self.env._('Duplicado a %s.', nueva.name), [])
        nueva._dcasa_nota_accion(
            self.env._('Nació de duplicar %s', self.name), self.env._('Es un borrador nuevo: sin cobros, factura ni '
                                                                      'entrega.'),
            [self.env._('Precios que cambiaron: %s', '; '.join(cambiados)) if cambiados else ''])
        return {'type': 'ir.actions.act_window', 'res_model': 'sale.order', 'res_id': nueva.id,
                'view_mode': 'form', 'target': 'current'}

    def action_dcasa_crear_factura(self):
        """Crea la factura en BORRADOR de todo lo pendiente y la abre. No la publica: eso es un paso aparte (con su
        aviso fiscal). Dos pulsaciones hacen una sola factura."""
        self.ensure_one()
        self._dcasa_exigir_equipo()
        self.env['account.move'].check_access('create')
        self._dcasa_tomar()
        orden = self
        if orden.state != 'sale':
            raise UserError(self.env._('El pedido %s no está confirmado: solo se factura un pedido confirmado.',
                                       orden.name))
        if not orden.order_line.filtered(lambda ln: not ln.display_type):
            raise UserError(self.env._('El pedido %s no tiene líneas.', orden.name))
        borrador = orden.invoice_ids.filtered(lambda f: f.move_type == 'out_invoice' and f.state == 'draft')
        if borrador:
            raise UserError(self.env._(
                'El pedido %(pedido)s ya tiene la factura %(factura)s en borrador: ábrela y publícala.',
                pedido=orden.name, factura=borrador[0].name))
        if orden.invoice_status != 'to invoice':
            raise UserError(self.env._('El pedido %s ya está facturado del todo: no hay nada pendiente.', orden.name))
        factura = orden._create_invoices(final=True)
        orden._dcasa_nota_accion(
            self.env._('Se creó la factura en borrador'), self.env._('Factura a partir del pedido.'),
            [self.env._('Factura %(factura)s por %(total)s. Falta publicarla.', factura=factura.name or '',
                        total=monto(factura.amount_total))])
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move', 'res_id': factura[:1].id,
                'view_mode': 'form', 'target': 'current'}
