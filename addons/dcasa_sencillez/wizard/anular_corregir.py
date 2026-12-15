# ruff: noqa: E501
"""Anular o corregir: «me equivoqué» y «el cliente ya no lo quiere» con UN solo botón, sin elegir entre «cancelar»,
«nota de crédito», «revertir» ni «restablecer a borrador».

El camino lo elige el estado real del pedido (la persona no tiene que saberlo):

* **Todavía no se entregó nada** (cotización, pedido, factura en borrador o ya publicada, con o sin cobro): se usa
  «Cancelar pedido» de ``dcasa_pedidos`` (nota de crédito completa si hay factura publicada, reembolso pendiente si hay
  dinero cobrado).
* **Ya se entregó**: se devuelve TODO (producto a la bodega, nota de crédito completa y, si hubo dinero, reembolso), con
  el mismo motor de «Devolver o cambiar». Aquí el envío SÍ se devuelve: la venta se deshace completa.
* **Rehacerla bien**: si la persona lo pide, al terminar queda abierta una cotización nueva con lo mismo, lista para
  corregir (cliente, precio o producto) y volver a facturar.

Nada se borra: una factura publicada nunca se elimina, se corrige con nota de crédito, y queda escrito quién, cuándo y por qué.
"""
from odoo import api, fields, models
from odoo.addons.dcasa_pedidos.models.reembolso import TOLERANCIA
from odoo.exceptions import UserError


