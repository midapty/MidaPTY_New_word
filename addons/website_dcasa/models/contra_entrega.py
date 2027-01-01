"""Pago contra entrega: el cliente paga al recibir (docs/superpowers/specs/2026-11-29-pago-contra-entrega-diseno.md).

Se reutiliza lo que trae Odoo 19 (módulo ``delivery``): el modo «cash_on_delivery» del proveedor de pago ``custom``. Al
elegirlo, la transacción queda **pendiente** y Odoo confirma el pedido solo (se crea la entrega y se reservan las
existencias). Nunca marca nada como pagado. Lo que se agrega aquí:

* **Proveedor propio** «Pago contra entrega» (``dcasa_contra_entrega``), con su método de pago, para que no se junte con
  «Pago en la tienda» (que usa el mismo modo de Odoo y aparta el pedido para pagarlo en el local).
* **Solo se ofrece cuando aplica** (``_dcasa_contra_entrega_motivo``): entrega a domicilio (nunca «Retiro en tienda»),
  la ubicación que la tienda exige para entregar (la regla la pone ``dcasa_ubicacion``), un total mayor que cero y por
  debajo del tope de Ajustes › Tienda en línea (vacío = sin tope). No basta con ocultarlo: la transacción se vuelve a
  revisar al crearse y al quedar pendiente (un cliente puede mandar la petición a mano o cambiar el carrito después).
* **El pedido queda «por confirmar»**: confirmado y con las existencias apartadas, pero la entrega **no se puede
  validar** hasta que una persona del equipo pulse «Confirmar contra entrega» (quién y cuándo quedan en el pedido).
* **Nunca se marca pagado solo**: nadie sin cuenta del equipo puede dar por hecha la transacción. El cobro lo registra
  una persona (factura pagada); de ahí cuelgan los puntos y las comisiones, como siempre.
* **«Cobrar al entregar»** = total del pedido menos lo ya cobrado (se calcula del pedido, no se escribe a mano).
* **«No se entregó»**: cancela la entrega (las existencias vuelven), el pedido y la transacción, y deja una nota. Si la
  entrega ya salió no se anula: se hace una devolución.
* **No vence como apartado**: el barrido nocturno de apartados no toca estos pedidos (models/sale_order.py).
* **Vence solo si se fija un plazo** (revisión adversarial M1): un cron nocturno anula los pedidos que siguen «por
  confirmar» pasados N días (Ajustes › Tienda › Pago contra entrega › «Días para confirmar»; vacío o 0 = no vence, no
  hay valor de fábrica). Libera las existencias y deja una nota; no toca lo que ya tiene cobro, factura publicada,
  efectivo anotado o entrega hecha. **Recomendación a Tommalo: fijar un N (unos pocos días) y un tope de monto**: sin
  ellos, carritos que nadie confirma pueden acaparar existencias indefinidamente.
"""
import logging
from datetime import timedelta

from odoo import SUPERUSER_ID, api, fields, models
from odoo.addons.payment import utils as payment_utils
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.misc import format_amount

_logger = logging.getLogger(__name__)

NOMBRE_CONTRA_ENTREGA = 'Pago contra entrega'
CODIGO_METODO = 'contra_entrega'
PARAMETRO_TOPE = 'website_dcasa.contra_entrega_tope'
PARAMETRO_DIAS = 'website_dcasa.contra_entrega_dias'

# Las marcas del pedido las escribe solo el código del sistema: por RPC el contexto es JSON y nunca trae este objeto.
CLAVE_CONTEXTO = 'website_dcasa_contra_entrega_escribir'
ESCRIBIR = object()
MARCAS = ('dcasa_contra_entrega', 'dcasa_contra_entrega_por_confirmar', 'dcasa_contra_entrega_confirmo_id',
          'dcasa_contra_entrega_confirmado_el')


