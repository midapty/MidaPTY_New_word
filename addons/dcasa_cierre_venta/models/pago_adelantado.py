"""El premio por pagar por adelantado en vez de contra entrega.

* Rige solo si el pedido **se podría** pagar contra entrega (las mismas reglas de ``website_dcasa``) y hay otra forma
  de pago encendida. Sin esa opción no hay nada que premiar.
* La pantalla de pago enseña las dos opciones con su total. Empieza en «Pagar ahora», la que le conviene al cliente.
* El descuento es una línea negativa del pedido, por juego de impuestos, que pone, cambia y quita solo el servidor.
* El premio y el pago contra entrega no se juntan: con el premio puesto, el contra entrega no aplica ni en la lista ni
  al crear la transacción; para pagar al recibir hay que escogerlo, y ahí el premio se va.
* No se junta con el abono: quien reserva con abono paga una parte al recibir.
* Con «Pagar al recibir solo con abono», las dos opciones son «Pagar todo hoy» (con el premio) y «Reservar con abono»
  (sin él): las enseña el selector del abono, y «Pagar al recibir» sin pagar nada no se ofrece. Rige solo si el pedido
  se podría reservar con abono.
* Con un pago en curso, el porcentaje se queda como estaba aunque se cambie o se apague en los ajustes; si cambian los
  productos, el descuento sigue la cuenta. Un descuento fijo sobre un carrito más chico regalaría dinero.
* Si el pedido se confirma sin ningún pago, el descuento se quita: era por pagar antes.
* La línea y su marca las pone solo el servidor: la marca la saca del tope de descuento de las vendedoras.
"""
from odoo import api, fields, models
from odoo.addons.dcasa_abono_precio.models.sale_order import FORMA_ABONO
from odoo.addons.dcasa_base.models.venta_online import CLAVE_PRECIO, PRECIO_DEL_SISTEMA
from odoo.addons.dcasa_impulso.models.promo import aplicando, con_permiso
from odoo.addons.payment import utils as payment_utils
from odoo.exceptions import AccessError, UserError, ValidationError

ADELANTADO, ENTREGA = 'adelantado', 'entrega'
EN_LA_TIENDA = 'dcasa_cierre_pantalla_de_pago'
FIJOS = {'product_id', 'product_uom_qty', 'price_unit', 'discount', 'order_id', 'dcasa_pago_adelantado'}
DEL_SERVIDOR = {'dcasa_forma_pago', 'dcasa_pago_adelantado_pct'}


