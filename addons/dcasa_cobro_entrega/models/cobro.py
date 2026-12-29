"""``dcasa.cobro.entrega``: el LIBRO de los intentos de cobro del repartidor con Yappy o tarjeta.

Una fila por intento: quién (el transportista de la cookie), cuándo, método, monto y estado. **La verdad del dinero
vive en la transacción de pago** (``payment.transaction``); el estado de aquí SIGUE al de la transacción y solo lo
escribe ``_sincronizar()`` (una sola puerta, bajo el candado de la fila). Nadie lo escribe a mano ni por RPC, y el
libro no se edita ni se borra.

Estados: ``abierto`` (creado, aún sin mandar al cliente) · ``esperando`` (la solicitud de Yappy o el QR de tarjeta ya
salieron) · ``pagado`` (la pasarela lo confirmó) · ``fallido`` (el cliente canceló, venció, la tarjeta no pasó, error) ·
``anulado`` (lo canceló el chofer antes de que pagaran) · ``revision`` (entró dinero y no cuadra: efectivo ya anotado,
dinero doble, pedido cambiado o cancelado; lo mira una persona de Caja o Gerencia; mientras no la cierre sigue
bloqueando otro cobro del pedido).

Un solo cobro abierto por pedido: ``UniqueIndex(order_id) WHERE cerrado_el IS NULL`` (más el candado del pedido en
``sale.order._dcasa_cobro_tomar``). ``revision`` NO pone ``cerrado_el``: la persona que lo resuelve lo cierra con «Ya lo
revisé».
"""
import logging
import secrets
from datetime import timedelta

from markupsafe import Markup

from odoo import SUPERUSER_ID, api, fields, models
from odoo.addons.dcasa_pago_tilopay.models import tilopay_api as api_tilopay
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_repr

_logger = logging.getLogger(__name__)

CLAVE_CONTEXTO = 'dcasa_cobro_entrega_escribir'
ESCRIBIR = object()      # por RPC el contexto es JSON: este objeto nunca llega
GRUPOS_DE_CAJA = 'dcasa_base.group_caja,account.group_account_user,base.group_system'

ESTADOS = [
    ('abierto', 'Abierto (sin mandar)'), ('esperando', 'Esperando al cliente'), ('pagado', 'Pagado'),
    ('fallido', 'No se pudo cobrar'), ('anulado', 'Cancelado por el chofer'), ('revision', 'Para revisar')]
METODOS = [('yappy', 'Yappy'), ('tarjeta', 'Tarjeta')]
MOTIVOS = [
    ('cliente', 'El cliente canceló o no confirmó'), ('rechazado', 'La tarjeta no pasó'),
    ('vencio', 'Venció sin aviso'), ('error', 'No se pudo abrir'), ('repartidor', 'Lo canceló el chofer'),
    ('otro_pago', 'Entró otro pago del pedido')]

# Límites TÉCNICOS de cuánto sirve la pantalla de un cobro (Yappy cierra la solicitud a los 5 minutos y su pendiente a
# Caja sale a los 15; la página de Tilopay no dice cuánto dura): no son cifras del negocio.
VIGENCIA = {'yappy': timedelta(minutes=15), 'tarjeta': timedelta(minutes=30)}
LOTE_DEL_CRON = 200
NOTAS = {
    'pagado': 'Pagado: lo confirmó la pasarela.',
    'revision': 'El dinero pudo entrar y no cuadra: lo revisa una persona.',
}

