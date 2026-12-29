"""Transportistas y control del efectivo de las entregas contra entrega (pedido de la persona dueña, 2026-11-29:
«repartidores propios y externos, así como la posibilidad de integrar APIs de Servientrega y DHL entre otros»).

* ``dcasa.transportista``: quien lleva una entrega (un repartidor propio, un repartidor externo o una empresa de
  mensajería). Texto neutro: no se decide vehículo ni punto de salida. Cada uno tiene un enlace secreto
  (``/repartidor/<secreto>``, ``dcasa_ubicacion``) que solo muestra SUS entregas y lo mínimo del cliente.
* La entrega (``stock.picking`` de salida) guarda su transportista y, para una empresa externa, la guía escrita a mano.
* ``dcasa.efectivo.movimiento``: el LIBRO del efectivo por entrega y por transportista (cobrado al cliente y entregado
  a la empresa). No se edita ni se borra: se corrige con un asiento contrario y su motivo. Solo Caja y Gerencia lo
  escriben. **No marca nada como pagado**: la factura pagada (el cobro que registra una persona) sigue siendo lo que
  da los puntos y las comisiones.
* Cuentas por entrega: debía cobrar = total del pedido menos lo ya cobrado FUERA del libro (factura pagada o pasarela,
  la misma cuenta que «Cobrar al entregar»; lo que ya está en el libro no se resta dos veces); cobrado = lo
  anotado en el libro; diferencia = debía - cobrado; entregado a la empresa = lo anotado; pendiente de rendir =
  cobrado - entregado.
  Las cifras solo las leen Caja, Gerencia y administradores (también por RPC). Un cobro mayor que lo que se debía cobrar
  pide un motivo; el libro toma la fila de la entrega (``FOR UPDATE``) para que dos personas a la vez no se pasen.
* Integraciones por API (Servientrega, DHL…): NO hay conectores. ``proveedor_api`` y los tres ganchos
  ``_api_crear_guia``, ``_api_rastrear`` y ``_api_leer_liquidacion`` son el punto de extensión (docs/ENVIOS.md).
"""
import math
import secrets

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

PERMITE_ESCRIBIR = 'website_dcasa_efectivo_escribir'
PERMITE_SECRETO = 'website_dcasa_transportista_secreto'
ESCRIBIR = object()      # por RPC el contexto es JSON: este objeto nunca llega
GRUPOS_EFECTIVO = 'dcasa_base.group_caja,base.group_system'   # Gerencia trae Caja
TIPOS = [('cobrado', 'Cobrado al cliente'), ('entregado', 'Entregado a la empresa')]


def es_de_caja(usuario):
    return usuario.has_group('dcasa_base.group_caja') or usuario.has_group('base.group_system')


def _tomar_filas(registros):
    """Toma las filas para esta operación (dos personas a la vez no se pasan de lo cobrado ni corrigen dos veces) y
    vuelve a leer lo último de la base."""
    if not registros.ids:
        return
    registros.flush_recordset()
    registros.env.cr.execute(f'SELECT id FROM {registros._table} WHERE id IN %s ORDER BY id FOR UPDATE',
                             (tuple(registros.ids),))
    registros.invalidate_recordset()


