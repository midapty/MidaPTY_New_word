"""La ficha del chofer, completa: lo único que la persona escribe (nombre, celular, zona, tarifa y forma de pago) y lo
que sale solo (el enlace de repartidor con su QR, el contacto para pagarle, el PIN temporal, el saldo).

* **Un chofer, un transportista, un contacto**: al crear la ficha se crean (con ``sudo``, una sola vez) su
  ``dcasa.transportista`` (de ahí sale el enlace ``/repartidor/<secreto>`` y su libro del efectivo) y su contacto de
  pago
  (a quien se le hace la factura del envío). Nadie los liga a mano.
* **Suspender corta TODO**: al suspender o archivar al chofer, su enlace de repartidor deja de servir (antes seguía
  abierto: solo se cortaba la sesión de ``/choferes``).
* ``transportista_id`` y ``contacto_auto`` solo los escribe el sistema (por RPC no): ligar a un chofer con el
  transportista de otro le daría su efectivo y su enlace.
* El dinero (efectivo por entregar, lo que se le debe y el neto) lo ven Gerencia, contabilidad y Caja; el chofer y la
  persona de la Zona no.
"""

import base64
import logging
import secrets

from odoo import api, fields, models
from odoo.addons.dcasa_choferes.models.chofer import exigir_gerencia
from odoo.addons.dcasa_socios.models import reglas as R
from odoo.addons.dcasa_ubicacion.motor import casa
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.misc import formatLang

_logger = logging.getLogger(__name__)

FORMAS_DE_PAGO = [('efectivo', 'Efectivo'), ('yappy', 'Yappy'), ('transferencia', 'Transferencia')]
GRUPOS_DEL_DINERO = 'dcasa_base.group_gerencia,base.group_system,account.group_account_user,dcasa_base.group_caja'
SOLO_EL_SISTEMA_AUTO = frozenset({'transportista_id', 'contacto_auto'})
SIN_PERMISO_DINERO = 'Las cuentas de los choferes las ven Gerencia, contabilidad y Caja.'


def puede_ver_el_dinero(env):
    return env.su or any(env.user.has_group(g) for g in GRUPOS_DEL_DINERO.split(','))


def exigir_el_dinero(env):
    if not puede_ver_el_dinero(env):
        raise AccessError(env._(SIN_PERMISO_DINERO))


def moneda_txt(env, monto):
    return formatLang(env, monto or 0.0, currency_obj=env.company.currency_id)


def frase_saldo(env, neto, liquidado=False):
    """El saldo en palabras, sin signo menos: «El chofer debe $31,03 a la tienda» o «La tienda debe $5,00 al chofer».
    ``neto`` = lo que se le debe menos el efectivo que tiene que entregar (positivo: la tienda le debe)."""
    neto = env.company.currency_id.round(neto or 0.0)
    texto = moneda_txt(env, abs(neto))
    if liquidado:
        if neto > 0:
            return env._('La tienda puso %s', texto)
        if neto < 0:
            return env._('El chofer puso %s', texto)
        return env._('Quedaron a mano')
    if neto > 0:
        return env._('La tienda debe %s al chofer', texto)
    if neto < 0:
        return env._('El chofer debe %s a la tienda', texto)
    return env._('Están a mano: no se deben nada')


