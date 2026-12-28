"""Cambiar a mano (pantalla de Ventas) los productos de una cotización que el cliente ya está pagando.

La Zona, Brian, los combos y «Cobrar premio» ya preguntan antes (``_dcasa_exigir_corregible``). La pantalla de Ventas
no: una persona cambiaba una línea y el cliente pagaba el total de antes. Aquí se cubre lo que esa persona hace con las
líneas (la tabla, el descuento, «Actualizar precios»), porque todo termina en crear, cambiar o quitar una línea; y el
envío, que Odoo pone con ``sudo``, en ``set_delivery_line``.

Es más suave que el freno de los agentes, a propósito: solo frena con el comprobante en Caja o con un pago que la
pasarela ya tiene andando. Con un pago abierto y sin terminar solo avisa (si no, un cliente que se arrepintió dejaba la
cotización trancada 2 horas), y con uno ya hecho también, porque a veces la persona corrige justo para que cuadre.
Lo que corre con ``sudo`` (el sistema) pasa: tiene sus propias reglas."""
from odoo import api, fields, models
from odoo.exceptions import UserError

# Lo que cambia el total. El resto (la descripción, el orden, una nota) se puede tocar siempre.
CAMPOS_DEL_TOTAL = {'product_id', 'product_uom_qty', 'product_uom_id', 'price_unit', 'discount', 'tax_ids', 'order_id'}

# La transferencia y el pago al recibir se quedan «pendientes» hasta que alguien del equipo los cobra: el cliente
# todavía no ha pagado nada, y corregirle el pedido en ese rato es normal.
SIN_PASARELA = ('custom', 'none')


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_aviso_cobro = fields.Char('Aviso del pago en camino', compute='_compute_dcasa_aviso_cobro')

    @api.depends('state', 'transaction_ids.state')
    def _compute_dcasa_aviso_cobro(self):
        for orden in self:
            guardada = orden._origin     # mientras se edita la pantalla, la venta de verdad es esta
            abierta = guardada and guardada.state in ('draft', 'sent')
            orden.dcasa_aviso_cobro = (
                guardada._dcasa_freno_a_mano() or guardada._dcasa_aviso_de_pago()) if abierta else False

    def _dcasa_comprobante_en_revision(self):
        return bool(self._dcasa_comprobantes_por_validar()) or super()._dcasa_comprobante_en_revision()

    def _dcasa_aviso_de_pago(self):
        self.ensure_one()
        if not self._dcasa_pago_en_curso():
            return False
        return self.env._('El cliente ya abrió un pago de esta cotización. Si cambias los productos, avísale: puede '
                          'pagar el total de antes.')

    def _dcasa_freno_a_mano(self):
        self.ensure_one()
        orden = self.sudo()
        if orden.state not in ('draft', 'sent'):
            return ''
        if orden._dcasa_comprobante_en_revision():
            return self.env._('%s tiene un comprobante que Caja está revisando: los productos no se cambian hasta que '
                              'Caja lo valide o lo rechace.', orden.name)
        if orden.transaction_ids.filtered(
                lambda tx: tx.state in ('pending', 'authorized') and tx.provider_id.code not in SIN_PASARELA):
            return self.env._('%s tiene un pago en curso: los productos no se cambian hasta saber si pasó.', orden.name)
        return super()._dcasa_freno_a_mano()

    def set_delivery_line(self, carrier, amount):
        self.env['sale.order.line']._dcasa_exigir_ventas_libres(self)
        return super().set_delivery_line(carrier, amount)


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    @api.model
    def _dcasa_exigir_ventas_libres(self, ordenes):
        """Sin candado aparte: cambiar el total ya escribe la fila de la venta, así que si el comprobante entra en ese
        momento uno de los dos choca y Odoo repite su petición, que entonces sí lo ve."""
        if self.env.su or not self.env.user._is_internal():
            return
        for orden in ordenes:
            freno = orden._dcasa_freno_a_mano()
            if freno:
                raise UserError(freno)

    @api.model_create_multi
    def create(self, vals_list):
        con_importe = {vals.get('order_id') for vals in vals_list if not vals.get('display_type')}
        self._dcasa_exigir_ventas_libres(self.env['sale.order'].browse(sorted(filter(None, con_importe))))
        return super().create(vals_list)

    def write(self, vals):
        if CAMPOS_DEL_TOTAL.intersection(vals):
            ordenes = self.order_id
            if vals.get('order_id'):
                ordenes |= ordenes.browse(vals['order_id'])
            self._dcasa_exigir_ventas_libres(ordenes)
        return super().write(vals)

    def unlink(self):
        self._dcasa_exigir_ventas_libres(self.filtered(lambda linea: not linea.display_type).order_id)
        return super().unlink()