def tope_de_contra_entrega(env):
    """El monto máximo para pagar contra entrega (Ajustes › Tienda en línea), o ``0.0`` si está vacío (sin tope)."""
    valor = env['ir.config_parameter'].sudo().get_param(PARAMETRO_TOPE)
    try:
        return max(float(valor), 0.0) if valor not in (None, False, '') else 0.0
    except (TypeError, ValueError):
        return 0.0


def dias_para_confirmar(env):
    """Días que un pedido contra entrega puede seguir «por confirmar» antes de anularse, o ``0`` si está vacío (no
    vence). Sin valor de fábrica: lo decide Tommalo."""
    valor = env['ir.config_parameter'].sudo().get_param(PARAMETRO_DIAS)
    try:
        return max(int(float(valor)), 0) if valor not in (None, False, '') else 0
    except (TypeError, ValueError):
        return 0



def monto_como_en_la_tienda(env, monto, moneda):
    """El monto escrito con el formato de la tienda (idioma es_419 y sus separadores de la base), igual que lo ve el
    cliente. Una sola función para el chofer, la nota de entrega y las pruebas."""
    return format_amount(env(context=dict(env.context, lang='es_419')), monto, moneda)


class PaymentProvider(models.Model):
    _inherit = 'payment.provider'

    dcasa_contra_entrega = fields.Boolean(
        'Es el pago contra entrega', copy=False,
        help='Marca el proveedor «Pago contra entrega» de la tienda: solo se ofrece con entrega a domicilio y con la '
             'ubicación del cliente. Se apaga o se enciende como cualquier proveedor de pago.')

    def _get_default_payment_method_codes(self):
        self.ensure_one()
        if self.dcasa_contra_entrega:
            return {CODIGO_METODO}
        return super()._get_default_payment_method_codes()

    @api.model
    def _get_compatible_providers(self, *args, sale_order_id=None, report=None, **kwargs):
        """El pago contra entrega solo sale si el pedido cumple las reglas (ver ``_dcasa_contra_entrega_motivo``)."""
        proveedores = super()._get_compatible_providers(*args, sale_order_id=sale_order_id, report=report, **kwargs)
        nuestros = proveedores.filtered('dcasa_contra_entrega')
        if not nuestros:
            return proveedores
        orden = self.env['sale.order'].sudo().browse(sale_order_id).exists() if sale_order_id else None
        motivo = orden._dcasa_contra_entrega_motivo() if orden else self.env._('Falta el pedido que se va a pagar.')
        if not motivo:
            return proveedores
        payment_utils.add_to_report(report, nuestros, available=False, reason=motivo)
        return proveedores - nuestros


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _dcasa_es_contra_entrega(self):
        return self.sudo().provider_id.dcasa_contra_entrega

    def _dcasa_quien_es_del_equipo(self):
        """¿Quien hace esto es una persona del equipo (o el sistema)? Ojo: en las rutas de la tienda el entorno va con
        ``sudo``, pero el usuario sigue siendo el visitante."""
        usuario = self.env['res.users'].sudo().browse(self.env.uid)
        return self.env.uid == SUPERUSER_ID or usuario._is_internal()

    @api.model_create_multi
    def create(self, vals_list):
        transacciones = super().create(vals_list)
        for tx in transacciones.filtered(lambda t: t._dcasa_es_contra_entrega()):
            tx._dcasa_exigir_contra_entrega_valido()
        return transacciones

    def _dcasa_exigir_contra_entrega_valido(self):
        """Nadie crea una transacción de pago contra entrega que no aplique (la lista de métodos la oculta, pero la
        petición se puede mandar a mano): proveedor apagado, sin pedido, otra forma de pago, retiro, sin ubicación,
        sobre el tope o con un monto que no es el del pedido."""
        self.ensure_one()
        proveedor = self.sudo().provider_id
        if proveedor.state == 'disabled' or (not proveedor.is_published and not self._dcasa_quien_es_del_equipo()):
            raise ValidationError(self.env._('El pago contra entrega no está disponible por ahora.'))
        ordenes = self.sudo().sale_order_ids
        if len(ordenes) != 1 or self.operation not in ('online_direct', 'online_redirect', 'offline'):
            raise ValidationError(self.env._('El pago contra entrega solo se elige al pagar un pedido.'))
        motivo = ordenes._dcasa_contra_entrega_motivo()
        if motivo:
            raise ValidationError(motivo)
        moneda = ordenes.currency_id
        if moneda.compare_amounts(self.amount, 0) <= 0 or moneda.compare_amounts(self.amount, ordenes.amount_total) > 0:
            raise ValidationError(self.env._('El monto no coincide con el total del pedido. Actualiza la página.'))

    def _set_pending(self, *args, **kwargs):
        """Al quedar pendiente se vuelve a revisar el pedido (el cliente pudo cambiar el carrito o la entrega después
        de elegir). Si ya no aplica, la transacción se cancela y el pedido NO se confirma; si aplica, el pedido queda
        marcado «por confirmar»."""
        pendientes = super()._set_pending(*args, **kwargs)
        for tx in pendientes.filtered(lambda t: t._dcasa_es_contra_entrega()):
            ordenes = tx.sudo().sale_order_ids
            motivo = ordenes._dcasa_contra_entrega_motivo() if len(ordenes) == 1 else self.env._(
                'El pago contra entrega es de un solo pedido.')
            if motivo:
                tx._set_canceled(state_message=motivo)
            else:
                ordenes._dcasa_contra_entrega_marcar()
        return pendientes

    def _dcasa_desmarcar_pedidos(self):
        """Una transacción contra entrega que pasa a cancelada o con error ya no deja su marca en un pedido que sigue
        sin confirmar (el cliente cambió a «Retiro en tienda», pasó el tope…): si no, ese pedido se pagaría con otra
        forma de contado y se confirmaría con las marcas de contra entrega y sin el filtro. Si queda otra transacción
        contra entrega viva en el pedido, la marca se queda."""
        for tx in self.filtered(lambda t: t.state in ('cancel', 'error') and t._dcasa_es_contra_entrega()):
            for orden in tx.sudo().sale_order_ids.filtered(lambda o: o.state in ('draft', 'sent')
                                                           and o.dcasa_contra_entrega):
                viva = orden.transaction_ids.filtered(
                    lambda t: t.state in ('draft', 'pending', 'authorized', 'done') and t._dcasa_es_contra_entrega())
                if not viva:
                    orden._dcasa_ce_escribir(dcasa_contra_entrega=False, dcasa_contra_entrega_por_confirmar=False)

    def _set_canceled(self, *args, **kwargs):
        # Odoo lo llama con el mensaje de estado como argumento posicional (p. ej. el cron de Tilopay): se pasa tal
        # cual.
        resultado = super()._set_canceled(*args, **kwargs)
        self._dcasa_desmarcar_pedidos()
        return resultado

    def _set_error(self, *args, **kwargs):
        resultado = super()._set_error(*args, **kwargs)
        self._dcasa_desmarcar_pedidos()
        return resultado

    def _post_process(self):
        # Última revisión antes de que Odoo confirme el pedido: lo que dejó de aplicar no se confirma.
        invalidas = self.browse()
        for tx in self.filtered(lambda t: t.state == 'pending' and t._dcasa_es_contra_entrega()):
            ordenes = tx.sudo().sale_order_ids
            motivo = ordenes._dcasa_contra_entrega_motivo() if len(ordenes) == 1 else 'varios'
            if motivo and ordenes.filtered(lambda o: o.state in ('draft', 'sent')):
                tx._set_canceled(state_message=motivo if motivo != 'varios' else None)
                invalidas |= tx
            else:
                # Si algo dejó la transacción pendiente sin pasar por ``_set_pending``, el pedido igual queda marcado.
                ordenes.filtered(lambda o: o.state in ('draft', 'sent'))._dcasa_contra_entrega_marcar()
                if len(ordenes) == 1 and ordenes.currency_id.compare_amounts(tx.amount, ordenes.amount_total):
                    ordenes._dcasa_nota_total_cambio(tx.amount)
        return super(PaymentTransaction, self - invalidas)._post_process()

    def _dcasa_exigir_equipo_para_cobrar(self):
        """Dar por hecho el pago contra entrega es cosa de una persona del equipo, nunca del cliente."""
        for tx in self.filtered(lambda t: t._dcasa_es_contra_entrega()):
            if not tx._dcasa_quien_es_del_equipo():
                raise AccessError(self.env._('Solo una persona del equipo puede registrar el cobro contra entrega.'))

    def _set_done(self, *args, **kwargs):
        self._dcasa_exigir_equipo_para_cobrar()
        return super()._set_done(*args, **kwargs)

    def _set_authorized(self, *args, **kwargs):
        self._dcasa_exigir_equipo_para_cobrar()
        return super()._set_authorized(*args, **kwargs)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_contra_entrega = fields.Boolean(
        'Pago contra entrega', copy=False, readonly=True, tracking=True, index='btree_not_null',
        help='El cliente eligió pagar al recibir. No está pagado: la persona que entrega cobra y alguien del equipo '
             'registra el cobro.')
    dcasa_contra_entrega_por_confirmar = fields.Boolean(
        'Contra entrega por confirmar', copy=False, readonly=True, tracking=True, index='btree_not_null',
        help='Las existencias están apartadas, pero la entrega no sale hasta que alguien del equipo confirme el '
             'pedido con el cliente (y cotice el envío si falta).')
    dcasa_contra_entrega_confirmo_id = fields.Many2one(
        'res.users', 'Contra entrega confirmada por', copy=False, readonly=True)
    dcasa_contra_entrega_confirmado_el = fields.Datetime('Contra entrega confirmada el', copy=False, readonly=True)
    dcasa_cobrar_al_entregar = fields.Monetary(
        'Cobrar al entregar', compute='_compute_dcasa_cobrar_al_entregar', compute_sudo=True,
        currency_field='currency_id',
        help='Lo que la persona que entrega debe cobrar: el total del pedido (productos, envío e ITBMS) menos lo ya '
             'cobrado. Se calcula del pedido.')

    # --- Las marcas solo las escribe el sistema ---------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get(CLAVE_CONTEXTO) is not ESCRIBIR:
            vals_list = [{k: v for k, v in vals.items() if k not in MARCAS} for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if any(clave in vals for clave in MARCAS) and self.env.context.get(CLAVE_CONTEXTO) is not ESCRIBIR:
            raise UserError(self.env._(
                'Las marcas del pago contra entrega las pone el sistema, no se escriben a mano.'))
        return super().write(vals)

    def _dcasa_ce_escribir(self, **marcas):
        """Único camino para escribir las marcas de contra entrega."""
        self.sudo().with_context(**{CLAVE_CONTEXTO: ESCRIBIR}).write(marcas)

    # --- Cuánto cobrar ----------------------------------------------------------------------------------------------

    @api.depends('dcasa_contra_entrega', 'state', 'amount_total', 'currency_id', 'invoice_ids.state',
                 'invoice_ids.amount_residual', 'invoice_ids.amount_total', 'transaction_ids.state',
                 'transaction_ids.amount')
    def _compute_dcasa_cobrar_al_entregar(self):
        for orden in self:
            orden.dcasa_cobrar_al_entregar = (
                orden._dcasa_por_cobrar() if orden.dcasa_contra_entrega and orden.state == 'sale' else 0.0)

    def _dcasa_ya_cobrado(self):
        """Lo ya cobrado del pedido: lo pagado de sus facturas publicadas o lo confirmado por la pasarela, lo que sea
        mayor (el pago de una pasarela concilia la factura: contar los dos sería contar el mismo dinero dos veces).
        La transacción contra entrega pendiente NO cuenta: no hay dinero todavía."""
        return max(self._dcasa_cobrado_por_via())

    def _dcasa_cobrado_por_via(self, excepto=None):
        """``(en facturas publicadas, en la pasarela)``, sin contar la transacción ``excepto``."""
        self.ensure_one()
        orden = self.sudo()
        # Una factura anulada con nota de crédito queda en cero sin que haya entrado dinero: no cuenta como cobrada.
        facturas = orden.invoice_ids.filtered(
            lambda f: f.move_type == 'out_invoice' and f.state == 'posted' and f.payment_state != 'reversed')
        en_facturas = sum(f.amount_total - f.amount_residual for f in facturas)
        en_pasarela = sum(t.amount for t in orden.transaction_ids
                          if t.state in ('authorized', 'done') and t != excepto)
        return en_facturas, en_pasarela

    def _dcasa_por_cobrar(self):
        self.ensure_one()
        orden = self.sudo()
        return max(orden.currency_id.round(orden.amount_total - orden._dcasa_ya_cobrado()), 0.0)

    def _dcasa_monto_a_cobrar_ahora(self, excepto=None):
        """Lo que una transacción de pasarela (Tilopay, Yappy) debe cobrar AHORA por este pedido. La ÚNICA función de
        cifras que ellas miran: de fábrica es el total del pedido (el pago completo, como siempre). ``excepto`` es la
        transacción que se está revisando (no cuenta como ya pagada). ``dcasa_abono_precio`` la cambia para el pedido
        con abono (el abono congelado y luego el saldo). Quien la sobrescriba NO debe debilitar nada: el monto de la
        transacción tiene que ser EXACTAMENTE el que devuelve esta función."""
        self.ensure_one()
        return self.amount_total

    def _dcasa_es_el_saldo(self, monto, excepto=None):
        """¿``monto`` es justo lo que falta de un pedido que ya pagó su parte en línea? Entonces el dinero que ya tiene
        no es «el mismo pago por otra vía» y la pasarela lo puede cobrar. De fábrica no hay pedidos así
        (``dcasa_abono_precio`` lo contesta)."""
        self.ensure_one()
        return False

    def _dcasa_monto_txt(self, monto=None):
        """Un monto escrito igual que en la tienda: «$ 31,03» (coma en los decimales, español de Panamá), nunca «$
        31.03».
        Sin ``monto`` es lo que falta por cobrar. Lo usan la nota de entrega, la página del chofer y sus cobros."""
        self.ensure_one()
        orden = self.sudo()
        monto = orden._dcasa_por_cobrar() if monto is None else monto
        return monto_como_en_la_tienda(self.env, monto, orden.currency_id)

    def _dcasa_cobrar_texto(self):
        """«Cobrar al entregar: $ 25.00» para la nota de entrega y la página del motorizado, o ``''`` si el pedido no es
        contra entrega (o no hay nada por cobrar)."""
        self.ensure_one()
        orden = self.sudo()
        if not orden.dcasa_contra_entrega or orden.state != 'sale' or not orden._dcasa_por_cobrar():
            return ''
        return self.env._('Cobrar al entregar: %(monto)s', monto=orden._dcasa_monto_txt())

    # --- ¿Aplica el pago contra entrega? ----------------------------------------------------------------------------

    def _dcasa_contra_entrega_falta_ubicacion(self):
        """``''`` si el pedido tiene lo que la tienda exige de la ubicación para entregar a domicilio; si no, el motivo.
        Aquí no hay nada que mirar: ``dcasa_ubicacion`` lo completa."""
        self.ensure_one()
        return ''

    def _dcasa_carrier_cobra_al_entregar(self):
        """¿Quien lleva este pedido puede cobrarlo en la puerta? Aquí, solo la «Entrega a domicilio» de la tienda."""
        self.ensure_one()
        return self.sudo().carrier_id.dcasa_por_cotizar

    def _dcasa_contra_entrega_motivo(self, monto=None):
        """``''`` si el pedido puede pagarse contra entrega; si no, por qué no (en palabras sencillas). ``monto`` es lo
        que se cobraría al entregar (el tope se compara con él): de fábrica el total; con abono, el SALDO."""
        self.ensure_one()
        orden = self.sudo()
        if orden.state not in ('draft', 'sent'):
            return self.env._('El pedido ya no está por pagar.')
        if not orden._has_deliverable_products():
            return self.env._('Pagar contra entrega es para pedidos con productos que se entregan.')
        carrier = orden.carrier_id
        if not carrier or not carrier.allow_cash_on_delivery or not orden._dcasa_carrier_cobra_al_entregar():
            return self.env._('El pago contra entrega es solo con entrega a domicilio (no con retiro en tienda).')
        moneda = orden.currency_id
        if moneda.compare_amounts(orden.amount_total, 0) <= 0:
            return self.env._('El pedido no tiene nada que cobrar.')
        tope = tope_de_contra_entrega(self.env)
        por_cobrar = orden.amount_total if monto is None else monto
        if tope and moneda.compare_amounts(por_cobrar, tope) > 0:
            return self.env._('El pago contra entrega tiene un monto máximo de %(simbolo)s %(tope).2f.',
                              simbolo=moneda.symbol or '$', tope=tope)
        return orden._dcasa_contra_entrega_falta_ubicacion()

    def _dcasa_contra_entrega_marcar(self):
        """El cliente eligió pagar contra entrega: el pedido queda «por confirmar» y marcado, sin vencer."""
        for orden in self.filtered(lambda o: not o.dcasa_contra_entrega):
            orden._dcasa_ce_escribir(dcasa_contra_entrega=True, dcasa_contra_entrega_por_confirmar=True,
                                     dcasa_apartado_vence=False)

    def _dcasa_nota_total_cambio(self, monto_elegido):
        """El total cambió entre que el cliente eligió y que el pedido se confirmó: queda dicho en el pedido."""
        for orden in self:
            orden.sudo().message_post(
                body=self.env._(
                    'El total cambió después de elegir pagar contra entrega: eligió con %(antes).2f y ahora son '
                    '%(ahora).2f. Confírmalo con el cliente antes de entregar.',
                    antes=monto_elegido, ahora=orden.amount_total),
                subtype_xmlid='mail.mt_note')

    # --- Confirmar y «No se entregó» ----------------------------------------------------------------------------------

    def _dcasa_exigir_persona_del_equipo(self):
        if not self.env.user._is_internal():
            raise AccessError(self.env._('Solo el equipo puede hacer esto.'))
        self.check_access('write')

    def _dcasa_bloquear(self):
        """Toma el pedido para esta operación (dos personas pulsando a la vez no lo hacen dos veces) y lee lo último."""
        self.flush_recordset()
        self.env.cr.execute('SELECT id FROM sale_order WHERE id IN %s FOR UPDATE', (tuple(self.ids),))
        self.invalidate_recordset()

    def action_dcasa_confirmar_contra_entrega(self):
        """«Confirmar contra entrega»: alguien del equipo ya habló con el cliente (y cotizó el envío si faltaba). Desde
        ahora la entrega se puede despachar."""
        self._dcasa_exigir_persona_del_equipo()
        self._dcasa_bloquear()
        for orden in self:
            if orden.state != 'sale' or not orden.dcasa_contra_entrega:
                raise UserError(self.env._('El pedido %s no es un pedido contra entrega confirmado.', orden.name))
            if not orden.dcasa_contra_entrega_por_confirmar:
                raise UserError(self.env._(
                    'El pedido %(pedido)s ya lo confirmó %(quien)s.', pedido=orden.name,
                    quien=orden.dcasa_contra_entrega_confirmo_id.name or self.env._('el sistema')))
        for orden in self:
            orden._dcasa_dar_por_confirmada()
        return True

    def _dcasa_dar_por_confirmada(self):
        self.ensure_one()
        self._dcasa_ce_escribir(dcasa_contra_entrega_por_confirmar=False,
                                dcasa_contra_entrega_confirmo_id=self.env.user.id,
                                dcasa_contra_entrega_confirmado_el=fields.Datetime.now())
        self.message_post(
            body=self.env._('%(quien)s confirmó el pago contra entrega. Cobrar al entregar: %(monto)s.',
                            quien=self.env.user.name, monto=f'{self._dcasa_por_cobrar():,.2f}'),
            subtype_xmlid='mail.mt_note')

    def action_dcasa_no_se_entrego(self):
        """«No se entregó»: cancela la entrega (las existencias vuelven), el pedido y la transacción pendiente, y deja
        una nota. Si la mercancía ya salió, no se anula: se hace una devolución."""
        self._dcasa_exigir_persona_del_equipo()
        self._dcasa_bloquear()
        for orden in self:
            if not orden.dcasa_contra_entrega:
                raise UserError(self.env._('El pedido %s no es un pedido contra entrega.', orden.name))
            if orden.state != 'sale':
                raise UserError(self.env._('El pedido %s ya está anulado o todavía no se confirmó.', orden.name))
            salidas = orden.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')
            if any(p.state == 'done' for p in salidas):
                raise UserError(self.env._(
                    'La entrega del pedido %s ya salió: no se anula. Haz una devolución desde la entrega.', orden.name))
            if orden.sudo().invoice_ids.filtered(lambda f: f.state == 'posted') or orden._dcasa_ya_cobrado():
                raise UserError(self.env._(
                    'El pedido %s ya tiene factura publicada o un cobro: anula primero la factura con una nota de '
                    'crédito (y devuelve lo cobrado).', orden.name))
            if any(abs(p.dcasa_efectivo_cobrado) > 0.004 for p in salidas.sudo()):
                raise UserError(self.env._(
                    'El pedido %s ya tiene efectivo anotado en el libro de la entrega: corrige o devuelve ese efectivo '
                    'primero y después marca «No se entregó».', orden.name))
        for orden in self:
            pendientes = orden.sudo().transaction_ids.filtered(lambda t: t.state in ('draft', 'pending'))
            orden._action_cancel()
            pendientes._set_canceled(state_message=self.env._('No se entregó.'))
            orden.message_post(
                body=self.env._('%(quien)s marcó «No se entregó»: se canceló la entrega, las existencias quedaron '
                                'libres y el pedido se anuló.', quien=self.env.user.name),
                subtype_xmlid='mail.mt_note')
        return True

    @api.model
    def _dcasa_cron_vencer_contra_entrega(self):
        """Cada noche: anula los pedidos contra entrega que siguen «por confirmar» pasados N días desde que se
        confirmaron (N = Ajustes › Tienda; vacío o 0 = no vence). Libera las existencias y deja una nota. Solo toca
        los que siguen «por confirmar» y sin cobro, factura publicada, efectivo anotado ni entrega hecha. Devuelve
        cuántos anuló.

        Recomendación (docs/OPERACION.md): fijar un N y un tope de monto; sin ellos un carrito que nadie confirma aparta
        existencias para siempre."""
        dias = dias_para_confirmar(self.env)
        if not dias:
            return 0
        limite = fields.Datetime.now() - timedelta(days=dias)
        vencidos = self.sudo().search([
            ('state', '=', 'sale'), ('dcasa_contra_entrega', '=', True),
            ('dcasa_contra_entrega_por_confirmar', '=', True), ('date_order', '<', limite)], limit=200)
        anulados = 0
        for orden in vencidos:
            try:
                with self.env.cr.savepoint():
                    orden._dcasa_bloquear()
                    if not orden.dcasa_contra_entrega_por_confirmar or orden.state != 'sale' \
                            or orden._dcasa_contra_entrega_tiene_movimiento():
                        continue
                    orden._action_cancel()
                    orden.message_post(
                        body=self.env._(
                            'Contra entrega vencida: nadie la confirmó en %(dias)s días. Se anuló y las existencias '
                            'quedaron libres.', dias=dias),
                        subtype_xmlid='mail.mt_note')
                    anulados += 1
            except Exception:
                _logger.exception('No se pudo vencer el pedido contra entrega %s', orden.name)
        if anulados:
            _logger.info('Pedidos contra entrega vencidos anulados: %s', anulados)
        return anulados

    def _dcasa_contra_entrega_tiene_movimiento(self):
        """¿Ya hay factura publicada, cobro, efectivo anotado o una entrega hecha? Entonces no se anula solo."""
        self.ensure_one()
        orden = self.sudo()
        if orden._dcasa_ya_cobrado() or orden.invoice_ids.filtered(lambda f: f.state == 'posted'):
            return True
        if orden.picking_ids.filtered(lambda p: p.state == 'done'):
            return True
        return bool(self.env['dcasa.efectivo.movimiento'].sudo().search_count([('order_id', '=', orden.id)]))

    def _action_cancel(self):
        # Un pedido que se anula (por «No se entregó» o por quien sea) no deja un pago contra entrega pendiente.
        self.sudo().transaction_ids.filtered(
            lambda t: t.state in ('draft', 'pending') and t._dcasa_es_contra_entrega())._set_canceled(
                state_message=self.env._('El pedido se anuló.'))
        resultado = super()._action_cancel()
        self.filtered('dcasa_contra_entrega_por_confirmar')._dcasa_ce_escribir(
            dcasa_contra_entrega_por_confirmar=False)
        return resultado

    def _dcasa_contra_entrega_revalidar(self):
        """Antes de confirmar: un pedido marcado contra entrega que ya no aplica (cambió a «Retiro en tienda», pasó el
        tope…) y se confirma por otra vía (p. ej. «Pago en la tienda») pierde las marcas y su pago contra entrega
        pendiente, y se confirma como cualquier otro pedido."""
        for orden in self.filtered(lambda o: o.dcasa_contra_entrega and o.state in ('draft', 'sent')):
            if orden._dcasa_contra_entrega_motivo():
                orden.sudo().transaction_ids.filtered(
                    lambda t: t.state in ('draft', 'pending') and t._dcasa_es_contra_entrega())._set_canceled(
                        state_message=self.env._('El pedido ya no cumple para pagar contra entrega.'))
                orden._dcasa_ce_escribir(dcasa_contra_entrega=False, dcasa_contra_entrega_por_confirmar=False)

    def action_confirm(self):
        # Quien confirma tiene que poder escribir el pedido: se comprueba ANTES de la revalidación, que cancela pagos y
        # quita marcas con sudo (si no, esa parte correría para cualquiera y solo Odoo, más abajo, lo frenaría).
        self.check_access('write')
        # Antes del super: Odoo pone el pedido en «sale» ANTES de llamar a ``_action_confirm``.
        self._dcasa_contra_entrega_revalidar()
        return super().action_confirm()

    def _action_confirm(self):
        resultado = super()._action_confirm()
        # Una persona del equipo que confirma un pedido contra entrega lo da por confirmado (es decisión suya, como con
        # los apartados). Cuando lo confirma la tienda sola (el pago en línea), queda «por confirmar».
        if self.env.uid != SUPERUSER_ID and self.env.user.has_group('base.group_user'):
            for orden in self.filtered('dcasa_contra_entrega_por_confirmar'):
                orden._dcasa_dar_por_confirmada()
        return resultado


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _dcasa_exigir_contra_entrega_confirmada(self):
        for entrega in self.filtered(lambda p: p.picking_type_code == 'outgoing'):
            orden = entrega.sudo().sale_id
            if orden and orden.dcasa_contra_entrega_por_confirmar:
                raise UserError(self.env._(
                    'El pedido %s es contra entrega y todavía no se confirma con el cliente: pulsa «Confirmar '
                    'contra entrega» en el pedido antes de despachar.', orden.name))

    def button_validate(self):
        # El permiso primero: el aviso de abajo nombra el pedido (se lee con sudo) y no es para quien no puede tocar
        # esta entrega.
        self.check_access('write')
        self._dcasa_exigir_contra_entrega_confirmada()
        return super().button_validate()

    def _action_done(self):
        self._dcasa_exigir_contra_entrega_confirmada()
        return super()._action_done()