class Transportista(models.Model):
    _name = 'dcasa.transportista'
    _description = 'Transportista (repartidor o empresa de mensajería)'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char('Nombre', required=True, tracking=True)
    tipo = fields.Selection(
        [('propio', 'Repartidor propio'), ('externo', 'Repartidor externo'), ('empresa', 'Empresa de mensajería')],
        'Tipo', required=True, default='propio', tracking=True)
    celular = fields.Char('Celular')
    active = fields.Boolean('Activo', default=True, tracking=True)
    proveedor_api = fields.Selection(
        [('ninguno', 'Sin conexión (guía escrita a mano)')], 'Conexión por API', default='ninguno', required=True,
        help='Punto de extensión: un módulo futuro agrega aquí su empresa (Servientrega, DHL…). Hoy no hay ningún '
             'conector: la guía o el número de rastreo se escriben a mano en la entrega.')
    notas = fields.Text('Notas')
    token = fields.Char(
        'Secreto del enlace', readonly=True, copy=False, index=True, groups=GRUPOS_EFECTIVO,
        help='Solo lo genera el servidor (al crear o con «Crear un enlace nuevo»); no se escribe por RPC.')
    enlace = fields.Char('Enlace del repartidor', compute='_compute_enlace',
                         groups='dcasa_base.group_caja,base.group_system')
    entrega_ids = fields.One2many('stock.picking', 'dcasa_transportista_id', 'Entregas')
    movimiento_ids = fields.One2many('dcasa.efectivo.movimiento', 'transportista_id', 'Libro del efectivo',
                                     groups=GRUPOS_EFECTIVO)
    debia = fields.Float('Debía cobrar', compute='_compute_cuentas', digits=(16, 2), groups=GRUPOS_EFECTIVO)
    cobrado = fields.Float('Cobrado', compute='_compute_cuentas', digits=(16, 2), groups=GRUPOS_EFECTIVO)
    entregado = fields.Float('Entregado a la empresa', compute='_compute_cuentas', digits=(16, 2),
                             groups=GRUPOS_EFECTIVO)
    diferencia = fields.Float('Diferencia', compute='_compute_cuentas', digits=(16, 2), groups=GRUPOS_EFECTIVO)
    pendiente = fields.Float('Pendiente de rendir', compute='_compute_cuentas', search='_search_pendiente',
                             digits=(16, 2), groups=GRUPOS_EFECTIVO)

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [{k: v for k, v in vals.items() if k != 'token'} for vals in vals_list]
        transportistas = super().create(vals_list)
        for transportista in transportistas:
            transportista._poner_secreto_nuevo()
        return transportistas

    def write(self, vals):
        if 'token' in vals and self.env.context.get(PERMITE_SECRETO) is not ESCRIBIR:
            raise UserError(self.env._('El secreto del enlace lo genera el sistema: usa «Crear un enlace nuevo».'))
        return super().write(vals)

    def _poner_secreto_nuevo(self):
        """Único camino para escribir el secreto del enlace (por RPC el contexto es JSON: el permiso no llega)."""
        for transportista in self:
            transportista.sudo().with_context(**{PERMITE_SECRETO: ESCRIBIR}).write(
                {'token': secrets.token_urlsafe(24)})

    @api.depends('token')
    def _compute_enlace(self):
        base = (self.env['ir.config_parameter'].sudo().get_param('web.base.url') or '').rstrip('/')
        for transportista in self:
            transportista.enlace = f'{base}/repartidor/{transportista.sudo().token}' if transportista.token else False

    def action_nuevo_enlace(self):
        """Cambia el secreto: el enlace anterior deja de servir (si se filtró o el repartidor ya no trabaja)."""
        if not es_de_caja(self.env.user):
            raise AccessError(self.env._('Solo Caja o Gerencia cambian el enlace del repartidor.'))
        self._poner_secreto_nuevo()
        return True

    def _entregas_con_efectivo(self):
        self.ensure_one()
        return self.sudo().entrega_ids.filtered(
            lambda p: p.state != 'cancel' and p.picking_type_code == 'outgoing' and p.sale_id.dcasa_contra_entrega)

    @api.depends('entrega_ids.state', 'movimiento_ids.monto', 'movimiento_ids.tipo')
    def _compute_cuentas(self):
        for transportista in self:
            entregas = transportista._entregas_con_efectivo()
            debia = sum(orden._dcasa_debia_en_efectivo() for orden in entregas.sale_id)
            movimientos = transportista.sudo().movimiento_ids
            cobrado = sum(movimientos.filtered(lambda m: m.tipo == 'cobrado').mapped('monto'))
            entregado = sum(movimientos.filtered(lambda m: m.tipo == 'entregado').mapped('monto'))
            transportista.debia = debia
            transportista.cobrado = cobrado
            transportista.entregado = entregado
            transportista.diferencia = debia - cobrado
            transportista.pendiente = cobrado - entregado

    @api.model
    def _search_pendiente(self, operator, value):
        """Para el filtro «Pendiente de rendir»: transportistas con cobrado - entregado distinto de cero."""
        if not self.env.su and not es_de_caja(self.env.user):
            raise AccessError(self.env._('Las cifras del efectivo las ven solo Caja, Gerencia y administradores.'))
        if operator not in ('>', '!=', '>=') or value not in (0, 0.0, False):
            raise UserError(self.env._('El filtro solo sabe buscar «pendiente de rendir» (mayor que cero).'))
        self.env.flush_all()
        self.env.cr.execute("""
            SELECT transportista_id FROM dcasa_efectivo_movimiento GROUP BY transportista_id
            HAVING SUM(CASE WHEN tipo = 'cobrado' THEN monto ELSE -monto END) > 0.004""")
        return [('id', 'in', [fila[0] for fila in self.env.cr.fetchall()])]

    # --- Puntos de extensión para las empresas con API (hoy ninguna) ------------------------------------------

    def _api_sin_conector(self):
        self.ensure_one()
        if self.proveedor_api == 'ninguno':
            raise UserError(self.env._(
                '%s no tiene conexión por API: escribe la guía o el número de rastreo a mano en la entrega.',
                self.name))
        raise UserError(self.env._('No hay un conector instalado para «%s».', self.proveedor_api))

    def _api_crear_guia(self, entrega):
        """Gancho: un módulo futuro lo sobreescribe (según ``proveedor_api``) para crear la guía de ``entrega`` en la
        empresa y devolver ``{'guia': str, 'rastreo_url': str|None}``. Aquí no hay ninguno."""
        return self._api_sin_conector()

    def _api_rastrear(self, entrega):
        """Gancho: devuelve ``{'estado': str, 'detalle': str|None}`` del envío de ``entrega``. Aquí no hay ninguno."""
        return self._api_sin_conector()

    def _api_leer_liquidacion(self, desde=None, hasta=None):
        """Gancho: devuelve la lista de ``{'guia': str, 'cobrado': float, 'liquidado': float|None}`` que la empresa
        informa. Solo LEE: lo que se anota en el libro lo decide una persona. Aquí no hay ninguno."""
        return self._api_sin_conector()