class PaymentProvider(models.Model):
    _inherit = 'payment.provider'

    def _cierre_paga_antes(self):
        """¿Con este proveedor el cliente paga antes de recibir? Las pasarelas y la transferencia; no «Pago en la
        tienda» ni el contra entrega."""
        self.ensure_one()
        if self.code == 'custom':
            return self.custom_mode == 'wire_transfer' and not self.dcasa_contra_entrega
        return self.code != 'none'

    @api.model
    def _get_compatible_providers(self, *args, sale_order_id=None, report=None, **kwargs):
        proveedores = super()._get_compatible_providers(*args, sale_order_id=sale_order_id, report=report, **kwargs)
        orden = self.env['sale.order'].sudo().browse(sale_order_id).exists() if sale_order_id else None
        if not orden or not orden.dcasa_forma_pago or not orden._cierre_premio_aplica():
            return proveedores
        if orden.dcasa_forma_pago == ENTREGA:
            # Solo en la pantalla que deja volver a escoger. En «Mi cuenta» o en un enlace de pago siempre se puede
            # pagar antes el precio completo.
            if not self.env.context.get(EN_LA_TIENDA):
                return proveedores
            fuera = proveedores.filtered(lambda p: not p.dcasa_contra_entrega)
            motivo = self.env._('El cliente escogió pagar al recibir.')
        else:
            fuera = proveedores.filtered(lambda p: not p._cierre_paga_antes())
            motivo = self.env._('El cliente escogió pagar por adelantado.')
        payment_utils.add_to_report(report, fuera, available=False, reason=motivo)
        return proveedores - fuera


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    dcasa_con_premio = fields.Boolean(
        'Se abrió con el descuento por pagar antes', readonly=True, copy=False,
        help='El pedido tenía puesto el descuento y este pago se abrió por ese total. Lo pone solo el sistema.')

    @api.model_create_multi
    def create(self, vals_list):
        transacciones = super().create([{k: v for k, v in vals.items() if k != 'dcasa_con_premio'}
                                        for vals in vals_list])
        for tx in transacciones.sudo():
            orden = tx.sale_order_ids
            if len(orden) == 1 and orden._cierre_premio_lineas() and tx.provider_id._cierre_paga_antes() \
                    and not orden.currency_id.compare_amounts(tx.amount, orden.amount_total):
                tx.dcasa_con_premio = True
            if not tx.provider_id._cierre_paga_antes() and tx.sale_order_ids.filtered(
                    lambda o: o.state in ('draft', 'sent')).order_line.filtered('dcasa_pago_adelantado'):
                raise ValidationError(self.env._(
                    'Tu pedido lleva el descuento por pagar por adelantado. Para pagar al recibir, escoge «Pagar al '
                    'recibir» en la pantalla de pago.'))
        return transacciones

    def _post_process(self):
        # Abrió el pago con el descuento, escogió «Pagar al recibir» o reservar con abono en otra pestaña y terminó
        # pagando el primero: pagó antes, y lo que pagó es el total con su descuento.
        for tx in self.sudo():
            orden = tx.sale_order_ids
            if len(orden) == 1 and tx.state in ('pending', 'authorized', 'done') \
                    and tx.dcasa_con_premio:
                orden._cierre_reponer(tx.amount)
        return super()._post_process()


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    dcasa_pago_adelantado = fields.Boolean(
        'Premio por pagar por adelantado', readonly=True, copy=False,
        help='La línea negativa que pone el sistema a quien paga antes de recibir. Nadie la cambia a mano.')

    def _cierre_es_el_servidor(self):
        return self.env.su or aplicando(self.env)

    @api.model_create_multi
    def create(self, vals_list):
        if not self._cierre_es_el_servidor() and any(vals.get('dcasa_pago_adelantado') for vals in vals_list):
            raise AccessError(self.env._('El descuento por pagar por adelantado lo pone solo el sistema.'))
        return super().create(vals_list)

    def write(self, vals):
        if not self._cierre_es_el_servidor() and FIJOS & vals.keys() and (
                vals.get('dcasa_pago_adelantado') or any(self.sudo().mapped('dcasa_pago_adelantado'))):
            raise AccessError(self.env._('El descuento por pagar por adelantado lo pone solo el sistema.'))
        return super().write(vals)

    def _show_in_cart(self):
        # No es un producto: sale en el total, no entre los productos, ni cuenta en el número del carrito.
        return super()._show_in_cart() and not self.dcasa_pago_adelantado

    def _dcasa_pagada_por_el_programa(self):
        return self.dcasa_pago_adelantado or super()._dcasa_pagada_por_el_programa()


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_forma_pago = fields.Selection(
        [(ADELANTADO, 'Por adelantado'), (ENTREGA, 'Al recibir')], 'Cómo escogió pagar', readonly=True, copy=False)
    dcasa_pago_adelantado_pct = fields.Float(
        'Descuento por pagar antes que se le dio (%)', digits=(5, 1), readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(vals.get(campo) for vals in vals_list for campo in DEL_SERVIDOR):
            raise AccessError(self.env._('El descuento por pagar por adelantado lo pone solo el sistema.'))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and DEL_SERVIDOR & vals.keys():
            raise AccessError(self.env._('El descuento por pagar por adelantado lo pone solo el sistema.'))
        return super().write(vals)

    def _get_copiable_order_lines(self):
        return super()._get_copiable_order_lines().filtered(lambda linea: not linea.dcasa_pago_adelantado)

    def _get_update_prices_lines(self):
        return super()._get_update_prices_lines().filtered(lambda linea: not linea.dcasa_pago_adelantado)

    def action_confirm(self):
        for orden in self.sudo().filtered(lambda o: o.state in ('draft', 'sent') and o._cierre_premio_lineas()):
            if not orden._cierre_pago_hecho():
                orden.dcasa_forma_pago = False
                orden._cierre_premio_al_dia()
                orden.message_post(body=self.env._(
                    'Se quitó el descuento por pagar por adelantado: el pedido se confirmó sin ningún pago.'))
        return super().action_confirm()

    def _cierre_pago_hecho(self):
        """¿Ya hay un pago pendiente, autorizado o hecho? Uno que el cliente abrió y dejó a medias no cuenta: puede
        volver y cambiar su carrito o su forma de pagar, como siempre."""
        self.ensure_one()
        return bool(self.sudo().transaction_ids.filtered(lambda tx: tx.state in ('pending', 'authorized', 'done')))

    # ------------------------------------------------------------------ ¿rige?
    def _cierre_premio_lineas(self):
        return self.order_line.filtered('dcasa_pago_adelantado')

    def _cierre_total_sin_premio(self):
        """Lo que se pagaría al recibir."""
        return self._cierre_total({})

    def _cierre_total(self, descuentos):
        """El total del pedido con ``descuentos`` (``{(impuestos): valor}``) en vez de lo que tenga puesto. Se calcula
        como el total de Odoo: el impuesto se redondea sobre la suma, y sumar o restar líneas sueltas falla por un
        centavo."""
        self.ensure_one()
        Impuesto = self.env['account.tax']
        lineas = self._get_priced_lines() - self._cierre_premio_lineas()
        bases = [linea._prepare_base_line_for_taxes_computation() for linea in lineas]
        bases += self._add_base_lines_for_early_payment_discount()
        bases += [Impuesto._prepare_base_line_for_taxes_computation(
            None, tax_ids=Impuesto.browse(clave), price_unit=-valor, quantity=1, partner_id=self.partner_id,
            currency_id=self.currency_id, rate=self.currency_rate) for clave, valor in descuentos.items()]
        Impuesto._add_tax_details_in_base_lines(bases, self.company_id)
        Impuesto._round_base_lines_tax_details(bases, self.company_id)
        return Impuesto._get_tax_totals_summary(
            base_lines=bases, currency=self.currency_id, company=self.company_id)['total_amount_currency']

    def _cierre_pct_congelado(self):
        """El porcentaje que ya se le dio a quien está pagando, o ``0``. Mientras paga, los ajustes no se lo cambian."""
        self.ensure_one()
        return self.dcasa_pago_adelantado_pct \
            if self.dcasa_forma_pago == ADELANTADO and self._dcasa_pago_en_curso() else 0.0

    def _cierre_premio_aplica(self):
        self.ensure_one()
        orden = self.sudo()
        sitio = orden.website_id
        if not sitio or orden.state not in ('draft', 'sent') or orden.locked or orden.dcasa_abono_elegido:
            return False
        congelado = orden._cierre_pct_congelado()
        if congelado and orden._cierre_pago_hecho():
            return True
        if not congelado:
            if not sitio._impulso_on('pago_adelantado') or sitio._impulso().pago_adelantado_pct <= 0:
                return False
            proveedores = self.env['payment.provider'].sudo().search([
                ('state', 'in', ('enabled', 'test')), ('is_published', '=', True),
                ('company_id', '=', orden.company_id.id), ('website_id', 'in', (False, sitio.id))])
            if not proveedores.filtered(lambda p: p._cierre_paga_antes()):
                return False
            if not orden._dcasa_abono_es_exigido() and not proveedores.filtered('dcasa_contra_entrega'):
                return False
        if orden._dcasa_abono_es_exigido():
            return not super(SaleOrder, orden)._dcasa_abono_motivo_no() \
                and orden._cierre_total(orden._cierre_premio_bases()) > 0
        # La regla del contra entrega con el total que se cobraría al recibir: sin el premio.
        return not super()._dcasa_contra_entrega_motivo(orden._cierre_total_sin_premio()) \
            and orden._cierre_total(orden._cierre_premio_bases()) > 0

    def _dcasa_contra_entrega_motivo(self, monto=None):
        # Con ``monto`` pregunta el abono por su saldo: con el abono exigido se ofrece al lado del premio.
        if self.sudo()._cierre_premio_lineas() and (monto is None or not self._dcasa_abono_es_exigido()):
            return self.env._('El pedido lleva el descuento por pagar por adelantado.')
        return super()._dcasa_contra_entrega_motivo(monto)

    def _dcasa_abono_motivo_no(self):
        if self.sudo()._cierre_premio_lineas() and not self._dcasa_abono_es_exigido():
            return self.env._('El pedido lleva el descuento por pagar por adelantado.')
        return super()._dcasa_abono_motivo_no()

    # El abono se calcula como si el premio no estuviera: al reservar se va.
    def _dcasa_abono_total(self):
        self.ensure_one()
        return self._cierre_total_sin_premio() if self._cierre_premio_lineas() else super()._dcasa_abono_total()

    def _dcasa_abono_lineas(self):
        premio = self._cierre_premio_lineas().ids
        return [linea for linea in super()._dcasa_abono_lineas() if linea['id'] not in premio]

    def _dcasa_abono_elegir(self, forma, acepta=False):
        orden = self.sudo()
        if not self._dcasa_abono_es_exigido():
            return super()._dcasa_abono_elegir(forma, acepta=acepta)
        if forma != FORMA_ABONO:
            resultado = super()._dcasa_abono_elegir(forma, acepta=acepta)
            # Volvió a «Pagar todo hoy»: su descuento vuelve aunque haya dejado a medias el pago del abono.
            orden._cierre_escoger_adelantado()
            return resultado
        if not orden._cierre_premio_lineas():
            return super()._dcasa_abono_elegir(forma, acepta=acepta)
        if orden._cierre_pago_hecho():
            raise UserError(self.env._('Ya tienes un pago en curso. Espera a que termine o inténtalo en unos minutos.'))
        with self.env.cr.savepoint():   # si no se puede reservar, el premio se queda como estaba
            orden.dcasa_forma_pago = False
            orden._cierre_premio_al_dia()
            return super()._dcasa_abono_elegir(forma, acepta=acepta)

    # ------------------------------------------------------------------ la cuenta
    def _cierre_premio_bases(self, pct=None):
        """``{(impuestos): descuento sin impuesto}`` sobre lo que paga por los productos (ya con sus promociones)."""
        self.ensure_one()
        pct = pct or self._cierre_pct_congelado() or self.website_id._impulso().pago_adelantado_pct
        bases = {}
        for linea in self.order_line - self._cierre_premio_lineas():
            if not linea.display_type and not linea.is_delivery:
                clave = tuple(sorted(linea.tax_ids.ids))
                bases[clave] = bases.get(clave, 0.0) + linea.price_subtotal
        descuentos = {clave: self.currency_id.round(base * pct / 100) for clave, base in bases.items() if base > 0}
        return {clave: valor for clave, valor in descuentos.items() if valor > 0}

    def _cierre_premio_al_dia(self):
        """Deja la línea del premio como toca ahora: la crea, la ajusta o la quita."""
        for orden in self.sudo().exists():
            lineas = orden._cierre_premio_lineas()
            if orden.state not in ('draft', 'sent') or orden.locked or aplicando(orden.env) \
                    or not (lineas or orden.dcasa_forma_pago):
                continue
            # Lo que escogió no se borra aunque ahora no rija: al volver a poner la entrega, Odoo deja el pedido sin
            # ella un instante, y el cliente que pidió pagar al recibir volvería a «Pagar ahora».
            deseadas = orden._cierre_premio_bases() \
                if orden.dcasa_forma_pago == ADELANTADO and orden._cierre_premio_aplica() else {}
            if deseadas:
                pct = orden._cierre_pct_congelado() or orden.website_id._impulso().pago_adelantado_pct
                if orden.dcasa_pago_adelantado_pct != pct:
                    orden.dcasa_pago_adelantado_pct = pct
            Linea = con_permiso(self.env['sale.order.line'].sudo()).with_context(**{CLAVE_PRECIO: PRECIO_DEL_SISTEMA})
            puestas = set()
            for linea in Linea.browse(lineas.ids):
                clave = tuple(sorted(linea.tax_ids.ids))
                if clave not in deseadas or clave in puestas:
                    linea.unlink()
                    continue
                puestas.add(clave)
                if linea.product_uom_qty != 1 or orden.currency_id.compare_amounts(
                        linea.price_unit, -deseadas[clave]):
                    linea.write({'price_unit': -deseadas[clave], 'product_uom_qty': 1})
            producto = self.env.ref('dcasa_cierre_venta.product_pago_adelantado').sudo()
            for clave in deseadas.keys() - puestas:
                Linea.create({
                    'order_id': orden.id, 'product_id': producto.id, 'product_uom_qty': 1,
                    'price_unit': -deseadas[clave], 'name': self.env._('Descuento por pagar por adelantado'),
                    'tax_ids': [(6, 0, list(clave))], 'dcasa_pago_adelantado': True, 'sequence': 9100})

    def _impulso_promos_al_dia(self):
        # Se llama en cada cambio del carrito, al pagar y al confirmar: el premio va después de las promociones.
        resultado = super()._impulso_promos_al_dia()
        self._cierre_premio_al_dia()
        return resultado

    def _impulso_ahorro_promos(self):
        return super()._impulso_ahorro_promos() - sum(self._cierre_premio_lineas().mapped('price_subtotal'))

    # ------------------------------------------------------------------ la pantalla de pago
    def _cierre_preparar_pago(self):
        """Al abrir el pago: si rige y el cliente no ha escogido, empieza en «Pagar ahora» (con el premio)."""
        self.ensure_one()
        orden = self.sudo()
        if orden.dcasa_forma_pago == ENTREGA and orden._dcasa_abono_es_exigido() and not orden._cierre_pago_hecho():
            orden.dcasa_forma_pago = False   # lo escogió antes de que se exigiera el abono
            orden._cierre_escoger_adelantado()
        if not orden.dcasa_forma_pago and not orden._dcasa_pago_en_curso() and orden._cierre_premio_aplica():
            orden.dcasa_forma_pago = ADELANTADO
        orden._cierre_premio_al_dia()

    def _cierre_escoger_adelantado(self):
        if not self._cierre_pago_hecho() and self._cierre_premio_aplica():
            self.dcasa_forma_pago = ADELANTADO
            self._cierre_premio_al_dia()

    def _cierre_escoger_pago(self, forma):
        self.ensure_one()
        orden = self.sudo()
        if forma not in (ADELANTADO, ENTREGA) or not orden._cierre_premio_aplica() \
                or (forma == ENTREGA and orden._dcasa_abono_es_exigido()):
            return
        if orden._cierre_pago_hecho():
            raise UserError(self.env._('Ya tienes un pago en curso. Espera a que termine o inténtalo en unos minutos.'))
        orden.dcasa_forma_pago = forma
        orden._cierre_premio_al_dia()

    def _cierre_es_pago_con_premio(self, pagado):
        """¿``pagado`` es justo el total con el descuento que se le dio, aunque en otra pestaña haya escogido después
        pagar al recibir o reservar con abono?"""
        self.ensure_one()
        pct = self.dcasa_pago_adelantado_pct
        reservaba = self.dcasa_abono_elegido and not self.dcasa_abono_recibido_el
        return bool(
            (reservaba or (self.dcasa_forma_pago == ENTREGA and not self.dcasa_abono_elegido)) and pct > 0
            and self.state in ('draft', 'sent') and not self.locked and not self.currency_id.compare_amounts(
                self._cierre_total(self._cierre_premio_bases(pct)), pagado))

    def _dcasa_monto_a_cobrar_ahora(self, excepto=None):
        # Tilopay pregunta esto cuando el banco ya cobró: sin esta respuesta, a quien pagó el total con su descuento se
        # le rechazaba el pago por haber cambiado de idea en otra pestaña. El pedido lo arregla ``_cierre_reponer``.
        orden = self.sudo()
        # Solo vale para el pago que se abrió con el descuento puesto: uno nuevo por el monto viejo no pasa.
        if excepto and len(excepto) == 1 and excepto.sudo().dcasa_con_premio \
                and orden._cierre_es_pago_con_premio(excepto.amount):
            return excepto.amount
        return super()._dcasa_monto_a_cobrar_ahora(excepto=excepto)

    def _cierre_reponer(self, pagado):
        self.ensure_one()
        if self._cierre_es_pago_con_premio(pagado):
            if self.dcasa_abono_elegido:
                self._dcasa_abono_limpiar()
            self.dcasa_forma_pago = ADELANTADO
            self._cierre_premio_al_dia()

    def _cierre_pago_estado(self):
        """Las cifras del selector de la pantalla de pago, o ``None`` si no sale. ``con_abono``: las dos opciones las
        enseña el selector del abono, y aquí solo cuenta el ahorro."""
        self.ensure_one()
        orden = self.sudo()
        if not orden.dcasa_forma_pago or not orden._cierre_premio_aplica():
            return None
        completo = orden._cierre_total_sin_premio()
        ahora = orden._cierre_total(orden._cierre_premio_bases())
        # El ahorro, sin ITBMS: la misma cifra que «Descuento por pagar ahora» y «Ahorraste» del resumen (la tienda
        # dice sus precios sin ITBMS). Antes era la diferencia de los totales y salían dos ahorros distintos.
        ahorro = sum(orden._cierre_premio_bases().values())
        return {'forma': orden.dcasa_forma_pago, 'completo': completo, 'ahorro': ahorro, 'ahora': ahora,
                'con_abono': orden._dcasa_abono_es_exigido()}