class DcasaChoferAuto(models.Model):
    _name = 'dcasa.chofer'
    _inherit = ['dcasa.chofer', 'mail.activity.mixin']

    zonas = fields.Char(
        'Zonas que cubre',
        tracking=True,
        help='Los distritos o barrios donde trabaja, separados por coma (por ejemplo: La Chorrera, Arraiján). La '
        'asignación sugerida le da primero las entregas de esas zonas. Vacío: se le puede dar de cualquier zona.',
    )
    tarifa_entrega = fields.Monetary(
        'Tarifa por entrega',
        currency_field='currency_id',
        tracking=True,
        help='Lo que se acordó pagarle por entrega (opcional). Es solo una referencia: lo que se le paga sale de lo '
        'que el cliente pagó por el envío. Si una entrega vale distinto, el estado de cuenta lo avisa.',
    )
    forma_pago = fields.Selection(FORMAS_DE_PAGO, 'Cómo se le paga', default='efectivo', required=True, tracking=True)
    pago_dato = fields.Char(
        'Su Yappy o su cuenta',
        tracking=True,
        help='El número de Yappy o la cuenta a donde se le paga (si no es efectivo).',
    )
    currency_id = fields.Many2one('res.currency', compute='_compute_currency_id')
    transportista_id = fields.Many2one(
        'dcasa.transportista',
        'Su enlace de repartidor',
        copy=False,
        readonly=True,
        ondelete='restrict',
        index='btree_not_null',
    )
    contacto_auto = fields.Boolean('Contacto creado por el sistema', copy=False, readonly=True)
    enlace = fields.Char(
        'Enlace del chofer', compute='_compute_enlace', groups='dcasa_base.group_gerencia,base.group_system'
    )
    enlace_qr = fields.Binary(
        'QR del enlace', compute='_compute_enlace', groups='dcasa_base.group_gerencia,base.group_system'
    )
    efectivo_por_rendir = fields.Monetary(
        'Efectivo por entregar', currency_field='currency_id', compute='_compute_saldos', groups=GRUPOS_DEL_DINERO
    )
    por_pagarle = fields.Monetary(
        'Se le debe', currency_field='currency_id', compute='_compute_saldos', groups=GRUPOS_DEL_DINERO
    )
    saldo_neto = fields.Monetary(
        'Saldo neto',
        currency_field='currency_id',
        compute='_compute_saldos',
        groups=GRUPOS_DEL_DINERO,
        help='Lo que se le debe menos el efectivo que tiene que entregar. Positivo: la tienda '
        'le debe; negativo: él debe a la tienda.',
    )
    hechas_hoy = fields.Integer('Entregadas hoy', compute='_compute_hechas_hoy')
    tarjeta = fields.Html('Resumen', compute='_compute_tarjeta', sanitize=False, groups=GRUPOS_DEL_DINERO)
    liquidacion_ids = fields.One2many(
        'dcasa.chofer.liquidacion', 'chofer_id', 'Liquidaciones', groups=GRUPOS_DEL_DINERO
    )

    _transportista_unico = models.UniqueIndex(
        '(transportista_id)', 'Ese enlace de repartidor ya es de otro chofer: un chofer, un enlace.'
    )

    # ------------------------------------------------------------------------
    # Cómputos
    # ------------------------------------------------------------------------

    def _compute_currency_id(self):
        for chofer in self:
            chofer.currency_id = self.env.company.currency_id

    @api.depends('transportista_id', 'transportista_id.token')
    def _compute_enlace(self):
        base = (self.env['ir.config_parameter'].sudo().get_param('web.base.url') or '').rstrip('/')
        for chofer in self:
            transportista = chofer.sudo().transportista_id
            url = f'{base}/repartidor/{transportista.token}' if transportista and transportista.token else False
            chofer.enlace = url
            chofer.enlace_qr = self._qr_de(url) if url else False

    def _qr_uri(self):
        """El QR como dirección de imagen. Se lee sin ``bin_size``: la pantalla pide los binarios «por tamaño» y sin
        esto la tarjeta recibía el texto «8.08 Kb» en vez de la imagen."""
        qr = self.with_context(bin_size=False).enlace_qr
        return ('data:image/png;base64,' + qr.decode()) if qr else ''

    @api.model
    def _qr_de(self, texto):
        try:
            return base64.b64encode(self.env['ir.actions.report'].barcode('QR', texto, width=260, height=260))
        except Exception:  # noqa: BLE001 - sin QR la ficha sale igual (el enlace se copia)
            _logger.warning('Choferes: no se pudo dibujar el QR del enlace.', exc_info=True)
            return False

    def _efectivo_por_chofer(self):
        """``{chofer_id: efectivo por entregar}`` (cobrado menos entregado, ya con sus correcciones)."""
        transportistas = self.sudo().transportista_id
        if not transportistas:
            return {}
        grupos = (
            self.env['dcasa.efectivo.movimiento']
            .sudo()
            ._read_group([('transportista_id', 'in', transportistas.ids)], ['transportista_id', 'tipo'], ['monto:sum'])
        )
        por_transportista = {}
        for transportista, tipo, monto in grupos:
            por_transportista[transportista.id] = por_transportista.get(transportista.id, 0.0) + (
                monto if tipo == 'cobrado' else -monto
            )
        return {chofer.id: por_transportista.get(chofer.sudo().transportista_id.id, 0.0) for chofer in self}

    def _debido_por_chofer(self):
        """``{chofer_id: lo que se le debe ya}``: los envíos de viajes que entregó y todavía no se le pagan."""
        grupos = (
            self.env['dcasa.chofer.cuenta']
            .sudo()
            ._read_group(
                [('chofer_id', 'in', self.ids), ('situacion', '=', 'pendiente')], ['chofer_id'], ['monto_pendiente:sum']
            )
        )
        return {chofer.id: monto for chofer, monto in grupos}

    @api.depends('transportista_id')
    def _compute_saldos(self):
        efectivo = self._efectivo_por_chofer()
        debido = self._debido_por_chofer()
        moneda = self.env.company.currency_id
        for chofer in self:
            en_mano = moneda.round(efectivo.get(chofer.id, 0.0))
            debe = moneda.round(debido.get(chofer.id, 0.0))
            chofer.efectivo_por_rendir = en_mano
            chofer.por_pagarle = debe
            chofer.saldo_neto = moneda.round(debe - en_mano)

    def _compute_hechas_hoy(self):
        desde = fields.Datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        grupos = (
            self.env['dcasa.chofer.entrega']
            .sudo()
            ._read_group(
                [('chofer_id', 'in', self.ids), ('estado', '=', 'entregada'), ('cerrada_el', '>=', desde)],
                ['chofer_id'],
                ['__count'],
            )
        )
        cuentas = {chofer.id: n for chofer, n in grupos}
        for chofer in self:
            chofer.hechas_hoy = cuentas.get(chofer.id, 0)

    @api.depends(
        'name',
        'celular',
        'estado',
        'zonas',
        'tarifa_entrega',
        'forma_pago',
        'pago_dato',
        'tiene_pin',
        'transportista_id',
        'tomadas',
    )
    def _compute_tarjeta(self):
        plantilla = 'dcasa_choferes_auto.tarjeta_chofer'
        for chofer in self:
            if not chofer.id:
                chofer.tarjeta = False
                continue
            try:
                chofer.tarjeta = self.env['ir.qweb']._render(plantilla, chofer._valores_de_la_tarjeta())
            except Exception:  # noqa: BLE001 - una tarjeta que falla no tumba la ficha
                _logger.warning('Choferes: no se pudo armar la tarjeta de %s.', chofer.id, exc_info=True)
                chofer.tarjeta = False

    def _valores_de_la_tarjeta(self):
        self.ensure_one()
        env = self.env
        forma = dict(FORMAS_DE_PAGO).get(self.forma_pago, '')
        return {
            'chofer': self,
            'forma_pago_txt': forma,
            'enlace': self.enlace,
            'qr_uri': self._qr_uri(),
            'efectivo_txt': moneda_txt(env, self.efectivo_por_rendir),
            'debe_txt': moneda_txt(env, self.por_pagarle),
            'neto_txt': moneda_txt(env, abs(self.saldo_neto)),
            'neto_signo': (self.saldo_neto > 0) - (self.saldo_neto < 0),
            'tarifa_txt': moneda_txt(env, self.tarifa_entrega) if self.tarifa_entrega else '',
            'celular_txt': R.celular_fmt(R.celular_normal(self.celular or '')),
        }

    # ------------------------------------------------------------------------
    # Crear y escribir
    # ------------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(SOLO_EL_SISTEMA_AUTO.intersection(vals) for vals in vals_list):
            raise AccessError(
                self.env._('El enlace y el contacto del chofer los pone el sistema, no se escriben a mano.')
            )
        choferes = super().create(vals_list)
        choferes._preparar_cuentas()
        return choferes

    def write(self, vals):
        if not self.env.su and SOLO_EL_SISTEMA_AUTO.intersection(vals):
            raise AccessError(
                self.env._('El enlace y el contacto del chofer los pone el sistema, no se escriben a mano.')
            )
        resultado = super().write(vals)
        if {'name', 'celular', 'estado', 'active'}.intersection(vals):
            self._alinear_transportista()
        return resultado

    def _preparar_cuentas(self):
        """Le da a cada chofer su transportista (el enlace de repartidor) y su contacto para pagarle, si le faltan. Con
        ``sudo``: quien da de alta es Gerencia, que no crea transportistas ni contactos. Se puede repetir sin dañar."""
        Transportista = self.env['dcasa.transportista'].sudo().with_context(active_test=False)
        Contacto = self.env['res.partner'].sudo()
        for chofer in self.sudo():
            cambios = {}
            if not chofer.transportista_id:
                cambios['transportista_id'] = Transportista.create(
                    {
                        'name': chofer.name,
                        'tipo': 'propio',
                        'celular': chofer.celular,
                        'active': chofer.estado == 'activo' and chofer.active,
                    }
                ).id
            if not chofer.contacto_pago_id:
                cambios['contacto_pago_id'] = chofer._contacto_nuevo(Contacto).id
                cambios['contacto_auto'] = True
            if cambios:
                chofer.write(cambios)
        return True

    def _escribir_contacto(self, contacto, valores):
        """Escribe en el contacto de pago. Si el celular ya es de otra ficha de la tienda (el candado de «un celular,
        una persona»), el contacto queda sin celular: es solo para pagarle, y el chofer no debe quedar bloqueado por
        ser también cliente."""
        try:
            with self.env.cr.savepoint():
                contacto.write(valores)
        except ValidationError:
            contacto.write({k: v for k, v in valores.items() if k != 'phone'})

    def _contacto_nuevo(self, Contacto):
        valores = {
            'name': self.name,
            'company_id': False,
            'comment': self.env._('Chofer: contacto creado para pagarle sus envíos.'),
        }
        try:
            with self.env.cr.savepoint():
                return Contacto.create({**valores, 'phone': self.celular})
        except ValidationError:
            return Contacto.create(valores)

    def _alinear_transportista(self):
        """Su enlace sigue a la ficha: mismo nombre y celular, y activo solo si el chofer está activo y no archivado
        (suspenderlo corta el enlace; reactivarlo lo devuelve, con el mismo secreto)."""
        for chofer in self.sudo().with_context(active_test=False):
            transportista = chofer.transportista_id
            if not transportista:
                continue
            quiere = {
                'name': chofer.name,
                'celular': chofer.celular,
                'active': chofer.estado == 'activo' and chofer.active,
            }
            cambios = {k: v for k, v in quiere.items() if transportista[k] != v}
            if cambios:
                transportista.with_context(active_test=False).write(cambios)
            contacto = chofer.contacto_pago_id
            if (
                chofer.contacto_auto
                and contacto
                and (contacto.name != chofer.name or (contacto.phone and contacto.phone != chofer.celular))
            ):
                chofer._escribir_contacto(contacto, {'name': chofer.name, 'phone': chofer.celular})

    # ------------------------------------------------------------------------
    # Botones (Gerencia)
    # ------------------------------------------------------------------------

    def action_nuevo_enlace(self):
        """Cambia el secreto del enlace: el anterior deja de servir (se perdió, o ya no trabaja con la tienda)."""
        exigir_gerencia(self.env)
        for chofer in self:
            chofer._preparar_cuentas()
            chofer.sudo().transportista_id._poner_secreto_nuevo()
            chofer._rastro(
                self.env._('%s creó un enlace nuevo para el chofer: el anterior ya no sirve.', self.env.user.name)
            )
        return True

    def action_preparar(self):
        """«Preparar su enlace y su contacto» (a un chofer de antes que no los tiene)."""
        exigir_gerencia(self.env)
        self._preparar_cuentas()
        return True

    def action_mandar_enlace(self):
        """Abre WhatsApp con el enlace del chofer ya escrito (el PIN no va: se le dicta)."""
        exigir_gerencia(self.env)
        self.ensure_one()
        self._preparar_cuentas()
        mensaje = self.env._(
            'Hola %(nombre)s. Este es tu enlace para ver tus entregas y cobrar: %(enlace)s '
            'Guárdalo en tu celular; no se lo compartas a nadie.',
            nombre=(self.name or '').split(' ')[0],
            enlace=self.enlace,
        )
        url = casa.enlace_whatsapp(casa.numero_whatsapp(self.celular), mensaje)
        if not url:
            raise UserError(self.env._('No pude armar el WhatsApp con ese celular. Copia el enlace y mándaselo tú.'))
        return {'type': 'ir.actions.act_url', 'url': url, 'target': 'new'}

    def action_estado_cuenta(self):
        """El estado de cuenta del chofer: efectivo por entregar, lo que se le debe y el saldo, con «Liquidar»."""
        exigir_el_dinero(self.env)
        self.ensure_one()
        estado = self.env['dcasa.chofer.estado'].create({'chofer_id': self.id})
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Estado de cuenta de %s', self.name),
            'res_model': 'dcasa.chofer.estado',
            'res_id': estado.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def _pin_temporal_nuevo(self):
        """Un PIN temporal nuevo (sale una sola vez; el chofer elige el suyo al entrar). Solo Gerencia."""
        exigir_gerencia(self.env)
        self.ensure_one()
        while True:
            temporal = ''.join(secrets.choice('0123456789') for _ in range(R.LARGO_PIN))
            if not R.problema_del_pin(temporal, self.celular or ''):
                break
        try:
            self._guardar_pin(temporal, temporal=True)
        except R.FaltaConfigurar as error:
            raise UserError(
                self.env._(
                    'Todavía no se puede dar el PIN: falta una configuración del servidor. '
                    'Avísale a quien administra el sistema.'
                )
            ) from error
        self._rastro(self.env._('PIN temporal dado por %s: el chofer elige uno nuevo al entrar.', self.env.user.name))
        return temporal