# Lo que ve el chofer en cada estado (sin números de la pasarela ni datos del cliente).
PANTALLAS = {
    'abierto': ('Listo para mandar', 'Todavía no se mandó el cobro al cliente.', 'espera'),
    'esperando': ('Esperando el pago…', 'Pídele al cliente que apruebe. Entrega solo cuando veas PAGADO.', 'espera'),
    'pagado': ('PAGADO', 'Entrega el pedido.', 'bien'),
    'fallido': ('No se pudo cobrar', 'Si el cliente ya pagó y no sale PAGADO, llama a Caja antes de entregar.', 'mal'),
    'anulado': ('Cobro cancelado', 'Puedes cobrar de otra forma. No entregues sin cobrar.', 'mal'),
    'revision': ('Hay que revisarlo', 'El dinero pudo entrar pero hay que revisarlo. NO entregues todavía. Llama a '
                 'Caja.', 'mal'),
}
DETALLE_FALLIDO = {
    'cliente': 'El cliente canceló o no alcanzó a confirmar. Puedes intentar otra vez o cobrar de otra forma.',
    'rechazado': 'La tarjeta no pasó. Puedes intentar otra vez o cobrar de otra forma.',
    'vencio': 'Se acabó el tiempo y no llegó la confirmación. Si el cliente ya pagó, llama a Caja antes de entregar.',
    'error': 'No se pudo abrir el cobro. Puedes intentar otra vez o cobrar de otra forma.',
    'otro_pago': 'Entró otro pago de este pedido. Mira si dice PAGADO en el pedido; si no, llama a Caja.',
}