class AnularCorregir(models.TransientModel):
    _name = 'dcasa.anular.corregir'
    _inherit = ['dcasa.sencillez.comun']
    _description = 'Anular o corregir una venta'

    def _compute_display_name(self):
        # Sin campo «name», Odoo pinta «modelo,id» como título del registro (test_titulos_ventanas).
        for registro in self:
            registro.display_name = self.env._('Anular o corregir')

    order_id = fields.Many2one('sale.order', '¿Cuál venta?', domain="[('state', 'in', ('draft', 'sent', 'sale'))]",
                               ondelete='cascade')
    que_pasa = fields.Selection(
        [('equivocacion', 'Me equivoqué al hacerla'), ('ya_no_quiere', 'El cliente ya no la quiere')],
        '¿Qué pasó?', default='equivocacion', required=True)
    rehacer = fields.Boolean('Quiero rehacerla bien', default=False,
                             help='Al terminar queda abierta una cotización nueva con lo mismo, para corregirla.')
    nota = fields.Char('Cuéntanos qué pasó')
    dinero_cuando = fields.Selection(
        [('despues', 'Después: queda como «Reembolso pendiente»'), ('ahora', 'Ahora: ya le devolví el dinero')],
        'Si el cliente ya pagó', default='despues', required=True)
    diario_id = fields.Many2one('account.journal', '¿De dónde salió el dinero?',
                                domain="[('type', 'in', ('bank', 'cash'))]")
    referencia = fields.Char('Referencia (recibo, Yappy o banco)')
    camino = fields.Selection(
        [('nada', 'Elegir la venta'), ('cancelar', 'Cancelar'), ('devolver', 'Devolver todo')],
        compute='_compute_resumen')
    necesita_dinero = fields.Boolean(compute='_compute_resumen')
    puede_confirmar = fields.Boolean(compute='_compute_puede')
    estado = fields.Selection([('nuevo', 'Por confirmar'), ('hecho', 'Hecho')], default='nuevo', readonly=True)
    bloqueo = fields.Text('No se puede', compute='_compute_resumen')
    resumen = fields.Html('Qué va a pasar', compute='_compute_resumen', sanitize=False)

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
        if orden.exists():
            orden.check_access('read')
            valores['order_id'] = orden.id
        return valores

    @api.depends_context('uid')
    def _compute_puede(self):
        gerencia = self.env.user._dcasa_es_gerencia() or self.env.su
        for a in self:
            a.puede_confirmar = bool(gerencia)

    # ------------------------------------------------------------------------------------------------------------
    # Qué camino y qué va a pasar
    # ------------------------------------------------------------------------------------------------------------

    def _cancelador(self):
        """El asistente de «Cancelar pedido» con lo mismo que esta pantalla, sin guardar (solo para mirar el plan)."""
        self.ensure_one()
        return self.env['dcasa.pedido.cancelar'].new({
            'order_id': self.order_id.id, 'motivo': self._motivo_texto(), 'dinero_cuando': self.dinero_cuando,
            'diario_id': self.diario_id.id, 'referencia': self.referencia})

    def _motivo_texto(self):
        self.ensure_one()
        etiqueta = dict(self._fields['que_pasa']._description_selection(self.env)).get(self.que_pasa, '')
        return ' — '.join(p for p in (etiqueta, (self.nota or '').strip()) if p)

    def _entrega_hecha(self):
        return bool(self.order_id.sudo()._dcasa_salidas_hechas())

    @api.depends('order_id', 'que_pasa', 'nota', 'dinero_cuando', 'diario_id', 'referencia')
    def _compute_resumen(self):
        for a in self:
            a.camino, a.necesita_dinero = 'nada', False
            a.bloqueo, renglones = a._armar()
            a.resumen = a._html(renglones)

    def _armar(self):  # noqa: PLR0911, PLR0912
        self.ensure_one()
        _ = self.env._
        o = self.order_id.sudo()
        if not o:
            self.camino = 'nada'
            return _('Elige la venta que quieres anular o corregir.'), []
        if o.state == 'cancel':
            return _('La venta %s ya está anulada.', o.name), []
        if o.state not in ('draft', 'sent', 'sale'):
            return _('La venta %s no se puede anular en este estado.', o.name), []
        if self._entrega_hecha():
            return self._armar_con_entrega(o)
        plan = self._cancelador()._plan()
        self.camino = 'cancelar'
        self.necesita_dinero = plan['dinero'] > TOLERANCIA
        if plan['bloqueo']:
            return plan['bloqueo'], []
        if len((self.nota or '').strip()) < 3:
            return _('Cuéntanos qué pasó: queda escrito en la venta.'), []
        if self.necesita_dinero and self.dinero_cuando == 'ahora' \
                and (not self.diario_id or not (self.referencia or '').strip()):
            return _('Para decir que ya le devolviste el dinero escribe de dónde salió y la referencia.'), []
        _bloqueo, lineas = self._cancelador()._armar()
        return '', self._con_rehacer(lineas)

    def _armar_con_entrega(self, o):
        _ = self.env._
        self.camino = 'devolver'
        if len((self.nota or '').strip()) < 3:
            return _('Cuéntanos qué pasó: queda escrito en la venta.'), []
        devolucion = self._devolucion_virtual()
        if not devolucion.factura_id:
            return _('La venta %s ya salió de la bodega pero no tiene factura publicada. Pídele a Gerencia que la '
                     'revise.', o.name), []
        bloqueo, lineas = devolucion._armar()
        if bloqueo:
            return bloqueo, []
        self.necesita_dinero = devolucion._dinero_a_devolver() > TOLERANCIA
        lineas = [_('Esta venta ya se entregó: se devuelve TODO (producto a la bodega, nota de crédito completa y, si el '
                    'cliente pagó, su dinero).')] + lineas
        return '', self._con_rehacer(lineas)

    def _con_rehacer(self, lineas):
        if self.rehacer:
            return list(lineas) + [self.env._('Al terminar queda abierta una cotización nueva con lo mismo para '
                                              'corregirla.')]
        return list(lineas)

    def _devolucion_virtual(self):
        """La devolución completa de esta venta, armada pero sin guardar (para ver qué haría)."""
        self.ensure_one()
        orden = self.order_id.sudo()
        factura = orden._dcasa_facturas_publicadas().filtered(lambda f: orden._dcasa_resto_de(f) > TOLERANCIA)[:1]
        devolucion = self.env['dcasa.devolver.cambiar'].new({
            'order_id': orden.id, 'factura_id': factura.id, 'resultado': 'dinero', 'nota': self._motivo_texto(),
            'incluir_envio': True, 'devolver_stock': True, 'dinero_cuando': self.dinero_cuando,
            'diario_id': self.diario_id.id, 'referencia': self.referencia})
        devolucion._compute_lineas()
        for linea in devolucion.linea_ids:
            linea.cantidad = linea.pendiente
        devolucion._compute_totales()
        return devolucion

    # ------------------------------------------------------------------------------------------------------------
    # Botones
    # ------------------------------------------------------------------------------------------------------------

    def action_pedir_a_gerencia(self):
        self.ensure_one()
        _ = self.env._
        orden = self.order_id
        if not orden:
            raise UserError(_('Elige la venta primero.'))
        orden._dcasa_exigir_equipo()
        if len((self.nota or '').strip()) < 3:
            raise UserError(_('Cuéntanos qué pasó: Gerencia lo necesita para decidir.'))
        orden._dcasa_nota_accion(_('Se pidió anular o corregir'), self._motivo_texto(),
                                 [_('Quiere rehacerla bien.') if self.rehacer else ''])
        self._avisar_gerencia(orden, _('%(quien)s pide anular o corregir la venta %(pedido)s. %(motivo)s',
                                       quien=self.env.user.name, pedido=orden.name, motivo=self._motivo_texto()))
        return self._aviso_listo(_('Listo'), _('Le avisamos a Gerencia: la venta %s queda con la nota.', orden.name))

    def action_confirmar(self):
        self.ensure_one()
        _ = self.env._
        if self.estado == 'hecho':
            raise UserError(_('Esto ya se hizo. Cierra esta ventana y mira la venta.'))
        orden = self.order_id
        orden._dcasa_exigir_equipo()
        bloqueo, _renglones = self._armar()
        if bloqueo:
            raise UserError(bloqueo)
        texto = self._motivo_texto()
        if self.camino == 'cancelar':
            # «Cancelar pedido» ya sabe pedir Gerencia cuando hay factura publicada o dinero; el mensaje es el suyo.
            self.env['dcasa.pedido.cancelar'].create({
                'order_id': orden.id, 'motivo': texto, 'dinero_cuando': self.dinero_cuando,
                'diario_id': self.diario_id.id, 'referencia': self.referencia}).action_confirmar()
        else:
            facturas = orden.sudo()._dcasa_facturas_publicadas().filtered(
                lambda f: orden.sudo()._dcasa_resto_de(f) > TOLERANCIA)
            for factura in facturas:
                devolucion = self.env['dcasa.devolver.cambiar'].create({
                    'order_id': orden.id, 'factura_id': factura.id, 'resultado': 'dinero', 'nota': texto,
                    'incluir_envio': True, 'devolver_stock': True, 'dinero_cuando': self.dinero_cuando,
                    'diario_id': self.diario_id.id, 'referencia': self.referencia})
                for linea in devolucion.linea_ids:
                    linea.write({'devolver': True, 'cantidad': linea.pendiente})
                devolucion.action_confirmar()
        self.write({'estado': 'hecho'})
        if self.rehacer:
            return orden.action_dcasa_duplicar()
        return self._abrir_pedido(orden)