class EfectivoMovimiento(models.Model):
    _name = 'dcasa.efectivo.movimiento'
    _description = 'Libro del efectivo de las entregas (no se edita ni se borra)'
    _order = 'id desc'

    picking_id = fields.Many2one('stock.picking', 'Entrega', required=True, readonly=True, index=True,
                                 ondelete='restrict')
    order_id = fields.Many2one('sale.order', 'Pedido', related='picking_id.sale_id', store=True, index=True)
    transportista_id = fields.Many2one('dcasa.transportista', 'Transportista', required=True, readonly=True,
                                       index=True, ondelete='restrict')
    tipo = fields.Selection(TIPOS, 'Qué es', required=True, readonly=True)
    monto = fields.Float('Monto', required=True, readonly=True, digits=(16, 2),
                         help='Positivo; una corrección lleva el mismo monto en negativo.')
    motivo = fields.Char('Motivo o nota', readonly=True)
    ya_cobrado_fuera = fields.Float(
        'Ya cobrado por otra vía', readonly=True, digits=(16, 2), copy=False,
        help='Técnico: lo que ya estaba cobrado fuera de este libro (un pago parcial en la factura, el abono en '
             'línea) cuando se anotó el efectivo. Ese dinero no es el efectivo de la entrega.')
    reversa_id = fields.Many2one('dcasa.efectivo.movimiento', 'Corrige a', readonly=True, ondelete='restrict')
    _reversa_unica = models.Constraint(
        'UNIQUE(reversa_id)', 'Ese movimiento ya tiene su asiento contrario: no se corrige dos veces.')
    corregido = fields.Boolean('Ya corregido', compute='_compute_corregido')
    registro_id = fields.Many2one('res.users', 'Lo registró', required=True, readonly=True,
                                  default=lambda self: self.env.user)
    fecha = fields.Datetime('Cuándo', required=True, readonly=True, default=fields.Datetime.now)

    def _compute_corregido(self):
        corregidos = set(self.sudo().search([('reversa_id', 'in', self.ids)]).reversa_id.ids)
        for movimiento in self:
            movimiento.corregido = movimiento.id in corregidos

    def write(self, vals):
        if self.env.context.get(PERMITE_ESCRIBIR) is not ESCRIBIR:
            raise UserError(self.env._('El libro del efectivo no se edita: corrígelo con un asiento contrario.'))
        return super().write(vals)

    def unlink(self):
        raise UserError(self.env._('El libro del efectivo no se borra: corrígelo con un asiento contrario.'))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise AccessError(self.env._('El libro del efectivo se escribe con «Registrar» en la entrega.'))
        return super().create(vals_list)

    @api.model
    def _exigir_caja(self):
        if not es_de_caja(self.env.user):
            raise AccessError(self.env._('Solo Caja o Gerencia registran el efectivo de las entregas.'))

    @api.model
    def _registrar(self, entrega, tipo, monto, motivo=None):
        """Anota en el libro lo cobrado o lo entregado a la empresa. Solo Caja o Gerencia. Nunca marca pagado."""
        self._exigir_caja()
        entrega = entrega.sudo()
        if tipo not in dict(TIPOS):
            raise UserError(self.env._('Tipo de movimiento desconocido.'))
        if entrega.picking_type_code != 'outgoing' or not entrega.sale_id.dcasa_contra_entrega:
            raise UserError(self.env._('Solo se anota el efectivo de las entregas contra entrega.'))
        if not entrega.dcasa_transportista_id:
            raise UserError(self.env._('Primero asigna quién lleva la entrega.'))
        if not isinstance(monto, (int, float)) or isinstance(monto, bool) \
                or not math.isfinite(monto) or monto <= 0:
            raise UserError(self.env._('El monto tiene que ser mayor que cero.'))
        monto = round(float(monto), 2)
        _tomar_filas(entrega)   # nadie más anota en esta entrega mientras se revisa lo cobrado y lo entregado
        anulada = entrega.state == 'cancel' or entrega.sale_id.state == 'cancel'
        if anulada and tipo == 'cobrado':
            raise UserError(self.env._('La entrega está anulada: ya no se anota efectivo cobrado.'))
        if tipo == 'entregado' and monto > entrega.dcasa_efectivo_cobrado + 0.004 - entrega.dcasa_efectivo_entregado:
            raise UserError(self.env._('No se puede entregar a la empresa más de lo que se cobró.'))
        if tipo == 'cobrado' and not (motivo or '').strip():
            debia = entrega.sale_id._dcasa_debia_en_efectivo()
            if entrega.dcasa_efectivo_cobrado + monto > debia + 0.004:
                raise UserError(self.env._(
                    'Con esto el cobrado pasaría de lo que se debía cobrar (%(debia).2f): escribe en la nota por qué.',
                    debia=debia))
        orden = entrega.sale_id
        movimiento = self.sudo().with_context(**{PERMITE_ESCRIBIR: ESCRIBIR}).create({
            'ya_cobrado_fuera': orden._dcasa_cobrado_fuera_del_libro() if tipo == 'cobrado' else 0.0,
            'picking_id': entrega.id, 'transportista_id': entrega.dcasa_transportista_id.id, 'tipo': tipo,
            'monto': monto, 'motivo': (motivo or '').strip()[:200] or False, 'registro_id': self.env.user.id})
        return movimiento.with_context(**{PERMITE_ESCRIBIR: False})   # quien lo recibe no hereda el permiso

    def action_corregir(self, motivo=None):
        """Un asiento contrario (mismo monto en negativo) con su motivo. Cada movimiento se corrige una sola vez."""
        self._exigir_caja()
        motivo = (motivo or self.env.context.get('motivo') or '').strip()
        if not motivo:
            raise UserError(self.env._('Escribe el motivo de la corrección.'))
        _tomar_filas(self.sudo().picking_id)
        self.invalidate_recordset()
        for movimiento in self.sudo():
            if movimiento.reversa_id or movimiento.monto <= 0:
                raise UserError(self.env._('Solo se corrige un movimiento original, no una corrección.'))
            if movimiento.corregido:
                raise UserError(self.env._('Ese movimiento ya se corrigió.'))
            contrario = self.sudo().with_context(**{PERMITE_ESCRIBIR: ESCRIBIR}).create({
                'picking_id': movimiento.picking_id.id, 'transportista_id': movimiento.transportista_id.id,
                'tipo': movimiento.tipo, 'monto': -movimiento.monto, 'reversa_id': movimiento.id,
                'motivo': motivo[:200], 'registro_id': self.env.user.id})
            if contrario.tipo == 'cobrado' and movimiento.picking_id.dcasa_efectivo_entregado > \
                    movimiento.picking_id.dcasa_efectivo_cobrado:
                raise UserError(self.env._('Corregir ese cobro dejaría más entregado que cobrado: corrige antes la '
                                           'entrega a la empresa.'))
        return True


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    dcasa_transportista_id = fields.Many2one('dcasa.transportista', 'Transportista', index='btree_not_null',
                                             tracking=True, copy=False)
    dcasa_guia = fields.Char('Guía o número de rastreo', copy=False,
                             help='Para una empresa de mensajería: la guía, escrita a mano.')
    dcasa_efectivo_debia = fields.Float('Debía cobrar', compute='_compute_efectivo', digits=(16, 2),
                                        groups=GRUPOS_EFECTIVO)
    dcasa_efectivo_cobrado = fields.Float('Cobrado', compute='_compute_efectivo', digits=(16, 2),
                                          groups=GRUPOS_EFECTIVO)
    dcasa_efectivo_entregado = fields.Float('Entregado a la empresa', compute='_compute_efectivo', digits=(16, 2),
                                            groups=GRUPOS_EFECTIVO)
    dcasa_efectivo_diferencia = fields.Float('Diferencia', compute='_compute_efectivo', digits=(16, 2),
                                             groups=GRUPOS_EFECTIVO)
    dcasa_efectivo_pendiente = fields.Float('Pendiente de rendir', compute='_compute_efectivo', digits=(16, 2),
                                            groups=GRUPOS_EFECTIVO)
    dcasa_efectivo_ids = fields.One2many('dcasa.efectivo.movimiento', 'picking_id', 'Libro del efectivo',
                                         groups=GRUPOS_EFECTIVO)

    @api.depends('dcasa_efectivo_ids.monto', 'dcasa_efectivo_ids.tipo', 'sale_id.amount_total',
                 'sale_id.dcasa_contra_entrega', 'sale_id.invoice_ids.state', 'sale_id.invoice_ids.amount_residual',
                 'sale_id.transaction_ids.state')
    def _compute_efectivo(self):
        for entrega in self:
            orden = entrega.sudo().sale_id
            movimientos = entrega.sudo().dcasa_efectivo_ids
            debia = orden._dcasa_debia_en_efectivo() if orden.dcasa_contra_entrega else 0.0
            cobrado = sum(movimientos.filtered(lambda m: m.tipo == 'cobrado').mapped('monto'))
            entregado = sum(movimientos.filtered(lambda m: m.tipo == 'entregado').mapped('monto'))
            entrega.dcasa_efectivo_debia = debia
            entrega.dcasa_efectivo_cobrado = cobrado
            entrega.dcasa_efectivo_entregado = entregado
            entrega.dcasa_efectivo_diferencia = debia - cobrado
            entrega.dcasa_efectivo_pendiente = cobrado - entregado

    def write(self, vals):
        if 'dcasa_transportista_id' in vals:
            for entrega in self.filtered(lambda p: p._dcasa_efectivo_vivo()
                                         and p.dcasa_transportista_id.id != vals['dcasa_transportista_id']):
                raise UserError(self.env._(
                    'La entrega %s ya tiene efectivo anotado con su transportista: corrige primero el libro.',
                    entrega.name))
        return super().write(vals)

    def _dcasa_efectivo_vivo(self):
        """¿Hay efectivo de esta entrega que alguien cobró o entregó? Lo anotado por error y ya corregido no cuenta."""
        self.ensure_one()
        libro = self.sudo().dcasa_efectivo_ids
        return any(abs(sum(libro.filtered(lambda m, t=tipo: m.tipo == t).mapped('monto'))) > 0.004
                   for tipo in ('cobrado', 'entregado'))

    def action_dcasa_registrar_efectivo(self):
        self.ensure_one()
        self.env['dcasa.efectivo.movimiento']._exigir_caja()
        return {'type': 'ir.actions.act_window', 'name': self.env._('Registrar efectivo'),
                'res_model': 'dcasa.efectivo.registrar', 'view_mode': 'form', 'target': 'new',
                'context': {'default_picking_id': self.id}}


