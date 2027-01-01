"""El pedido con abono: el monto se CONGELA en el pedido al elegir «Reservar con abono».

Una sola fuente de cifras: ``sale.order._dcasa_abono_estado()`` (carrito, pago, confirmación, correo, «Mi cuenta»,
chofer).

Lo que el servidor decide (nada viene del navegador):

* ``_dcasa_abono_propuesta()``: el abono que sale de la tabla que rige AHORA y de las líneas del pedido
  (``models/calculo.py``).
* ``_dcasa_abono_elegir()``: congela monto, versión de la tabla, desglose por línea, la «firma» del carrito y el texto
  de
  la política que el cliente aceptó. Solo lo escribe el sistema (como las marcas de contra entrega).
* ``_dcasa_abono_vigente()``: el congelado sigue valiendo mientras el carrito no cambie (la firma) y el pedido siga
  cumpliendo (entrega a domicilio, tope sobre el SALDO). Un cambio de la tabla NO toca un pedido ya congelado.
* ``_dcasa_monto_a_cobrar_ahora()``: lo que Tilopay y Yappy cobran por una transacción de este pedido: el total (de
  fábrica), el abono (si el congelado vale y aún no llegó) o el saldo (si el abono ya llegó). Es la ÚNICA función de
  cifras
  que ellas miran.
* Al llegar el abono, el pedido queda «Abono recibido», con las marcas de contra entrega (el saldo se cobra al entregar:
  ``_dcasa_por_cobrar()`` = total − cobrado) y una nota para Caja y la contadora.
"""
import hashlib
import json
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError

from . import calculo
from .ajustes import PARAMETRO_EXIGIDO, PARAMETRO_SI_NO_RECIBE, SI_NO_RECIBE

_logger = logging.getLogger(__name__)

CLAVE_CONTEXTO = 'dcasa_abono_precio_escribir_pedido'
CLAVE_ENVIO = 'dcasa_abono_poniendo_envio'
ESCRIBIR = object()          # un objeto, no ``True``: el contexto que llega por RPC es JSON y nunca puede traerlo
MARCAS = ('dcasa_abono_elegido', 'dcasa_abono_monto', 'dcasa_abono_version', 'dcasa_abono_desglose',
          'dcasa_abono_firma', 'dcasa_abono_politica', 'dcasa_abono_aceptada_el', 'dcasa_abono_recibido_el')
CODIGOS_DE_PASARELA = ('tilopay', 'yappy')    # el abono solo se paga con estas dos (en línea, confirmadas
                                              # por el servidor)
