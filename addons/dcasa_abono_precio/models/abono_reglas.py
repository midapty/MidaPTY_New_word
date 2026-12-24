"""Las versiones de la tabla «precio → abono mínimo» (lo que la dueña ajusta desde Ajustes).

Mismo patrón que ``dcasa.vend.reglas`` (dcasa_socios): una fila = una VERSIÓN con su fecha-hora de vigencia. No se edita
ni
se borra; un error se corrige guardando una versión nueva; «Volver a sin abono» es otra versión más. Solo rige hacia
adelante: ni con fecha del pasado ni antes de una versión ya programada. ``data/abono.json`` es la fábrica y NO trae
cifras: la tabla nace vacía (sin abono, solo pago completo).

``_vigentes()`` es quien lee la tabla que rige AHORA. NUNCA falla: ante una versión dañada rige la anterior; sin
versiones (o con la última en «sin abono») no hay abono. Una venta jamás se frena por esto: el cliente solo ve «pagar
completo».
"""
import json
import logging
import os
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from . import calculo

_logger = logging.getLogger(__name__)

GRUPOS_QUE_AJUSTAN = ('dcasa_base.group_gerencia', 'base.group_system')
TIPOS_DE_VERSION = [('ajuste', 'Ajuste de Gerencia'), ('sin_abono', 'Volver a sin abono')]
LLAVE_DE_NUMERACION = 731_900_077
VERSIONES_A_MIRAR = 25
CLAVE_DE_ESCRITURA = 'dcasa_abono_precio_escribir_version'
ESCRIBIR = object()          # un objeto, no ``True``: el contexto que llega por RPC es JSON y nunca puede traerlo
RUTA_FABRICA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'abono.json')

MODOS = [('precio', 'Un monto fijo según el precio de cada artículo'),
         ('total', 'Un porcentaje según el total de la compra')]
SIN_ABONO = {'version': 0, 'activo': False, 'modo': 'precio', 'rangos': [], 'tramos': [], 'piso': 0.0,
             'vigente_desde': False}


def cargar_fabrica():
    """``data/abono.json``. De fábrica ``abonoActivo`` y ``rangos`` son ``null`` (PENDIENTE): no hay abono."""
    with open(RUTA_FABRICA, encoding='utf-8') as archivo:
        return json.load(archivo)


class DcasaAbonoRango(models.Model):
    _name = 'dcasa.abono.rango'
    _description = 'Rango de precio de una versión de la tabla de abono mínimo'
    _order = 'reglas_id, precio_desde, id'

    reglas_id = fields.Many2one('dcasa.abono.reglas', required=True, readonly=True, ondelete='restrict', index=True)
    precio_desde = fields.Float('Desde (incluido)', digits=(16, 2), required=True, readonly=True)
    precio_hasta = fields.Float('Hasta (excluido)', digits=(16, 2), required=True, readonly=True,
                                help='El último rango (el de precios más altos) también incluye este precio.')
    abono_min = fields.Float('Abono mínimo por unidad', digits=(16, 2), required=True, readonly=True)
    porcentaje = fields.Float('Abono sobre el precio inicial (%)', compute='_compute_porcentaje', digits=(16, 1),
                              help='Solo informativo: qué parte del precio inicial del rango es el abono.')

    @api.depends('precio_desde', 'abono_min')
    def _compute_porcentaje(self):
        for rango in self:
            rango.porcentaje = (rango.abono_min / rango.precio_desde * 100.0) if rango.precio_desde else 0.0

    def write(self, vals):
        raise UserError(self.env._('Los rangos de una versión no se editan: guarda una versión nueva en Ajustes.'))

    def unlink(self):
        raise UserError(self.env._('Los rangos de una versión no se borran: guarda una versión nueva en Ajustes.'))

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get(CLAVE_DE_ESCRITURA) is not ESCRIBIR:
            raise UserError(self.env._('Los rangos los escribe el sistema al guardar una versión en Ajustes.'))
        return super().create(vals_list)


