"""Liquidar a un chofer: un solo botón que deja todo anotado (dinero y contabilidad), sin pasos a mano.

Qué hace **«Liquidar»** (todo en una sola operación; si algo falla, no queda nada a medias):

1. **Efectivo que el chofer entrega**: por cada pedido contra entrega con efectivo por entregar, una línea
«entregado a la
   empresa» en el libro del efectivo (``dcasa.efectivo.movimiento``, el mismo de Caja) y, si el ajuste está encendido,
   el pago de ese efectivo en la factura del cliente (diario de efectivo).
2. **Lo que se le paga al chofer**: por cada envío por pagar de un viaje que entregó, se usa **«Pagar al chofer»**
que ya
   existía (``dcasa.envio.por.pagar._pagar``): la factura del proveedor contra la cuenta de «envíos por pagar» y su pago
   con el diario de los ajustes. No se escribe ningún asiento nuevo aquí: el envío no es venta ni gasto.
3. Un comprobante (``dcasa.chofer.liquidacion``) con lo que se hizo y el saldo; no se edita ni se borra.

**Carreras**: dos personas tocando «Liquidar» a la vez no duplican nada. La operación empieza tomando la ficha del
chofer
con un ``UPDATE`` que no cambia nada (el mismo truco que el cobro del chofer): quien llega después espera y, como
PostgreSQL le dio una foto vieja, recibe «no pude serializar» y Odoo repite TODA la petición con una foto nueva,
donde ya
no queda nada por liquidar. Además el pago de cada envío tiene su propio candado (``_bloquear``).
"""

import logging
from collections import defaultdict

from odoo import SUPERUSER_ID, api, fields, models
from odoo.addons.dcasa_envios.models.por_pagar import puede_pagar
from odoo.addons.website_dcasa.models.transportista import es_de_caja
from odoo.exceptions import AccessError, UserError

from .chofer import frase_saldo, moneda_txt

_logger = logging.getLogger(__name__)

PERMITE = 'dcasa_choferes_auto_liquidacion'
ESCRIBIR = object()  # por RPC el contexto es JSON: este objeto nunca llega
TIPOS = [('efectivo', 'Efectivo que entregó'), ('envio', 'Envío que se le pagó')]


def exigir_para_liquidar(env):
    if not env.su and not (puede_pagar(env.user) and es_de_caja(env.user)):
        raise AccessError(
            env._(
                'Liquidar a un chofer es de Gerencia: se anota el efectivo que entrega y se le paga lo que se le debe.'
            )
        )


class DcasaChoferLiquidacion(models.Model):
    _name = 'dcasa.chofer.liquidacion'
    _description = 'Liquidación de un chofer (no se edita ni se borra)'
    _order = 'id desc'

    name = fields.Char('Número', readonly=True, copy=False, default='/')
    chofer_id = fields.Many2one('dcasa.chofer', 'Chofer', required=True, readonly=True, ondelete='restrict', index=True)
    company_id = fields.Many2one(
        'res.company', 'Empresa', required=True, readonly=True, default=lambda s: s.env.company
    )
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id')
    fecha = fields.Datetime('Cuándo', readonly=True, default=fields.Datetime.now)
    usuario_id = fields.Many2one('res.users', 'La hizo', readonly=True, default=lambda s: s.env.user)
    efectivo_total = fields.Monetary('Efectivo que entregó', readonly=True)
    envios_total = fields.Monetary('Se le pagó por sus envíos', readonly=True)
    neto = fields.Monetary(
        'Saldo neto',
        readonly=True,
        help='Lo que se le pagó menos el efectivo que entregó. Positivo: la tienda puso dinero; '
        'negativo: el chofer puso dinero.',
    )
    neto_frase = fields.Char('Saldo neto', compute='_compute_neto_frase')
    nota = fields.Text('Lo que no se pudo', readonly=True)
    linea_ids = fields.One2many('dcasa.chofer.liquidacion.linea', 'liquidacion_id', 'Detalle', readonly=True)

    @api.depends('neto')
    def _compute_neto_frase(self):
        for liquidacion in self:
            liquidacion.neto_frase = frase_saldo(self.env, liquidacion.neto, liquidado=True)

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get(PERMITE) is not ESCRIBIR:
            raise AccessError(self.env._('Una liquidación solo la crea el botón «Liquidar».'))
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                vals['name'] = self.env['ir.sequence'].sudo().next_by_code('dcasa.chofer.liquidacion') or '/'
        return super().create(vals_list)

    def write(self, vals):
        if self.env.context.get(PERMITE) is not ESCRIBIR:
            raise UserError(self.env._('Una liquidación no se edita: es el comprobante de lo que se hizo.'))
        return super().write(vals)

    def unlink(self):
        raise UserError(self.env._('Una liquidación no se borra: es el comprobante de lo que se hizo.'))