class CobroEntrega(models.Model):
    _name = 'dcasa.cobro.entrega'
    _description = 'Intento de cobro del chofer con Yappy o tarjeta (libro: no se edita ni se borra)'
    _rec_name = 'codigo'
    _order = 'id desc'

    codigo = fields.Char('Código', required=True, readonly=True, copy=False, index=True,
                         help='El que va en la ruta de la pantalla del cobro: al azar, nunca el número del registro.')
    order_id = fields.Many2one('sale.order', 'Pedido', required=True, readonly=True, index=True, ondelete='restrict')
    picking_id = fields.Many2one('stock.picking', 'Entrega', readonly=True, ondelete='restrict')
    transportista_id = fields.Many2one(
        'dcasa.transportista', 'Quién cobró', required=True, readonly=True, index=True, ondelete='restrict',
        help='El repartidor del enlace con el que se abrió la cookie. No hay persona individual: es el transportista.')
    metodo = fields.Selection(METODOS, 'Método', required=True, readonly=True)
    transaction_id = fields.Many2one(
        'payment.transaction', 'Transacción de pago', required=True, readonly=True, ondelete='restrict',
        help='La verdad del dinero vive aquí: el cobro sigue su estado.')
    currency_id = fields.Many2one('res.currency', 'Moneda', required=True, readonly=True)
    monto = fields.Monetary('Monto', required=True, readonly=True, currency_field='currency_id',
                            help='El total del pedido al abrir el cobro: lo calcula el servidor, nunca el navegador.')
    estado = fields.Selection(ESTADOS, 'Estado', required=True, readonly=True, default='abierto', index=True)
    motivo = fields.Selection(MOTIVOS, 'Por qué no se cobró', readonly=True)
    url_pago = fields.Char(
        'Enlace de pago (tarjeta)', readonly=True, copy=False, groups='base.group_system',
        help='La página de pago de Tilopay. Solo la ve el chofer del cobro con su cookie; se borra al cerrarse.')
    cerrado_el = fields.Datetime('Cerrado el', readonly=True, index=True)
    vence = fields.Datetime('La pantalla sirve hasta', required=True, readonly=True)
    huella_conexion = fields.Char('Conexión (huella)', readonly=True, copy=False)
    nota = fields.Char('Último cambio', readonly=True)
    revisado_por = fields.Many2one('res.users', 'Revisado por', readonly=True, ondelete='set null')
    revisado_el = fields.Datetime('Revisado el', readonly=True)
    es_prueba = fields.Boolean('Cobro de prueba', compute='_compute_es_prueba',
                               help='Pagado en el modo de prueba de la pasarela: no entró dinero real.')

    _codigo_unico = models.Constraint('UNIQUE(codigo)', 'El código del cobro debe ser único.')
    _transaccion_unica = models.Constraint('UNIQUE(transaction_id)', 'Cada transacción tiene un solo cobro.')
    _un_cobro_abierto_por_pedido = models.UniqueIndex(
        '(order_id) WHERE cerrado_el IS NULL', 'Este pedido ya tiene un cobro abierto.')

    @api.depends('transaction_id.is_live')
    def _compute_es_prueba(self):
        for cobro in self:
            cobro.es_prueba = not cobro.sudo().transaction_id.is_live

    # --- El libro no se edita ni se borra -----------------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get(CLAVE_CONTEXTO) is not ESCRIBIR:
            raise AccessError(self.env._('Los cobros del repartidor los abre el sistema, no se crean a mano.'))
        return super().create(vals_list)

    def write(self, vals):
        if self.env.context.get(CLAVE_CONTEXTO) is not ESCRIBIR:
            raise UserError(self.env._('El libro de cobros del repartidor no se edita: lo escribe el sistema.'))
        return super().write(vals)

    def unlink(self):
        raise UserError(self.env._('El libro de cobros del repartidor no se borra.'))

    def _escribir(self, **valores):
        """Único camino para escribir un cobro (por RPC el contexto es JSON: el permiso nunca llega)."""
        return self.sudo().with_context(**{CLAVE_CONTEXTO: ESCRIBIR}).write(valores)

    @api.model
    def _abrir(self, orden, picking, transportista, metodo, tx, url_pago=False, huella=False):
        """Crea el cobro de ``tx`` (monto y moneda de la transacción, que ya salen del pedido). Lo llama el
        controlador bajo el candado del pedido."""
        estado = 'esperando' if url_pago else 'abierto'
        return self.sudo().with_context(**{CLAVE_CONTEXTO: ESCRIBIR}).create({
            'codigo': secrets.token_urlsafe(16), 'order_id': orden.id, 'picking_id': picking.id,
            'transportista_id': transportista.id, 'metodo': metodo, 'transaction_id': tx.id,
            'currency_id': tx.currency_id.id, 'monto': tx.amount, 'estado': estado, 'url_pago': url_pago or False,
            'vence': fields.Datetime.now() + VIGENCIA[metodo], 'huella_conexion': huella or False})

    # --- Lo que se ve -------------------------------------------------------------------------------------------------

    def _pantalla(self):
        """Lo que la pantalla del chofer dice de este cobro: una lista blanca (nada de la pasarela ni del cliente)."""
        self.ensure_one()
        cobro = self.sudo()
        titulo, detalle, tono = PANTALLAS[cobro.estado]
        if cobro.estado == 'fallido':
            detalle = DETALLE_FALLIDO.get(cobro.motivo or 'error', detalle)
        if cobro.estado == 'pagado' and cobro.es_prueba:
            titulo = 'PRUEBA'
            detalle = 'Es un cobro de PRUEBA: no entró dinero real. No entregues sin cobrar.'
            tono = 'mal'
        quedan = 0
        if cobro.estado in ('abierto', 'esperando'):
            quedan = max(int((cobro.vence - fields.Datetime.now()).total_seconds()), 0)
        return {
            'estado': cobro.estado, 'titulo': titulo, 'detalle': detalle, 'tono': tono, 'pedido': cobro.order_id.name,
            'monto': cobro.order_id._dcasa_monto_txt(cobro.monto), 'metodo': dict(METODOS)[cobro.metodo],
                'quedan': quedan,
            'final': cobro.estado in ('pagado', 'fallido', 'anulado', 'revision'),
        }

    # --- La única puerta que cambia el estado -------------------------------------------------------------------------

    def _bloquear(self):
        self.ensure_one()
        self.flush_recordset()
        self.env.cr.execute('SELECT id FROM dcasa_cobro_entrega WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset()

    @api.model
    def _bloquear_transaccion(self, tx):
        """Toma la fila de la transacción (esperando su turno): un aviso, el botón de Caja y la cancelación del chofer
        a la vez se procesan uno detrás de otro, y cada uno ve lo que hizo el anterior."""
        tx.flush_recordset()
        self.env.cr.execute('SELECT id FROM payment_transaction WHERE id = %s FOR UPDATE', [tx.id])
        tx.invalidate_recordset()

    def _sincronizar(self):
        """Pone el estado del cobro al día con el de su transacción. Idempotente. Devuelve el estado. Quien lo llama
        ya tiene (o toma) la fila de la transacción; aquí se toma la del cobro."""
        self.ensure_one()
        cobro = self.sudo()
        cobro._bloquear()
        if cobro.estado == 'pagado':
            return 'pagado'
        tx = cobro.transaction_id
        if tx.state == 'done':
            cobro._al_llegar_el_dinero(tx)
        elif tx.state in ('cancel', 'error'):
            cobro._al_cerrarse_sin_dinero(tx)
        else:
            cobro._al_seguir_abierta(tx)
        return cobro.estado

    def _al_seguir_abierta(self, tx):
        if self.estado not in ('abierto', 'esperando'):
            return
        if self.vence < fields.Datetime.now():
            self._cerrar('fallido', 'vencio')
            return
        nuevo = 'esperando' if (self.url_pago or tx.state in ('pending', 'authorized')) else 'abierto'
        if nuevo != self.estado:
            self._escribir(estado=nuevo)

    def _al_cerrarse_sin_dinero(self, tx):
        if self.estado == 'revision':
            return
        if self._la_transaccion_pide_revision(tx):
            self._a_revision(self.env._(
                'La pasarela cobró y marcó la transacción %s para revisión de una persona: el dinero pudo entrar y no '
                'se tomó como pago de este pedido.', tx.reference))
        elif self.estado in ('abierto', 'esperando'):
            self._cerrar('fallido', self._motivo_de(tx))

    @staticmethod
    def _la_transaccion_pide_revision(tx):
        return bool(getattr(tx, 'dcasa_yappy_revision', False) or getattr(tx, 'dcasa_tilopay_revision', False))

    @staticmethod
    def _motivo_de(tx):
        if tx.provider_code == 'yappy':
            return {'X': 'vencio', 'R': 'cliente', 'C': 'cliente'}.get(tx.dcasa_yappy_estado, 'error')
        if tx.provider_code == 'tilopay' and tx.dcasa_tilopay_veredicto == api_tilopay.RECHAZADO:
            return 'rechazado'
        return 'error'

    def _al_llegar_el_dinero(self, tx):
        """La pasarela dice que cobró (``_set_done``): el cobro pasa a ``pagado`` SOLO si todo cuadra; si no,
        ``revision``
        y una alerta (el dinero ya entró: nunca se oculta)."""
        if self.estado == 'revision':
            return
        if self.estado in ('fallido', 'anulado') and not (self.estado == 'fallido' and self.motivo == 'vencio'):
            # Llegó dinero a un cobro que ya se había cerrado (el chofer lo canceló, el cliente lo rechazó…).
            self._a_revision(self.env._(
                'La pasarela confirmó un pago de un cobro que ya estaba cerrado (%s).', dict(ESTADOS)[self.estado]))
            return
        razones = self._conflictos(tx)
        if razones:
            self._a_revision(self.env._('El dinero entró, pero: %s.', '; '.join(razones)))
            return
        self._cerrar_pagado()

    def _conflictos(self, tx):
        """Las razones por las que este pago NO puede darse por bueno sin que una persona lo mire (lista vacía = todo
        cuadra). Es la guarda de dinero doble en los dos sentidos: lo que pagó la pasarela contra el efectivo
        anotado, la
        factura ya cobrada, otro cobro en línea y un pedido que cambió o se canceló."""
        self.ensure_one()
        orden = self.order_id.sudo()
        razones = []
        if orden.state == 'cancel':
            razones.append(self.env._('el pedido %s está CANCELADO', orden.name))
        efectivo = orden._dcasa_cobro_efectivo_anotado()
        if orden.currency_id.compare_amounts(efectivo, 0) > 0:
            razones.append(self.env._(
                'el libro del efectivo ya tenía %(monto)s anotados de este pedido', monto=float_repr(efectivo, 2)))
        if orden._dcasa_es_el_saldo(tx.amount, excepto=tx):
            return razones      # pagó el saldo exacto de un pedido con abono: el abono no es «otro cobro»
        otras = orden.transaction_ids.filtered(lambda t: t != tx and t.state in ('authorized', 'done'))
        if otras:
            razones.append(self.env._('ya había otro cobro en línea (%s)', ', '.join(otras.mapped('reference'))))
        facturas = orden.invoice_ids.filtered(
            lambda f: f.move_type == 'out_invoice' and f.state == 'posted'
            and f.payment_state in ('paid', 'in_payment', 'partial'))
        if facturas:
            razones.append(self.env._('la factura %s ya tenía pagos registrados', ', '.join(facturas.mapped('name'))))
        if orden.currency_id != tx.currency_id or orden.currency_id.compare_amounts(tx.amount, orden.amount_total):
            razones.append(self.env._(
                'el pedido ahora vale %(total)s y se cobró %(monto)s', total=float_repr(orden.amount_total, 2),
                monto=float_repr(tx.amount, 2)))
        return razones

    def _cerrar(self, estado, motivo=False):
        """Cierra un cobro sin dinero (``fallido`` o ``anulado``). Cancela la transacción solo si todavía no salió nada
        hacia la pasarela (un borrador sin orden): lo demás puede recibir dinero y queda como está."""
        self.ensure_one()
        tx = self.transaction_id
        self._escribir(estado=estado, motivo=motivo, cerrado_el=fields.Datetime.now(), url_pago=False)
        sin_salir = tx.state == 'draft' and not getattr(tx, 'dcasa_yappy_orden', False) \
            and not getattr(tx, 'dcasa_tilopay_orden', False)
        if sin_salir:
            tx._set_canceled(state_message=self.env._('El chofer no mandó el cobro.'))

    def _cerrar_pagado(self):
        """La pasarela cobró y todo cuadra. Una sola vez (``_sincronizar`` ya salió si estaba pagado)."""
        self.ensure_one()
        orden = self.order_id.sudo()
        self._escribir(estado='pagado', motivo=False, cerrado_el=fields.Datetime.now(), url_pago=False,
                       nota=NOTAS['pagado'])
        # Otro cobro abierto del mismo pedido ya no hace falta (si le entra dinero, va a revisión).
        otros = self.sudo().search([('order_id', '=', orden.id), ('id', '!=', self.id), ('cerrado_el', '=', False)])
        for otro in otros:
            otro._cerrar('fallido', 'otro_pago')
        # La transacción «Pago contra entrega» pendiente ya no tiene razón de ser: si no, quedaría huérfana. Las marcas
        # del pedido se quedan (es historia: la entrega y el libro del efectivo siguen reconociéndolo).
        pendientes = orden.transaction_ids.filtered(
            lambda t: t.state in ('draft', 'pending') and t._dcasa_es_contra_entrega())
        if pendientes:
            pendientes._set_canceled(state_message=self.env._('Se pagó con %s con el chofer.', self.metodo))
        self._anotar(self.env._(
            'Cobrado con %(metodo)s por el chofer %(quien)s: %(monto)s %(moneda)s (cobro %(codigo)s).%(prueba)s',
            metodo=dict(METODOS)[self.metodo], quien=self.transportista_id.name, monto=float_repr(self.monto, 2),
            moneda=self.currency_id.name, codigo=self.codigo[:6],
            prueba=self.env._(' Fue en modo de PRUEBA: no entró dinero real.') if self.es_prueba else ''))

    def _a_revision(self, texto):
        """El dinero entró (o pudo entrar) y no cuadra: ``revision`` + alerta a Gerencia. No cierra el cobro: sigue
        bloqueando otro cobro del pedido hasta que una persona lo resuelva."""
        self.ensure_one()
        if self.estado == 'revision':
            return
        self._escribir(estado='revision', url_pago=False, nota=NOTAS['revision'])
        self._alertar(self.env._(
            'Cobro del chofer %(quien)s con %(metodo)s por %(monto)s %(moneda)s (cobro %(codigo)s) del pedido '
            '%(pedido)s. %(texto)s Si el cliente pagó dos veces, hay que devolverle uno desde Yappy Comercial o el '
            'panel de Tilopay. Cuando lo hayas resuelto, abre el cobro y pulsa «Ya lo revisé».',
            quien=self.transportista_id.name, metodo=dict(METODOS)[self.metodo], monto=float_repr(self.monto, 2),
            moneda=self.currency_id.name, codigo=self.codigo[:6], pedido=self.order_id.name, texto=texto),
            self.env._('Cobro del chofer para revisar (%(pedido)s · %(codigo)s)', pedido=self.order_id.name,
                       codigo=self.codigo[:6]))

    # --- Notas y alertas ----------------------------------------------------------------------------------------------

    def _anotar(self, texto):
        """Una nota interna en el pedido. Nunca hace fallar un pago."""
        try:
            with self.env.cr.savepoint():
                robot = self.env['res.users'].sudo().browse(SUPERUSER_ID).partner_id
                self.order_id.sudo().message_post(
                    body=Markup('<p>%s</p>') % texto, author_id=robot.id, subtype_xmlid='mail.mt_note')
        except Exception:  # noqa: BLE001 - una nota que no sale no debe tumbar un pago
            _logger.exception('Cobro del chofer: no se pudo dejar la nota en el pedido de %s.', self.codigo)

    def _destinatarios(self):
        """Gerencia; si nadie la tiene, quien administra el sistema. Solo personas internas y activas."""
        Usuarios = self.env['res.users'].sudo()
        internos = [('share', '=', False), ('active', '=', True)]
        for xmlid in ('dcasa_base.group_gerencia', 'base.group_system'):
            grupo = self.env.ref(xmlid, raise_if_not_found=False)
            if grupo:
                usuarios = Usuarios.search(internos + [('all_group_ids', 'in', grupo.ids)])
                if usuarios:
                    return usuarios
        return Usuarios

    def _alertar(self, texto, resumen):
        """Nota en el pedido y una actividad para Gerencia. No repite la actividad si ya hay una igual."""
        self._anotar(texto)
        try:
            with self.env.cr.savepoint():
                Actividad = self.env['mail.activity'].sudo()
                pedido = self.order_id.sudo()
                for usuario in self._destinatarios():
                    if Actividad.search_count([('res_model', '=', 'sale.order'), ('res_id', '=', pedido.id),
                                               ('user_id', '=', usuario.id), ('summary', '=', resumen)], limit=1):
                        continue
                    pedido.activity_schedule('mail.mail_activity_data_todo', summary=resumen,
                                             note=Markup('<p>%s</p>') % texto, user_id=usuario.id)
        except Exception:  # noqa: BLE001 - una alerta que no sale no debe tumbar un pago
            _logger.exception('Cobro del chofer: no se pudo dejar la actividad (%s).', self.codigo)

    # --- Caja cierra una revisión -----------------------------------------------------------------------------------

    def action_revisado(self):
        """«Ya lo revisé»: una persona de Caja o Gerencia resolvió el dinero (devolvió el cobro de más, o confirmó que
        todo está bien). Cierra el cobro para que el pedido deje de estar bloqueado. No mueve dinero."""
        if not self.env.su and not any(self.env.user.has_group(g) for g in GRUPOS_DE_CAJA.split(',')):
            raise AccessError(self.env._('Solo Caja, Gerencia y contabilidad cierran una revisión.'))
        for cobro in self.sudo():
            if cobro.estado != 'revision' or cobro.revisado_el:
                raise UserError(self.env._('Este cobro no está esperando una revisión.'))
            cobro._escribir(cerrado_el=cobro.cerrado_el or fields.Datetime.now(), revisado_por=self.env.user.id,
                            revisado_el=fields.Datetime.now())
            cobro._anotar(self.env._('%(quien)s revisó el cobro %(codigo)s y lo dio por resuelto.',
                                     quien=self.env.user.name, codigo=cobro.codigo[:6]))
        return True

    # --- Al día -----------------------------------------------------------------------------------------------------

    @api.model
    def _cron_sincronizar(self, limite=LOTE_DEL_CRON):
        """Cada pocos minutos: pone al día los cobros abiertos (vencen y se cierran) y los cerrados sin pagar de los
        últimos dos días (por si entró dinero que no se vio al momento). Un cobro con problemas no frena a los demás.
        Devuelve cuántos revisó."""
        desde = fields.Datetime.now() - timedelta(days=2)
        cobros = self.sudo().search([
            '|', ('cerrado_el', '=', False), '&', ('estado', 'in', ('fallido', 'anulado')), ('create_date', '>=',
            desde),
        ], limit=limite, order='id')
        for cobro in cobros:
            try:
                with self.env.cr.savepoint():
                    self._bloquear_transaccion(cobro.transaction_id)
                    cobro._sincronizar()
            except Exception:  # noqa: BLE001
                _logger.exception('Cobro del chofer: no se pudo poner al día %s.', cobro.codigo)
        return len(cobros)