class DcasaAbonoTramo(models.Model):
    _name = 'dcasa.abono.tramo'
    _description = 'Tramo por total de la compra de una versión de la tabla de abono mínimo'
    _order = 'reglas_id, id'

    reglas_id = fields.Many2one('dcasa.abono.reglas', required=True, readonly=True, ondelete='restrict', index=True)
    hasta = fields.Float('Compras de hasta (incluido)', digits=(16, 2), required=True, readonly=True,
                         help='0 = en adelante.')
    porcentaje = fields.Float('Abono (%)', digits=(5, 2), required=True, readonly=True)

    def write(self, vals):
        raise UserError(self.env._('Los tramos de una versión no se editan: guarda una versión nueva en Ajustes.'))

    def unlink(self):
        raise UserError(self.env._('Los tramos de una versión no se borran: guarda una versión nueva en Ajustes.'))

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get(CLAVE_DE_ESCRITURA) is not ESCRIBIR:
            raise UserError(self.env._('Los tramos los escribe el sistema al guardar una versión en Ajustes.'))
        return super().create(vals_list)


class DcasaAbonoReglas(models.Model):
    _name = 'dcasa.abono.reglas'
    _description = 'Versión de la tabla de abono mínimo por precio (ajustes de Gerencia)'
    _order = 'vigente_desde desc, numero desc'
    _rec_name = 'nombre'

    numero = fields.Integer('Versión', required=True, readonly=True, index=True)
    nombre = fields.Char(compute='_compute_nombre')
    vigente_desde = fields.Datetime(
        'Rige desde', required=True, readonly=True, index=True,
        help='Desde este momento, y solo desde entonces, se ofrece el abono con esta tabla. Lo ya cobrado y lo ya '
             'congelado en un pedido no se recalcula.')
    rige_ahora = fields.Boolean('Rige ahora', compute='_compute_rige_ahora')
    tipo = fields.Selection(TIPOS_DE_VERSION, required=True, readonly=True, default='ajuste')
    activo = fields.Boolean('Abono encendido', readonly=True,
                            help='Si está apagado no se ofrece abono aunque haya rangos.')
    autor = fields.Char('Quién lo cambió', required=True, readonly=True)
    motivo = fields.Char(readonly=True, help='Por qué se cambió (opcional).')
    modo = fields.Selection(MODOS, 'Cómo se calcula', required=True, readonly=True, default='precio')
    piso = fields.Float('El abono siempre pasa de (%)', digits=(5, 2), readonly=True)
    rango_ids = fields.One2many('dcasa.abono.rango', 'reglas_id', 'Rangos', readonly=True)
    tramo_ids = fields.One2many('dcasa.abono.tramo', 'reglas_id', 'Tramos', readonly=True)
    resumen = fields.Char('Qué dice', compute='_compute_resumen')

    _numero_unico = models.Constraint('UNIQUE(numero)', 'Ya existe una versión con ese número.')

    @api.depends('numero')
    def _compute_nombre(self):
        for version in self:
            version.nombre = self.env._('Versión %s', version.numero)

    def _compute_rige_ahora(self):
        vigente = self.sudo().search(
            [('vigente_desde', '<=', fields.Datetime.now())], order='vigente_desde desc, numero desc', limit=1)
        for version in self:
            version.rige_ahora = bool(vigente) and version.numero == vigente.numero

    @api.depends('rango_ids', 'tramo_ids', 'modo', 'piso', 'activo', 'tipo')
    def _compute_resumen(self):
        for version in self:
            por_total = version.modo == 'total'
            if version.tipo == 'sin_abono' or not (version.tramo_ids if por_total else version.rango_ids):
                version.resumen = self.env._('Sin abono: solo pago completo')
                continue
            if por_total:
                partes = [(self.env._('compras de hasta $%(hasta)s: %(p)s %%', hasta=f'{t.hasta:,.2f}',
                                      p=f'{t.porcentaje:g}') if t.hasta
                           else self.env._('de ahí en adelante: %s %%', f'{t.porcentaje:g}'))
                          for t in version.tramo_ids.sorted(lambda t: (not t.hasta, t.hasta))]
                partes.append(self.env._('siempre más del %s %%', f'{version.piso:g}'))
            else:
                partes = [f'${r.precio_desde:,.2f} a ${r.precio_hasta:,.2f} → ${r.abono_min:,.2f}'
                          for r in version.rango_ids.sorted('precio_desde')]
            version.resumen = ('' if version.activo else self.env._('(apagado) ')) + '; '.join(partes)

    # ------------------------------------------------------------------------
    # El historial no se edita ni se borra
    # ------------------------------------------------------------------------

    def write(self, vals):
        raise UserError(self.env._(
            'El historial del abono no se edita: un cambio se hace guardando una versión nueva en Ajustes.'))

    def unlink(self):
        raise UserError(self.env._(
            'El historial del abono no se borra: un error se corrige guardando una versión nueva en Ajustes.'))

    @api.model_create_multi
    def create(self, vals_list):
        """Numera la versión y cuida que el cambio solo rija hacia adelante. Solo el sistema (``_registrar``) crea."""
        if self.env.context.get(CLAVE_DE_ESCRITURA) is not ESCRIBIR:
            raise UserError(self.env._('Las versiones las crea el sistema al guardar en Ajustes.'))
        ahora = fields.Datetime.now()
        self.env.cr.execute('SELECT pg_advisory_xact_lock(%s)', [LLAVE_DE_NUMERACION])
        self.env.cr.execute('SELECT COALESCE(MAX(numero), 0), MAX(vigente_desde) FROM dcasa_abono_reglas')
        ultimo_numero, ultima_vigencia = self.env.cr.fetchone()
        for vals in vals_list:
            desde = fields.Datetime.to_datetime(vals.get('vigente_desde')) or ahora
            if desde < ahora - timedelta(minutes=1):
                raise UserError(self.env._(
                    'Un cambio solo rige hacia adelante: no se puede poner una fecha que ya pasó.'))
            if ultima_vigencia and desde < ultima_vigencia:
                raise UserError(self.env._(
                    'Ya hay un cambio programado para más adelante. No se puede guardar uno que empiece antes.'))
            ultimo_numero += 1
            vals.update(numero=ultimo_numero, vigente_desde=desde)
            ultima_vigencia = desde
        return super().create(vals_list)

    # ------------------------------------------------------------------------
    # Permisos: solo Gerencia y los administradores (también para LEER)
    # ------------------------------------------------------------------------

    @api.model
    def _puede_ajustar(self):
        return self.env.su or any(self.env.user.has_group(grupo) for grupo in GRUPOS_QUE_AJUSTAN)

    @api.model
    def _exigir_gerencia(self):
        """Se comprueba en el servidor ANTES de leer o cambiar nada con ``sudo()``: la pantalla no es de confianza."""
        if not self._puede_ajustar():
            raise AccessError(self.env._('Solo Gerencia y los administradores ven y cambian el abono mínimo por '
                                         'precio.'))

    # ------------------------------------------------------------------------
    # La tabla que rige
    # ------------------------------------------------------------------------

    @api.model
    def _vigentes(self, ahora=None):
        """La tabla que rige ahora (o en ``ahora``), con las llaves de ``SIN_ABONO``: ``modo`` dice cuál de las dos se
        usa, ``rangos`` = ``[(desde, hasta, abono_min)]`` en dólares o ``tramos`` = ``[(hasta, porcentaje)]`` con
        su ``piso`` (se guardan aunque ``activo`` sea falso: quien ofrece abono mira ``activo``). Sin versión es
        ``SIN_ABONO``.
        NUNCA falla: una versión dañada se salta y rige la anterior."""
        try:
            ahora = ahora or fields.Datetime.now()
            filas = self.sudo().search(
                [('vigente_desde', '<=', ahora)], order='vigente_desde desc, numero desc', limit=VERSIONES_A_MIRAR)
            for version in filas:
                rangos = [(r.precio_desde, r.precio_hasta, r.abono_min) for r in version.rango_ids]
                tramos = [(t.hasta, t.porcentaje) for t in version.tramo_ids]
                problemas = calculo.validar_rangos(rangos) + calculo.validar_tramos(tramos, version.piso)
                if problemas:
                    _logger.error('Abono mínimo por precio (versión %s) dañado: se usa la versión anterior. %s',
                                  version.numero, '; '.join(problemas))
                    continue
                usada = tramos if version.modo == 'total' else rangos
                activo = bool(version.activo) and version.tipo == 'ajuste' and bool(usada)
                return {'version': version.numero, 'activo': activo, 'modo': version.modo, 'rangos': sorted(rangos),
                        'tramos': sorted(tramos), 'piso': version.piso, 'vigente_desde': version.vigente_desde}
        except Exception:  # noqa: BLE001  — una venta no se frena por no poder leer la tabla
            _logger.exception('No se pudo leer la tabla del abono mínimo por precio: no hay abono.')
        return dict(SIN_ABONO)

    @api.model
    def _numero_vigente(self):
        return self._vigentes()['version']

    # ------------------------------------------------------------------------
    # Guardar un cambio
    # ------------------------------------------------------------------------

    @api.model
    def _registrar(self, tipo, activo, rangos, motivo, vigente_desde=None, modo='precio', tramos=(), piso=0.0):
        version = self.sudo().with_context(**{CLAVE_DE_ESCRITURA: ESCRIBIR}).create({
            'tipo': tipo, 'activo': bool(activo), 'modo': modo, 'piso': piso, 'autor': self.env.user.name,
            'motivo': (motivo or '').strip()[:200] or False, 'vigente_desde': vigente_desde or False})
        if rangos:
            self.env['dcasa.abono.rango'].sudo().with_context(**{CLAVE_DE_ESCRITURA: ESCRIBIR}).create([
                {'reglas_id': version.id, 'precio_desde': d, 'precio_hasta': h, 'abono_min': a}
                for d, h, a in rangos])
        if tramos:
            self.env['dcasa.abono.tramo'].sudo().with_context(**{CLAVE_DE_ESCRITURA: ESCRIBIR}).create([
                {'reglas_id': version.id, 'hasta': hasta, 'porcentaje': porcentaje} for hasta, porcentaje in tramos])
        return version

    def _exigir_version_vista(self, version_vista, numero_actual):
        if version_vista is not None and int(version_vista) != int(numero_actual):
            raise UserError(self.env._(
                'Alguien cambió el abono mínimo mientras tenías esta pantalla abierta. No se guardó nada: cierra la '
                'pantalla, ábrela de nuevo para ver lo que rige ahora y vuelve a hacer tu cambio.'))

    @api.model
    def _guardar_desde_pantalla(self, activo, rangos, motivo=None, version_vista=None, vigente_desde=None,
                                modo='precio', tramos=(), piso=0.0):
        """Guarda lo que quedó en la pantalla como una versión nueva. ``rangos`` = ``[(desde, hasta, abono)]``;
        ``tramos`` = ``[(hasta, porcentaje)]``. Se guardan los dos y ``modo`` dice cuál se usa. Devuelve
        la versión, o vacío si no cambió nada. El servidor decide todo: vuelve a comprobar el permiso y valida; si algo
        no cumple, NO se guarda nada y el mensaje dice qué corregir."""
        self._exigir_gerencia()
        actual = self._vigentes()
        self._exigir_version_vista(version_vista, actual['version'])
        problemas = calculo.validar_rangos(rangos) + calculo.validar_tramos(tramos, piso)
        if problemas:
            raise UserError(self.env._('No se guardó nada. Corrige esto y vuelve a guardar:') + '\n'
                            + '\n'.join(f'• {problema}' for problema in problemas))
        rangos = sorted((calculo.a_centavos(d) / 100.0, calculo.a_centavos(h) / 100.0, calculo.a_centavos(a) / 100.0)
                        for d, h, a in rangos)
        tramos = sorted((calculo.a_centavos(hasta) / 100.0, calculo.a_centavos(p) / 100.0) for hasta, p in tramos)
        if activo and modo == 'total' and not tramos:
            raise UserError(self.env._('No se guardó nada. Para encender el abono escribe al menos un tramo.'))
        if activo and modo != 'total' and not rangos:
            raise UserError(self.env._('No se guardó nada. Para encender el abono escribe al menos un rango.'))
        igual = (bool(activo) == actual['activo'] and sorted(actual['rangos']) == rangos and modo == actual['modo']
                 and actual['tramos'] == tramos and calculo.a_centavos(piso) == calculo.a_centavos(actual['piso']))
        if igual:
            return self.browse()
        _logger.info('Abono mínimo por precio: %s guardó la versión %s (activo=%s, modo %s).',
                     self.env.user.login, actual['version'] + 1, activo, modo)
        return self._registrar('ajuste', activo, rangos, motivo, vigente_desde, modo=modo, tramos=tramos, piso=piso)

    @api.model
    def _volver_a_sin_abono(self, motivo=None, version_vista=None):
        """Crea una versión nueva sin abono (apagada y sin rangos). No borra nada del historial."""
        self._exigir_gerencia()
        actual = self._vigentes()
        self._exigir_version_vista(version_vista, actual['version'])
        if not actual['activo'] and not actual['rangos'] and not actual['tramos']:
            raise UserError(self.env._('Ya no hay abono: solo se paga completo. No hay nada que devolver.'))
        _logger.info('Abono mínimo por precio: %s volvió a sin abono.', self.env.user.login)
        return self._registrar('sin_abono', False, [], motivo)