class DcasaChoferLiquidacionLinea(models.Model):
    _name = 'dcasa.chofer.liquidacion.linea'
    _description = 'Renglón de la liquidación de un chofer'
    _order = 'id'

    liquidacion_id = fields.Many2one(
        'dcasa.chofer.liquidacion', required=True, ondelete='cascade', index=True, readonly=True
    )
    tipo = fields.Selection(TIPOS, 'Qué es', required=True, readonly=True)
    orden_id = fields.Many2one('sale.order', 'Pedido', readonly=True, ondelete='restrict')
    currency_id = fields.Many2one('res.currency', related='liquidacion_id.currency_id')
    monto = fields.Monetary('Monto', readonly=True)
    movimiento_id = fields.Many2one(
        'dcasa.efectivo.movimiento', 'Libro del efectivo', readonly=True, ondelete='restrict'
    )
    envio_id = fields.Many2one('dcasa.envio.por.pagar', 'Envío por pagar', readonly=True, ondelete='restrict')
    factura_id = fields.Many2one('account.move', 'Factura del chofer', readonly=True, ondelete='restrict')
    pago_id = fields.Many2one('account.payment', 'Pago al chofer', readonly=True, ondelete='restrict')
    cobro_cliente_id = fields.Many2one(
        'account.payment', 'Cobro en la factura del cliente', readonly=True, ondelete='restrict'
    )
    detalle = fields.Char('Detalle', readonly=True)

    def write(self, vals):
        if self.env.context.get(PERMITE) is not ESCRIBIR:
            raise UserError(self.env._('Una liquidación no se edita: es el comprobante de lo que se hizo.'))
        return super().write(vals)

    def unlink(self):
        if self.env.context.get(PERMITE) is not ESCRIBIR:
            raise UserError(self.env._('Una liquidación no se borra: es el comprobante de lo que se hizo.'))
        return super().unlink()


