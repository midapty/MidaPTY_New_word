"""El premio por pagar por adelantado en vez de contra entrega.

* Rige solo si el pedido **se podría** pagar contra entrega (las mismas reglas de ``website_dcasa``) y hay otra forma
  de pago encendida. Sin esa opción no hay nada que premiar.
* La pantalla de pago enseña las dos opciones con su total. Empieza en «Pagar ahora», la que le conviene al cliente.
* El descuento es una línea negativa del pedido, por juego de impuestos, que pone, cambia y quita solo el servidor.
* El premio y el pago contra entrega no se juntan: con el premio puesto, el contra entrega no aplica ni en la lista ni
  al crear la transacción; para pagar al recibir hay que escogerlo, y ahí el premio se va.
* No se junta con el abono: quien reserva con abono paga una parte al recibir.
* Con un pago en curso no se toca nada: el total que se está pagando no puede cambiar.
"""
from odoo import api, fields, models
from odoo.addons.dcasa_base.models.venta_online import CLAVE_PRECIO, PRECIO_DEL_SISTEMA
from odoo.addons.dcasa_impulso.models.promo import aplicando, con_permiso
from odoo.addons.payment import utils as payment_utils
from odoo.exceptions import UserError, ValidationError

ADELANTADO, ENTREGA = 'adelantado', 'entrega'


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
            fuera = proveedores.filtered(lambda p: not p.dcasa_contra_entrega)
            motivo = self.env._('El cliente escogió pagar al recibir.')
        else:
            fuera = proveedores.filtered(lambda p: not p._cierre_paga_antes())
            motivo = self.env._('El cliente escogió pagar por adelantado.')
        payment_utils.add_to_report(report, fuera, available=False, reason=motivo)
        return proveedores - fuera


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    @api.model_create_multi
    def create(self, vals_list):
        transacciones = super().create(vals_list)
        for tx in transacciones.sudo():
            if not tx.provider_id._cierre_paga_antes() and tx.sale_order_ids.filtered(
                    lambda o: o.state in ('draft', 'sent')).order_line.filtered('dcasa_pago_adelantado'):
                raise ValidationError(self.env._(
                    'Tu pedido lleva el descuento por pagar por adelantado. Para pagar al recibir, escoge «Pagar al '
                    'recibir» en la pantalla de pago.'))
        return transacciones


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    dcasa_pago_adelantado = fields.Boolean(
        'Premio por pagar por adelantado', readonly=True, copy=False,
        help='La línea negativa que pone el sistema a quien paga antes de recibir. Nadie la cambia a mano.')

    def _show_in_cart(self):
        # No es un producto: sale en el total, no entre los productos, ni cuenta en el número del carrito.
        return super()._show_in_cart() and not self.dcasa_pago_adelantado

    def _dcasa_pagada_por_el_programa(self):
        return self.dcasa_pago_adelantado or super()._dcasa_pagada_por_el_programa()


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_forma_pago = fields.Selection(
        [(ADELANTADO, 'Por adelantado'), (ENTREGA, 'Al recibir')], 'Cómo escogió pagar', readonly=True, copy=False)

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

    def _cierre_premio_aplica(self):
        self.ensure_one()
        orden = self.sudo()
        sitio = orden.website_id
        if (not sitio or orden.state not in ('draft', 'sent') or orden.locked or orden.dcasa_abono_elegido
                or not sitio._impulso_on('pago_adelantado') or sitio._impulso().pago_adelantado_pct <= 0):
            return False
        proveedores = self.env['payment.provider'].sudo().search([
            ('state', 'in', ('enabled', 'test')), ('is_published', '=', True),
            ('company_id', '=', orden.company_id.id), ('website_id', 'in', (False, sitio.id))])
        if not proveedores.filtered('dcasa_contra_entrega') \
                or not proveedores.filtered(lambda p: p._cierre_paga_antes()):
            return False
        # La regla del contra entrega con el total que se cobraría al recibir: sin el premio.
        return not super()._dcasa_contra_entrega_motivo(orden._cierre_total_sin_premio())

    def _dcasa_contra_entrega_motivo(self, monto=None):
        if self.sudo()._cierre_premio_lineas():
            return self.env._('El pedido lleva el descuento por pagar por adelantado.')
        return super()._dcasa_contra_entrega_motivo(monto)

    def _dcasa_abono_motivo_no(self):
        if self.sudo()._cierre_premio_lineas():
            return self.env._('El pedido lleva el descuento por pagar por adelantado.')
        return super()._dcasa_abono_motivo_no()

    # ------------------------------------------------------------------ la cuenta
    def _cierre_premio_bases(self):
        """``{(impuestos): descuento sin impuesto}`` sobre lo que paga por los productos (ya con sus promociones)."""
        self.ensure_one()
        pct = self.website_id._impulso().pago_adelantado_pct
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
                    or not (lineas or orden.dcasa_forma_pago) or orden._cierre_pago_hecho():
                continue
            # Lo que escogió no se borra aunque ahora no rija: al volver a poner la entrega, Odoo deja el pedido sin
            # ella un instante, y el cliente que pidió pagar al recibir volvería a «Pagar ahora».
            deseadas = orden._cierre_premio_bases() \
                if orden.dcasa_forma_pago == ADELANTADO and orden._cierre_premio_aplica() else {}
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
        if not orden.dcasa_forma_pago and not orden._cierre_pago_hecho() and orden._cierre_premio_aplica():
            orden.dcasa_forma_pago = ADELANTADO
        orden._cierre_premio_al_dia()

    def _cierre_escoger_pago(self, forma):
        self.ensure_one()
        orden = self.sudo()
        if forma not in (ADELANTADO, ENTREGA) or not orden._cierre_premio_aplica():
            return
        if orden._cierre_pago_hecho():
            raise UserError(self.env._('Ya tienes un pago en curso. Espera a que termine o inténtalo en unos minutos.'))
        orden.dcasa_forma_pago = forma
        orden._cierre_premio_al_dia()

    def _cierre_pago_estado(self):
        """Las cifras del selector de la pantalla de pago, o ``None`` si no sale."""
        self.ensure_one()
        orden = self.sudo()
        if not orden.dcasa_forma_pago or not orden._cierre_premio_aplica():
            return None
        completo = orden._cierre_total_sin_premio()
        ahora = orden._cierre_total(orden._cierre_premio_bases())
        return {'forma': orden.dcasa_forma_pago, 'completo': completo, 'ahorro': completo - ahora, 'ahora': ahora}