ESTADOS_DE_PAGO_ABIERTO = ('pending', 'authorized', 'done')
FORMA_COMPLETO = 'completo'
FORMA_ABONO = 'abono'


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_abono_elegido = fields.Boolean(
        'Eligió reservar con abono', copy=False, readonly=True, tracking=True, index='btree_not_null',
        help='El cliente eligió «Reservar con abono»: el monto de hoy quedó congelado en este pedido. Lo escribe solo '
             'el '
             'sistema.')
    dcasa_abono_monto = fields.Monetary(
        'Abono congelado', copy=False, readonly=True, currency_field='currency_id',
        help='Lo que se cobra HOY. Sale de la tabla de Ajustes que regía al elegir y no cambia aunque la tabla cambie.')
    dcasa_abono_saldo = fields.Monetary(
        'Saldo después del abono', compute='_compute_dcasa_abono_saldo', currency_field='currency_id',
        help='Total del pedido menos el abono (incluye el envío y el ITBMS): se paga al recibir.')
    dcasa_abono_version = fields.Integer('Versión de la tabla usada', copy=False, readonly=True)
    dcasa_abono_desglose = fields.Text(
        'Desglose del abono', copy=False, readonly=True,
        help='Técnico: el abono de cada línea (JSON) con el que se calculó el monto congelado.')
    dcasa_abono_firma = fields.Char('Firma del carrito al elegir', copy=False, readonly=True)
    dcasa_abono_politica = fields.Text(
        'Política que aceptó el cliente', copy=False, readonly=True,
        help='El texto exacto de las condiciones del abono que el cliente aceptó al elegir.')
    dcasa_abono_aceptada_el = fields.Datetime('Aceptó la política el', copy=False, readonly=True)
    dcasa_abono_recibido_el = fields.Datetime(
        'Abono recibido el', copy=False, readonly=True, index='btree_not_null',
        help='Cuándo la pasarela confirmó el abono y el pedido quedó «Abono recibido».')
    dcasa_abono_estado_texto = fields.Char('Abono', compute='_compute_dcasa_abono_estado_texto')

    # --- Las marcas solo las escribe el sistema ---------------------------------------------------------------------

    @api.model_create_multi

    @api.model
    def _dcasa_abono_medios(self, empresa=None):
        """Con qué se paga en línea HOY, para decírselo al cliente: «tarjeta o Yappy», «Yappy» o «tarjeta». Solo nombra
        lo que está encendido y publicado (no se ofrece tarjeta sin un proveedor de tarjeta). Sin ninguno, los dos: ahí
        la página ya dice que todavía no están listos."""
        empresa = empresa or self.env.company
        activos = set(self.env['payment.provider'].sudo().search([
            ('code', 'in', CODIGOS_DE_PASARELA), ('state', '!=', 'disabled'), ('is_published', '=', True),
            ('company_id', '=', empresa.id)]).mapped('code'))
        nombres = [nombre for codigo, nombre in (('tilopay', self.env._('tarjeta')), ('yappy', 'Yappy'))
                   if codigo in activos]
        return self.env._(' o ').join(nombres) or self.env._('tarjeta o Yappy')

    def create(self, vals_list):
        if self.env.context.get(CLAVE_CONTEXTO) is not ESCRIBIR:
            vals_list = [{k: v for k, v in vals.items() if k not in MARCAS} for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if any(clave in vals for clave in MARCAS) and self.env.context.get(CLAVE_CONTEXTO) is not ESCRIBIR:
            raise UserError(self.env._('Las marcas del abono las pone el sistema, no se escriben a mano.'))
        nuevo = vals.get('carrier_id')
        cambian = self.filtered(lambda o: o.carrier_id.id != nuevo) if 'carrier_id' in vals else self.browse()
        resultado = super().write(vals)
        if self.env.context.get(CLAVE_ENVIO) is not ESCRIBIR:
            cambian._dcasa_abono_reacomodar_saldo()
        return resultado

    def set_delivery_line(self, carrier, amount):
        # Odoo quita el envío viejo, cambia el método y pone la línea nueva: el saldo se mira al final, con el total ya
        # completo.
        resultado = super(SaleOrder, self.with_context(**{CLAVE_ENVIO: ESCRIBIR})).set_delivery_line(carrier, amount)
        self._dcasa_abono_reacomodar_saldo()
        return resultado

    def _dcasa_abono_escribir(self, **marcas):
        """Único camino para escribir las marcas del abono."""
        self.sudo().with_context(**{CLAVE_CONTEXTO: ESCRIBIR}).write(marcas)

    @api.depends('amount_total', 'dcasa_abono_monto', 'dcasa_abono_elegido')
    def _compute_dcasa_abono_saldo(self):
        for orden in self:
            orden.dcasa_abono_saldo = (
                orden.currency_id.round(orden.amount_total - orden.dcasa_abono_monto)
                if orden.dcasa_abono_elegido else 0.0)

    @api.depends('dcasa_abono_elegido', 'dcasa_abono_recibido_el', 'dcasa_abono_monto')
    def _compute_dcasa_abono_estado_texto(self):
        for orden in self:
            if not orden.dcasa_abono_elegido:
                orden.dcasa_abono_estado_texto = False
            elif orden.dcasa_abono_recibido_el:
                orden.dcasa_abono_estado_texto = self.env._('Abono recibido')
            else:
                orden.dcasa_abono_estado_texto = self.env._('Abono elegido, sin pagar')

    # ------------------------------------------------------------------------
    # La propuesta: lo que dice la tabla para ESTE carrito
    # ------------------------------------------------------------------------

    def _dcasa_abono_lineas(self):
        """Las líneas de producto que cuentan para el abono: no el envío, ni los descuentos, premios de puntos o
        regalos."""
        self.ensure_one()
        lineas = []
        for linea in self.order_line:
            if linea.display_type or getattr(linea, 'is_delivery', False) or getattr(linea, 'is_downpayment', False):
                continue
            if getattr(linea, 'is_reward_line', False) or getattr(linea, 'dcasa_canje_id', False):
                continue
            lineas.append({'id': linea.id, 'nombre': linea.name or linea.product_id.display_name,
                           'cantidad': linea.product_uom_qty, 'subtotal': linea.price_subtotal})
        return lineas

    def _dcasa_abono_firma_actual(self):
        """Una huella del carrito (líneas, precios, cantidades, envío y total): si cambia, el abono congelado ya no
        vale."""
        self.ensure_one()
        # Sin los ids de las líneas: Odoo borra y vuelve a crear la línea de envío al recalcularlo, y eso no es un
        # cambio del carrito. Cuentan producto, cantidad, precio, descuento, importes, el envío y el total.
        lineas = sorted(
            (linea.product_id.id, bool(getattr(linea, 'is_delivery', False)), linea.product_uom_qty, linea.price_unit,
             linea.discount, linea.price_subtotal, linea.price_total)
            for linea in self.order_line if not linea.display_type)
        partes = [self.currency_id.name, self.amount_total, self.carrier_id.id, lineas]
        return hashlib.sha256(json.dumps(partes, sort_keys=True, default=str).encode()).hexdigest()

    def _dcasa_abono_total(self):
        """El total del que sale el abono: lo que se pagaría reservando."""
        self.ensure_one()
        return self.amount_total

    @api.model
    def _dcasa_abono_es_exigido(self):
        """¿Rige «Pagar al recibir solo con abono»?"""
        return bool(self.env['ir.config_parameter'].sudo().get_param(PARAMETRO_EXIGIDO))

    def _dcasa_abono_propuesta(self):
        """El abono que sale de la tabla que rige AHORA para este carrito, o ``None`` si no hay (tabla vacía o apagada,
        ninguna línea con rango, o el abono alcanza el total). ``{'abono', 'saldo', 'total', 'desglose', 'version'}``
        con
        montos en dólares."""
        self.ensure_one()
        orden = self.sudo()
        tabla = self.env['dcasa.abono.reglas']._vigentes()
        if not tabla['activo']:
            return None
        resultado = calculo.calcular_tabla(tabla, orden._dcasa_abono_lineas(), orden._dcasa_abono_total())
        if not resultado:
            return None
        desglose = resultado['desglose']
        if tabla['modo'] != 'total':        # por producto: en dólares
            desglose = [dict(d, unitario=d['unitario'] / 100.0, abono=d['abono'] / 100.0,
                             abono_unidad=(d['abono_unidad'] / 100.0 if d['abono_unidad'] is not None else None))
                        for d in desglose]
        return {'abono': resultado['abono'] / 100.0, 'saldo': resultado['saldo'] / 100.0,
                'total': resultado['total'] / 100.0, 'version': tabla['version'],
                'desglose': desglose}

    def _dcasa_abono_politica_texto(self):
        """La política del abono que escribió la dueña (una condición por renglón), o ``''`` si no hay: sin política
        escrita NO hay botón de abono."""
        self.ensure_one()
        return '\n'.join(self.sudo().company_id._dcasa_abono_condiciones_lista())

    def _dcasa_abono_motivo_estructural(self, saldo):
        """``''`` si el pedido admite abono por cómo es (en línea, en dólares, a domicilio con ubicación, con el SALDO
        por debajo del tope de contra entrega); si no, por qué no."""
        self.ensure_one()
        orden = self.sudo()
        if orden.state not in ('draft', 'sent'):
            return self.env._('El pedido ya no está por pagar.')
        if not orden.website_id:
            return self.env._('El abono es solo para la tienda en línea.')
        if orden.currency_id.name != 'USD':
            return self.env._('El abono es solo en dólares (USD).')
        if orden._dcasa_abono_saldo_antes():
            # El saldo no se cobra en la puerta: ni el tope ni la ubicación de contra entrega vienen al caso.
            return '' if orden._has_deliverable_products() else self.env._('El abono es para lo que se entrega.')
        return orden._dcasa_contra_entrega_motivo(monto=saldo)

    def _dcasa_abono_saldo_antes(self):
        """¿El saldo se paga ANTES de que el pedido salga, y no al recibir? Aquí no; ``dcasa_envio_zonas`` dice que sí
        cuando lo lleva la empresa de mensajería."""
        self.ensure_one()
        return False

    def _dcasa_contra_entrega_motivo(self, monto=None):
        """Con «Pagar al recibir solo con abono», nadie pide sin pagar nada: ``monto`` vacío es el pedido entero contra
        entrega; con abono llega el saldo."""
        motivo = super()._dcasa_contra_entrega_motivo(monto)
        if not motivo and monto is None and self._dcasa_abono_es_exigido():
            return self.env._('Para pagar al recibir hay que reservar con un abono.')
        return motivo

    def _dcasa_abono_motivo_no(self):
        """``''`` si se puede ofrecer abono en este pedido; si no, por qué no (para pruebas y registros: el cliente solo
        ve que no hay botón)."""
        self.ensure_one()
        orden = self.sudo()
        if not self.env['dcasa.abono.reglas']._vigentes()['activo']:
            return self.env._('Todavía no hay una tabla de abono encendida.')
        if not orden._dcasa_abono_politica_texto():
            return self.env._('Falta escribir la política del abono (sin política no hay abono).')
        propuesta = orden._dcasa_abono_propuesta()
        if not propuesta:
            return self.env._('Nada de este carrito entra en un rango, o el abono alcanza el total.')
        return orden._dcasa_abono_motivo_estructural(propuesta['saldo'])

    # ------------------------------------------------------------------------
    # Elegir, congelar y refrescar
    # ------------------------------------------------------------------------

    def _dcasa_abono_pagos_en_curso(self):
        """Pagos en línea que ya salieron (pendientes, autorizados o hechos): mientras haya uno no se cambia la
        forma."""
        self.ensure_one()
        return self.sudo().transaction_ids.filtered(lambda t: t.state in ESTADOS_DE_PAGO_ABIERTO)

    def _dcasa_abono_elegir(self, forma, acepta=False):
        """Lo que hace el selector «Pagar todo hoy» / «Reservar con abono». El servidor calcula TODO: del navegador solo
        llega la forma y si aceptó la política. Congela el abono, o (completo) borra lo congelado."""
        self.ensure_one()
        orden = self.sudo()
        orden._dcasa_bloquear_fila()
        if orden.state not in ('draft', 'sent'):
            raise UserError(self.env._('El pedido ya no está por pagar.'))
        if forma not in (FORMA_COMPLETO, FORMA_ABONO):
            raise UserError(self.env._('Elige «Pagar todo hoy» o «Reservar con abono».'))
        if forma == FORMA_COMPLETO:
            if orden.dcasa_abono_elegido:
                if orden._dcasa_abono_pagos_en_curso():
                    raise UserError(self.env._(
                        'Ya tienes un pago en curso por el abono. Espera a que termine o inténtalo de nuevo en unos '
                        'minutos.'))
                orden._dcasa_abono_limpiar()
            return orden
        # Reservar con abono
        if not acepta:
            raise UserError(self.env._('Para reservar con abono tienes que aceptar las condiciones del abono.'))
        motivo = orden._dcasa_abono_motivo_no()
        if motivo:
            raise UserError(self.env._('Este pedido no admite abono por ahora. Puedes pagarlo completo.'))
        if orden.dcasa_abono_elegido and orden._dcasa_abono_pagos_en_curso():
            raise UserError(self.env._('Ya tienes un pago en curso por el abono. Espera a que termine.'))
        orden._dcasa_abono_congelar(acepta=True)
        return orden

    def _dcasa_abono_congelar(self, acepta=False):
        """Guarda en el pedido el abono de AHORA (monto, versión, desglose, firma y política aceptada)."""
        self.ensure_one()
        orden = self.sudo()
        propuesta = orden._dcasa_abono_propuesta()
        if not propuesta:
            raise UserError(self.env._('Este pedido no admite abono por ahora. Puedes pagarlo completo.'))
        politica = orden._dcasa_abono_politica_texto()
        if not politica:
            raise UserError(self.env._('Este pedido no admite abono por ahora. Puedes pagarlo completo.'))
        valores = {
            'dcasa_abono_elegido': True,
            'dcasa_abono_monto': propuesta['abono'],
            'dcasa_abono_version': propuesta['version'],
            'dcasa_abono_desglose': json.dumps(propuesta['desglose'], ensure_ascii=False),
            'dcasa_abono_firma': orden._dcasa_abono_firma_actual(),
        }
        if acepta or orden.dcasa_abono_politica != politica:
            valores.update(dcasa_abono_politica=politica, dcasa_abono_aceptada_el=fields.Datetime.now())
        orden._dcasa_abono_escribir(**valores)

    def _dcasa_abono_limpiar(self):
        self._dcasa_abono_escribir(
            dcasa_abono_elegido=False, dcasa_abono_monto=0.0, dcasa_abono_version=0, dcasa_abono_desglose=False,
            dcasa_abono_firma=False, dcasa_abono_politica=False, dcasa_abono_aceptada_el=False)

    def _dcasa_abono_refrescar(self):
        """Antes de enseñar el pago: si el cliente eligió abono y el carrito cambió, se recalcula (y si ya no aplica,
        vuelve
        a «Pagar todo hoy»). Devuelve un aviso en palabras sencillas si algo cambió, o ``''``. Nunca en silencio."""
        self.ensure_one()
        orden = self.sudo()
        if not orden.dcasa_abono_elegido or orden.state not in ('draft', 'sent') or orden.dcasa_abono_recibido_el:
            return ''
        if orden._dcasa_abono_vigente():
            return ''
        if orden._dcasa_abono_pagos_en_curso():
            return ''
        anterior = orden.dcasa_abono_monto
        if not orden._dcasa_abono_motivo_no() and orden.dcasa_abono_politica == orden._dcasa_abono_politica_texto():
            orden._dcasa_abono_congelar()
            if orden.currency_id.compare_amounts(anterior, orden.dcasa_abono_monto) == 0:
                return ''        # se recalculó y el abono es el mismo (el selector ya muestra el saldo al día)
            return self.env._('Tu pedido cambió: hoy pagas %(ahora)s (antes %(antes)s) y %(cuando)s %(saldo)s.',
                              cuando=orden._dcasa_abono_cuando(), antes=f'${anterior:,.2f}',
                              ahora=f'${orden.dcasa_abono_monto:,.2f}',
                              saldo=f'${orden.dcasa_abono_saldo:,.2f}')
        orden._dcasa_abono_limpiar()
        return self.env._('Tu pedido cambió y ya no admite abono: puedes pagarlo completo.')

    def _dcasa_abono_vigente(self):
        """¿Vale el abono congelado? Elegido y, mientras el pedido siga por pagar, con el MISMO carrito (la firma) y
        cumpliendo todavía las reglas de entrega y tope del saldo. Ya confirmado el pedido, se respeta lo congelado. Un
        cambio de la tabla no entra aquí: lo congelado manda."""
        self.ensure_one()
        orden = self.sudo()
        if not orden.dcasa_abono_elegido or orden.dcasa_abono_monto <= 0 or orden.state == 'cancel':
            return False
        moneda = orden.currency_id
        if moneda.compare_amounts(orden.dcasa_abono_monto, 0) <= 0:
            return False
        if orden.state in ('draft', 'sent'):
            if orden.dcasa_abono_firma != orden._dcasa_abono_firma_actual():
                return False
            if moneda.compare_amounts(orden.dcasa_abono_monto, orden.amount_total) >= 0:
                return False
            if not orden._dcasa_abono_politica_texto() or not orden.dcasa_abono_politica:
                return False
            if orden._dcasa_abono_motivo_estructural(moneda.round(orden.amount_total - orden.dcasa_abono_monto)):
                return False
        return True

    # ------------------------------------------------------------------------
    # Lo que cobra la pasarela: UNA sola función de cifras
    # ------------------------------------------------------------------------

    def _dcasa_abono_pagado_por_otros(self, excepto=None):
        self.ensure_one()
        quitar = excepto.id if excepto else False
        return sum(t.amount for t in self.sudo().transaction_ids
                   if t.state in ('authorized', 'done') and t.id != quitar)

    def _dcasa_monto_a_cobrar_ahora(self, excepto=None):
        """Lo que una transacción de pasarela de este pedido debe cobrar AHORA (``excepto`` = la transacción que se
        revisa, que no cuenta como ya pagada).

        * Sin abono elegido: el total del pedido (como siempre).
        * Con abono elegido y vigente, y todavía sin pagar: el abono congelado.
        * Con el abono ya pagado: el saldo (total − pagado), para cobrarlo por pasarela si se quiere.
        * Con abono elegido pero que ya no vale (el carrito cambió): el total, así que una transacción por el abono
          viejo
          NO cuadra y se rechaza antes de cobrar (o, si ya cobró, queda para revisión de una persona).
        """
        self.ensure_one()
        orden = self.sudo()
        total = super(SaleOrder, orden)._dcasa_monto_a_cobrar_ahora(excepto=excepto)
        if not orden.dcasa_abono_elegido:
            return total
        moneda = orden.currency_id
        pagado = orden._dcasa_abono_pagado_por_otros(excepto)
        if moneda.compare_amounts(pagado, orden.dcasa_abono_monto) >= 0:
            return max(moneda.round(orden.amount_total - pagado), 0.0)
        if not orden._dcasa_abono_vigente():
            return total
        return moneda.round(orden.dcasa_abono_monto - pagado)

    def _dcasa_es_el_saldo(self, monto, excepto=None):
        """Con el abono ya recibido, ``monto`` es exactamente lo que falta y nadie lo ha cobrado por otro lado (Caja en
        la factura, o el chofer en su libro)."""
        self.ensure_one()
        orden = self.sudo()
        moneda = orden.currency_id
        if not orden.dcasa_abono_recibido_el or moneda.compare_amounts(monto, 0) <= 0 \
                or moneda.compare_amounts(monto, orden._dcasa_monto_a_cobrar_ahora(excepto=excepto)):
            return super()._dcasa_es_el_saldo(monto, excepto=excepto)
        en_facturas, en_pasarela = orden._dcasa_cobrado_por_via(excepto=excepto)
        en_libro = orden._dcasa_efectivo_en_libro()
        falta = orden.amount_total - max(en_pasarela, en_facturas - en_libro) - en_libro
        return moneda.compare_amounts(falta, monto) >= 0

    def _get_prepayment_required_amount(self):
        """Lo mínimo que tiene que estar pagado para que Odoo confirme el pedido: con abono elegido y vigente, el abono
        congelado; con un abono que ya no vale, el total (así un cobro menor NUNCA confirma el pedido)."""
        self.ensure_one()
        orden = self.sudo()
        if orden.dcasa_abono_elegido:
            return orden.dcasa_abono_monto if orden._dcasa_abono_vigente() else orden.amount_total
        return super()._get_prepayment_required_amount()

    # ------------------------------------------------------------------------
    # Cuando llega el abono
    # ------------------------------------------------------------------------

    def _dcasa_abono_destinatarios(self):
        """A quién le toca confirmar el pedido con abono: Caja; si nadie la tiene, Gerencia; si no, administradores."""
        Usuarios = self.env['res.users'].sudo()
        internos = [('share', '=', False), ('active', '=', True)]
        for xmlid in ('dcasa_base.group_caja', 'dcasa_base.group_gerencia', 'base.group_system'):
            grupo = self.env.ref(xmlid, raise_if_not_found=False)
            if grupo:
                usuarios = Usuarios.search(internos + [('all_group_ids', 'in', grupo.ids)])
                if usuarios:
                    return usuarios
        return Usuarios

    def _dcasa_abono_registrar_recibido(self, tx):
        """El abono llegó (la transacción está hecha y por el monto congelado): el pedido queda «Abono recibido», con
        las
        marcas de contra entrega (el saldo se cobra al entregar), y una nota y una tarea para el equipo. Se puede
        repetir:
        solo la primera vez hace algo."""
        self.ensure_one()
        orden = self.sudo()
        moneda = orden.currency_id
        if (orden.dcasa_abono_recibido_el or not orden.dcasa_abono_elegido or tx.state != 'done'
                or moneda.compare_amounts(tx.amount, orden.dcasa_abono_monto) != 0):
            return False
        antes = orden._dcasa_abono_saldo_antes()
        orden._dcasa_abono_escribir(dcasa_abono_recibido_el=fields.Datetime.now())
        if not antes:
            orden._dcasa_contra_entrega_marcar()
        saldo = orden._dcasa_por_cobrar()
        que_falta = self.env._(
            'se paga ANTES de que el pedido salga: el cliente lo paga con el botón de su pedido en la tienda o con '
            '«Generar enlace de pago».') if antes else self.env._(
            'se cobra al entregar. Falta que una persona del equipo confirme el pedido con el cliente («Confirmar '
            'contra entrega»).')
        orden.message_post(
            body=self.env._(
                'Abono recibido: %(abono)s por %(pasarela)s (%(ref)s). El saldo de %(saldo)s (envío e ITBMS incluidos) '
                '%(que_falta)s PARA LA CONTADORA (pendiente de decidir): cómo se causa el ITBMS de este anticipo y '
                'si '
                'la factura del primer abono debe ser electrónica; mientras tanto se sigue el camino de siempre '
                '(factura '
                'completa en el primer abono y pagos parciales).',
                abono=f'${tx.amount:,.2f}', pasarela=tx.sudo().provider_id.name or tx.sudo().provider_code,
                ref=tx.reference, saldo=f'${saldo:,.2f}', que_falta=que_falta),
            subtype_xmlid='mail.mt_note')
        try:
            with self.env.cr.savepoint():
                usuarios = orden._dcasa_abono_destinatarios()
                if usuarios:
                    orden.activity_schedule(
                        'mail.mail_activity_data_todo', date_deadline=fields.Date.context_today(self),
                        summary=self.env._('Abono recibido: cobra el saldo antes de enviarlo') if antes
                        else self.env._('Abono recibido: confirma el pedido con el cliente'),
                        note=self.env._('Pedido con abono recibido. No sale hasta que el cliente pague el saldo.')
                        if antes else self.env._(
                            'Pedido con abono recibido. Confírmalo con el cliente y registra el saldo al entregar.'),
                        user_id=usuarios[0].id)
        except Exception:  # noqa: BLE001 - una tarea que no sale no debe tumbar la confirmación del pago
            _logger.exception('Abono: no se pudo crear la tarea de %s.', orden.name)
        return True

    def _dcasa_abono_pago_es_abono(self, tx):
        """¿Esta transacción es el pago del abono congelado (hecha y por ese monto exacto)? Para los textos de la
        confirmación."""
        self.ensure_one()
        orden = self.sudo()
        return bool(orden.dcasa_abono_elegido and tx and tx.sudo().state == 'done'
                    and orden.currency_id.compare_amounts(tx.sudo().amount, orden.dcasa_abono_monto) == 0)

    def _dcasa_abono_recibido_completo(self):
        """¿Ya se pagó por pasarela lo que había que pagar hoy (el abono congelado)? Para chofer y textos."""
        self.ensure_one()
        orden = self.sudo()
        return bool(orden.dcasa_abono_elegido and orden.dcasa_abono_recibido_el
                    and orden.currency_id.compare_amounts(
                        orden._dcasa_abono_pagado_por_otros(), orden.dcasa_abono_monto) >= 0)

    def _dcasa_abono_libera_al_chofer(self):
        """El pedido con abono (y el saldo contra entrega) puede salir con chofer: el abono llegó, el pedido es contra
        entrega, y una PERSONA ya lo confirmó con el cliente (nunca antes)."""
        self.ensure_one()
        orden = self.sudo()
        return bool(orden.state == 'sale' and orden._dcasa_abono_recibido_completo() and orden.dcasa_contra_entrega
                    and not orden.dcasa_contra_entrega_por_confirmar and orden.dcasa_contra_entrega_confirmo_id)

    # ------------------------------------------------------------------------
    # Cancelar un pedido que ya tiene abono
    # ------------------------------------------------------------------------

    def _action_cancel(self):
        """Un pedido con abono pagado que se anula NO devuelve el dinero solo: qué pasa con el abono lo decide la
        política escrita por la dueña. Queda una nota y una tarea para Gerencia. Un abono elegido pero sin pagar solo se
        borra."""
        con_abono = self.filtered(lambda o: o.dcasa_abono_recibido_el)
        decidido = dict(SI_NO_RECIBE).get(
            self.env['ir.config_parameter'].sudo().get_param(PARAMETRO_SI_NO_RECIBE))
        regla = self.env._('Lo decidido para cuando el cliente no recibe: «%s».', decidido) if decidido \
            else self.env._('Todavía no está decidido qué pasa con el abono si el cliente no recibe.')
        sin_pagar = self.filtered(lambda o: o.dcasa_abono_elegido and not o.dcasa_abono_recibido_el)
        resultado = super()._action_cancel()
        sin_pagar.sudo()._dcasa_abono_limpiar()
        for orden in con_abono.sudo():
            orden.message_post(
                body=self.env._('Se anuló un pedido con abono recibido (%(monto)s). El sistema NO devuelve el abono '
                                'solo: se decide con la política del abono y, si toca devolver, se hace desde el panel '
                                'de la pasarela y con la nota de crédito. %(regla)s',
                                monto=f'${orden.dcasa_abono_monto:,.2f}', regla=regla),
                subtype_xmlid='mail.mt_note')
            try:
                with self.env.cr.savepoint():
                    gerencia = self.env.ref('dcasa_base.group_gerencia', raise_if_not_found=False)
                    usuarios = self.env['res.users'].sudo().search(
                        [('share', '=', False), ('active', '=', True)]
                        + ([('all_group_ids', 'in', gerencia.ids)] if gerencia else []), limit=1)
                    if usuarios:
                        orden.activity_schedule(
                            'mail.mail_activity_data_todo', date_deadline=fields.Date.context_today(self),
                            summary=self.env._('Pedido anulado con abono: decide qué pasa con el abono'),
                            user_id=usuarios[0].id)
            except Exception:  # noqa: BLE001
                _logger.exception('Abono: no se pudo crear la tarea de anulación de %s.', orden.name)
        return resultado

    # ------------------------------------------------------------------------
    # Lo que ve el cliente (una sola fuente)
    # ------------------------------------------------------------------------

    def _dcasa_abono_despacho(self):
        """La frase del plazo para el resumen del abono: la MISMA fuente que el plazo de la entrega a domicilio
        (``website_dcasa``: el texto del sitio o, sin él, «N días hábiles»), nunca una cifra inventada. Vacía si no hay
        ninguna o si el pedido va a «Retiro en tienda»."""
        self.ensure_one()
        orden = self.sudo()
        if not orden.website_id or (orden.carrier_id and not orden.carrier_id._dcasa_es_domicilio()):
            return ''
        return orden.website_id._dcasa_plazo_texto()

    def _dcasa_abono_estado(self):
        """Las cifras y los textos del abono de este pedido, para el carrito, el pago, la confirmación y los correos.

        ``ofrece``: si se muestra el selector. ``elegido``: si ya reservó con abono. ``hoy``, ``saldo`` y ``total`` en
        dólares. ``recibido``: el abono ya llegó. Los textos salen de aquí y no se escriben a mano en las plantillas."""
        self.ensure_one()
        orden = self.sudo()
        moneda = orden.currency_id
        vacio = {'saldo_antes': orden._dcasa_abono_saldo_antes(), 'ofrece': False, 'elegido': False, 'recibido': False,
                 'hoy': 0.0, 'saldo': 0.0, 'total': orden.amount_total, 'desglose': [], 'politica': [],
                 'despacho': orden._dcasa_abono_despacho(),
                 'texto': '', 'moneda': moneda}
        recibido = bool(orden.dcasa_abono_recibido_el and orden.dcasa_abono_elegido)
        if orden.dcasa_abono_elegido and (recibido or orden._dcasa_abono_vigente()):
            hoy = orden.dcasa_abono_monto
            saldo = moneda.round(orden.amount_total - hoy)
            return dict(vacio, ofrece=not recibido, elegido=True, recibido=recibido, hoy=hoy, saldo=saldo,
                        desglose=json.loads(orden.dcasa_abono_desglose or '[]'),
                        politica=orden.company_id._dcasa_abono_condiciones_lista(),
                        texto=orden._dcasa_abono_texto(hoy, saldo))
        if orden._dcasa_abono_motivo_no():
            return vacio
        propuesta = orden._dcasa_abono_propuesta()
        return dict(vacio, ofrece=True, hoy=propuesta['abono'], saldo=propuesta['saldo'],
                    desglose=propuesta['desglose'], politica=orden.company_id._dcasa_abono_condiciones_lista(),
                    texto=orden._dcasa_abono_texto(propuesta['abono'], propuesta['saldo']))

    def _dcasa_abono_texto(self, hoy, saldo):
        """«Hoy $25.00, al recibir $59.00» (los montos con 2 decimales, siempre del servidor)."""
        return self.env._('Hoy %(hoy)s, %(cuando)s %(saldo)s', hoy=f'${hoy:,.2f}', saldo=f'${saldo:,.2f}',
                          cuando=self._dcasa_abono_cuando())

    def _dcasa_abono_cuando(self):
        """Cuándo se paga el saldo, para meterlo en una frase."""
        self.ensure_one()
        return self.env._('antes de enviarlo') if self.sudo()._dcasa_abono_saldo_antes() else self.env._('al recibir')

    def _dcasa_abono_saldo_por_pagar_en_linea(self):
        """El saldo que el cliente tiene que pagar en línea para que su pedido salga (0 si ninguno)."""
        self.ensure_one()
        orden = self.sudo()
        if orden.state != 'sale' or not orden.dcasa_abono_recibido_el or not orden._dcasa_abono_saldo_antes() \
                or orden._dcasa_por_cobrar() <= 0:
            return 0.0
        saldo = orden._dcasa_monto_a_cobrar_ahora()
        # Si una persona ya registró parte por otro lado, la pasarela cobraría de más: lo termina el equipo.
        return saldo if orden._dcasa_es_el_saldo(saldo) else 0.0

    def _dcasa_abono_reacomodar_saldo(self):
        """Cambió quién lo lleva con el abono ya recibido: el saldo pasa a cobrarse al entregar (y una persona lo vuelve
        a confirmar) o a pagarse antes de que salga. Nunca queda sin que nadie lo cobre. Si el chofer ya anotó efectivo,
        la marca se queda: Caja todavía tiene que recibirlo."""
        for orden in self.sudo().filtered(lambda o: o.state == 'sale' and o.dcasa_abono_recibido_el):
            antes = orden._dcasa_abono_saldo_antes()
            if not antes and not orden.dcasa_contra_entrega and orden._dcasa_por_cobrar() > 0:
                orden._dcasa_contra_entrega_marcar()
            elif antes and orden.dcasa_contra_entrega and not orden._dcasa_efectivo_en_libro():
                orden._dcasa_ce_escribir(dcasa_contra_entrega=False, dcasa_contra_entrega_por_confirmar=False)
            else:
                continue
            orden.message_post(
                body=orden.env._('Cambió quién lo lleva: el saldo de %(saldo)s ahora se paga %(cuando)s.',
                                 saldo=f'${orden._dcasa_por_cobrar():,.2f}', cuando=orden._dcasa_abono_cuando()),
                subtype_xmlid='mail.mt_note')

    def _dcasa_abono_enlace_saldo(self):
        """La página del pedido con el saldo listo para pagar."""
        self.ensure_one()
        return self.sudo().get_portal_url(
            query_string=f'&payment_amount={self._dcasa_abono_saldo_por_pagar_en_linea():.2f}')

    def _dcasa_bloquear_fila(self):
        """Toma la fila del pedido para esta operación (dos clics a la vez no la hacen dos veces)."""
        self.flush_recordset()
        self.env.cr.execute('SELECT id FROM sale_order WHERE id IN %s FOR UPDATE', (tuple(self.ids),))
        self.invalidate_recordset()