class DcasaChoferLiquidar(models.Model):
    _inherit = 'dcasa.chofer'

    # ------------------------------------------------------------------------
    # Lo pendiente
    # ------------------------------------------------------------------------

    def _cuenta_pendiente(self):
        """Lo que hoy hay por liquidar de este chofer, sin cambiar nada:

        ``efectivo``: ``[{'salida', 'orden', 'monto'}]`` (por pedido: cobrado menos entregado).
        ``envios``: ``[{'envio', 'orden', 'monto', 'fecha', 'viaje'}]`` (viajes ENTREGADOS por él y todavía no pagados).
        ``bloqueados``: ``[{'envio', 'orden', 'motivo'}]`` (no se pueden pagar solos: la factura cambió).
        ``esperando``: entregas que él marcó entregadas pero cuya salida de bodega todavía no está validada (aún no
        hay nada que pagarle por ellas).
        ``avisos``: textos para quien liquida.
        """
        self.ensure_one()
        chofer = self.sudo()
        moneda = self.env.company.currency_id
        efectivo = []
        transportista = chofer.transportista_id
        if transportista:
            grupos = (
                self.env['dcasa.efectivo.movimiento']
                .sudo()
                ._read_group([('transportista_id', '=', transportista.id)], ['picking_id', 'tipo'], ['monto:sum'])
            )
            por_salida = defaultdict(float)
            for salida, tipo, monto in grupos:
                por_salida[salida.id] += monto if tipo == 'cobrado' else -monto
            salidas = self.env['stock.picking'].sudo().browse([i for i, m in por_salida.items() if m > 0.004])
            for salida in salidas.sorted('id'):
                efectivo.append(
                    {'salida': salida, 'orden': salida.sale_id, 'monto': moneda.round(por_salida[salida.id])}
                )
        envios, bloqueados, avisos = [], [], []
        filas = (
            self.env['dcasa.chofer.cuenta']
            .sudo()
            .search(
                [
                    ('chofer_id', '=', chofer.id),
                    ('situacion', '=', 'pendiente'),
                    ('estado_entrega', '=', 'entregada'),
                    ('company_id', 'in', self.env.companies.ids),
                ],
                order='fecha, id',
            )
        )
        for fila in filas:
            envio = fila.envio_id
            if envio.estado != 'por_pagar':
                continue
            vivo = envio._monto_cambio()
            if vivo is not None:
                bloqueados.append(
                    {
                        'envio': envio,
                        'orden': envio.orden_id,
                        'motivo': self.env._(
                            'La factura cambió después del despacho (era %(antes)s y hoy es %(hoy)s): Gerencia y la '
                            'contadora '
                            'deciden cuánto se le paga.',
                            antes=moneda_txt(self.env, envio.monto),
                            hoy=moneda_txt(self.env, vivo),
                        ),
                    }
                )
                continue
            falta = self.env['dcasa.transportista']._falta_cobrar(fila.entrega_id.sudo().picking_id)
            if falta > 0:
                bloqueados.append(
                    {
                        'envio': envio,
                        'orden': envio.orden_id,
                        'motivo': self.env._(
                            'Todavía falta cobrarle %(falta)s al cliente: el envío se le paga al chofer cuando ese '
                            'dinero '
                            'esté registrado.',
                            falta=moneda_txt(self.env, falta),
                        ),
                    }
                )
                continue
            envios.append(
                {
                    'envio': envio,
                    'orden': envio.orden_id,
                    'monto': moneda.round(envio.monto),
                    'fecha': fila.fecha,
                    'viaje': fila.entrega_id,
                }
            )
            if chofer.tarifa_entrega and moneda.compare_amounts(envio.monto, chofer.tarifa_entrega):
                avisos.append(
                    self.env._(
                        '%(pedido)s: el envío vale %(envio)s y su tarifa acordada es %(tarifa)s. Se le paga lo que el '
                        'cliente pagó por el envío.',
                        pedido=envio.orden_id.name,
                        envio=moneda_txt(self.env, envio.monto),
                        tarifa=moneda_txt(self.env, chofer.tarifa_entrega),
                    )
                )
        esperando = (
            self.env['dcasa.chofer.entrega']
            .sudo()
            .search(
                [
                    ('chofer_id', '=', chofer.id),
                    ('estado', '=', 'entregada'),
                    ('picking_id.state', '!=', 'done'),
                    ('picking_id.state', '!=', 'cancel'),
                ]
            )
        )
        if envios and not chofer.contacto_pago_id:
            avisos.append(self.env._('Falta su contacto para pagarle: se crea solo al liquidar.'))
        empresa = self.env.company
        faltan = empresa._dcasa_envio_faltan_para_pagar(chofer.contacto_pago_id or chofer) if envios else []
        if faltan:
            avisos.append(empresa._dcasa_envio_texto_faltan(faltan))
        return {
            'efectivo': efectivo,
            'envios': envios,
            'bloqueados': bloqueados,
            'esperando': esperando,
            'avisos': avisos,
            'faltan': faltan,
        }

    # ------------------------------------------------------------------------
    # Liquidar
    # ------------------------------------------------------------------------

    def _tomar_para_liquidar(self):
        """Toma la ficha para esta operación: un ``UPDATE`` que no cambia nada. Quien llega después espera y recibe «no
        pude serializar» (Odoo repite su petición con una foto nueva) en vez de decidir con datos viejos."""
        self.ensure_one()
        self.env.cr.execute('UPDATE dcasa_chofer SET write_date = write_date WHERE id = %s', [self.id])
        self.env.invalidate_all()

    def _cobrar_en_la_factura(self, orden, monto, liquidacion):
        """El pago del efectivo entregado en la factura del cliente (diario de efectivo). Devuelve ``(pago, resto)``:
        ``resto`` es lo que no cupo en ninguna factura (todo, si no hay factura por cobrar o no hay diario de efectivo);
        quien llama lo dice en el comprobante para que Caja lo registre."""
        orden = orden.sudo()
        diario = self.env['account.journal'].search(
            [('type', '=', 'cash'), ('company_id', '=', orden.company_id.id)], limit=1
        )
        facturas = orden.invoice_ids.filtered(
            lambda f: f.move_type == 'out_invoice' and f.state == 'posted' and f.amount_residual > 0
        )
        if not diario or not facturas:
            return self.env['account.payment'], monto
        pagos = self.env['account.payment']
        restante = monto
        for factura in facturas.sorted('id'):
            if restante <= 0:
                break
            parte = min(restante, factura.amount_residual)
            registro = (
                self.env['account.payment.register']
                .with_company(factura.company_id)
                .with_context(active_model='account.move', active_ids=factura.ids)
                .create(
                    {
                        'journal_id': diario.id,
                        'payment_date': fields.Date.context_today(self),
                        'amount': parte,
                        'communication': self.env._(
                            'Efectivo entregado por %(chofer)s (%(liq)s)', chofer=self.name, liq=liquidacion.name
                        ),
                    }
                )
            )
            pagos |= registro._create_payments()[:1]
            restante -= parte
        return pagos[:1], orden.currency_id.round(restante)

    def _repartir_lo_recibido(self, items, recibido):
        """Reparte el efectivo contado entre los pedidos, del más viejo al más nuevo: ``[(item, monto)]``. Lo que falte
        sigue a nombre del chofer. ``None``: lo entregó todo."""
        moneda = self.env.company.currency_id
        if recibido is None:
            return [(item, item['monto']) for item in items]
        total = moneda.round(sum(item['monto'] for item in items))
        if moneda.compare_amounts(recibido, 0) < 0 or moneda.compare_amounts(recibido, total) > 0:
            raise UserError(
                self.env._(
                    'Escribiste %(recibido)s, pero %(chofer)s tiene que entregar %(total)s: cuenta otra vez el '
                    'efectivo. Si '
                    'cobró un pedido que no está anotado, anótalo primero.',
                    recibido=moneda_txt(self.env, recibido),
                    chofer=self.name,
                    total=moneda_txt(self.env, total),
                )
            )
        reparto, queda = [], recibido
        for item in items:
            parte = moneda.round(min(item['monto'], queda))
            if parte > 0:
                reparto.append((item, parte))
                queda = moneda.round(queda - parte)
        return reparto

    def _llevar_a_la_factura(self, orden, monto, liquidacion, no_pudo):
        """Registra el efectivo en la factura del cliente. Lo que no entre se dice en ``no_pudo``; devuelve el pago."""
        try:
            with self.env.cr.savepoint():
                cobro, resto = self._cobrar_en_la_factura(orden, monto, liquidacion)
        except (UserError, AccessError) as error:
            no_pudo.append(
                self.env._(
                    '%(pedido)s: el efectivo quedó entregado, pero no pude registrarlo en la '
                    'factura (%(motivo)s). Regístralo en la factura.',
                    pedido=orden.name,
                    motivo=error.args[0],
                )
            )
            return self.env['account.payment']
        if resto > 0:
            no_pudo.append(
                self.env._(
                    '%(pedido)s: recibiste el efectivo, pero %(resto)s no se registró en ninguna factura '
                    '(no hay factura publicada por cobrar o falta el diario de efectivo). Regístralo en la '
                    'factura para que el pedido no quede como sin pagar.',
                    pedido=orden.name,
                    resto=moneda_txt(self.env, resto),
                )
            )
        return cobro

    def _liquidar(self, recibido=None):
        """El botón «Liquidar» (ver la nota del módulo). ``recibido``: el efectivo que la persona contó (``None``: todo
        lo que tenía que entregar). Devuelve la liquidación."""
        self.ensure_one()
        exigir_para_liquidar(self.env)
        self._preparar_cuentas()
        self._tomar_para_liquidar()
        pendiente = self._cuenta_pendiente()
        if not pendiente['efectivo'] and not pendiente['envios']:
            if pendiente['bloqueados']:
                raise UserError(
                    self.env._(
                        'Lo que queda por pagarle no se puede hacer solo: %s',
                        ' '.join(b['motivo'] for b in pendiente['bloqueados']),
                    )
                )
            raise UserError(self.env._('%s no tiene nada por liquidar ahora.', self.name))
        if pendiente['faltan']:
            raise UserError(self.env.company._dcasa_envio_texto_faltan(pendiente['faltan']))
        reparto = self._repartir_lo_recibido(pendiente['efectivo'], recibido)
        if not reparto and not pendiente['envios']:
            raise UserError(self.env._('Escribe cuánto efectivo te entregó %s.', self.name))
        ajustes = self.env['dcasa.chofer.ajustes']._vigentes_auto()
        Linea = self.env['dcasa.chofer.liquidacion.linea'].with_context(**{PERMITE: ESCRIBIR})
        liquidacion = (
            self.env['dcasa.chofer.liquidacion']
            .with_context(**{PERMITE: ESCRIBIR})
            .sudo()
            .create({'chofer_id': self.id, 'company_id': self.env.company.id, 'usuario_id': self.env.user.id})
        )
        lineas, no_pudo = [], []
        efectivo_total = envios_total = 0.0
        for item, monto in reparto:
            movimiento = (
                self.env['dcasa.efectivo.movimiento']
                .with_user(SUPERUSER_ID)
                ._registrar(item['salida'], 'entregado', monto, self.env._('Liquidación %s', liquidacion.name))
            )
            cobro = self.env['account.payment']
            if ajustes['cobrar_factura_al_liquidar']:
                cobro = self._llevar_a_la_factura(item['orden'], monto, liquidacion, no_pudo)
            lineas.append(
                {
                    'tipo': 'efectivo',
                    'orden_id': item['orden'].id,
                    'monto': monto,
                    'movimiento_id': movimiento.id,
                    'cobro_cliente_id': cobro.id or False,
                    'detalle': self.env._('Entregó el efectivo del pedido %s', item['orden'].name),
                }
            )
            efectivo_total += monto
        falta = self.env.company.currency_id.round(sum(i['monto'] for i in pendiente['efectivo']) - efectivo_total)
        if falta > 0:
            no_pudo.append(
                self.env._(
                    'Entregó %(entrego)s en efectivo y le faltan %(falta)s: siguen a su nombre como «efectivo por '
                    'entregar».',
                    entrego=moneda_txt(self.env, efectivo_total),
                    falta=moneda_txt(self.env, falta),
                )
            )
        contacto = self.contacto_pago_id
        for item in pendiente['envios']:
            envio = item['envio']
            try:
                with self.env.cr.savepoint():
                    respuesta = envio._pagar(chofer=contacto)
            except (UserError, AccessError) as error:
                no_pudo.append(
                    self.env._(
                        '%(pedido)s: no se pudo pagar el envío (%(motivo)s).',
                        pedido=item['orden'].name,
                        motivo=error.args[0],
                    )
                )
                continue
            if respuesta.get('repetido'):
                no_pudo.append(respuesta['mensaje'])
                continue
            envio = envio.sudo()
            lineas.append(
                {
                    'tipo': 'envio',
                    'orden_id': item['orden'].id,
                    'monto': item['monto'],
                    'envio_id': envio.id,
                    'factura_id': envio.factura_id.id,
                    'pago_id': envio.pago_id.id,
                    'detalle': self.env._('Envío del pedido %s', item['orden'].name),
                }
            )
            envios_total += item['monto']
        for bloqueado in pendiente['bloqueados']:
            no_pudo.append(f'{bloqueado["orden"].name}: {bloqueado["motivo"]}')
        moneda = self.env.company.currency_id
        liquidacion.with_context(**{PERMITE: ESCRIBIR}).write(
            {
                'efectivo_total': moneda.round(efectivo_total),
                'envios_total': moneda.round(envios_total),
                'neto': moneda.round(envios_total - efectivo_total),
                'nota': '\n'.join(no_pudo) or False,
            }
        )
        Linea.sudo().create([{**vals, 'liquidacion_id': liquidacion.id} for vals in lineas])
        self._rastro(
            self.env._(
                'Liquidación %(num)s hecha por %(quien)s: entregó %(ef)s en efectivo y se le pagó %(pag)s por sus '
                'envíos.',
                num=liquidacion.name,
                quien=self.env.user.name,
                ef=moneda_txt(self.env, efectivo_total),
                pag=moneda_txt(self.env, envios_total),
            )
        )
        return self.env['dcasa.chofer.liquidacion'].browse(liquidacion.id)