class EfectivoRegistrar(models.TransientModel):
    _name = 'dcasa.efectivo.registrar'
    _description = 'Registrar cobrado o entregado a la empresa'

    picking_id = fields.Many2one('stock.picking', 'Entrega', required=True)
    tipo = fields.Selection(TIPOS, 'Qué registras', required=True, default='cobrado')
    monto = fields.Float('Monto', required=True, digits=(16, 2))
    motivo = fields.Char('Nota')
    registrado = fields.Boolean('Ya se registró', readonly=True)

    def action_registrar(self):
        self.ensure_one()
        _tomar_filas(self)   # dos clics a la vez: el segundo espera y ve que ya se registró
        if self.registrado:
            raise UserError(self.env._('Ese movimiento ya se registró: cierra la ventana y revisa el libro.'))
        self.env['dcasa.efectivo.movimiento']._registrar(self.picking_id, self.tipo, self.monto, self.motivo)
        self.registrado = True
        return {'type': 'ir.actions.act_window_close'}


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _dcasa_efectivo_en_libro(self):
        self.ensure_one()
        return sum(self.env['dcasa.efectivo.movimiento'].sudo().search(
            [('order_id', '=', self.id), ('tipo', '=', 'cobrado')]).mapped('monto'))

    def _dcasa_debia_en_efectivo(self):
        """Lo que se debía cobrar en efectivo de un pedido contra entrega: el total menos lo ya cobrado FUERA del libro
        (factura pagada o pasarela: la misma cuenta de ``_dcasa_ya_cobrado`` que usa «Cobrar al entregar»). Lo que el
        propio libro ya anotó no se resta: si Caja registra la factura pagada con el efectivo de la entrega, ese dinero
        no se cuenta dos veces."""
        self.ensure_one()
        orden = self.sudo()
        return max(orden.currency_id.round(orden.amount_total - orden._dcasa_cobrado_fuera_del_libro()), 0.0)

    def _dcasa_cobrado_fuera_del_libro(self):
        """Lo cobrado que NO es el efectivo del libro. El efectivo puede estar en lo pagado de la factura (Caja lo
        registra al recibirlo), nunca dentro de lo de la pasarela. Lo que la factura ya tenía pagado ANTES de anotar el
        efectivo tampoco puede ser ese efectivo: por eso cada movimiento lo guarda (``ya_cobrado_fuera``). Sin eso, un
        abono de 30 en la factura y 70 en efectivo volvían a pedir 30."""
        self.ensure_one()
        orden = self.sudo()
        en_facturas, en_pasarela = orden._dcasa_cobrado_por_via()
        cobrados = self.env['dcasa.efectivo.movimiento'].sudo().search(
            [('order_id', '=', orden.id), ('tipo', '=', 'cobrado')])
        vivos = cobrados.filtered(lambda m: m.monto > 0 and not m.corregido)
        antes = max(vivos.mapped('ya_cobrado_fuera'), default=0.0)
        return max(en_pasarela, en_facturas - sum(cobrados.mapped('monto')), min(antes, en_facturas))
