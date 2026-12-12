"""La búsqueda única de pedidos: UNA caja que encuentra por número de pedido, número de factura, cliente, teléfono,
referencia de pago y producto o variante.

Es un campo de búsqueda sin valor (``dcasa_buscar``): solo existe para que la vista de búsqueda pueda usarlo. Las
subconsultas van con ``sudo`` (una vendedora no lee pagos ni facturas), pero el resultado se vuelve a filtrar con las
reglas de la persona al buscar en ``sale.order``: con «ver solo lo suyo», nadie encuentra pedidos de otra persona por
más que acierte el teléfono o la referencia de pago.
"""
import re

from odoo import api, fields, models
from odoo.fields import Domain

# Un teléfono se busca por sus dígitos (da igual si lo escriben «6000-0123» o «+507 6000 0123»). Con menos dígitos que
# estos no se busca por teléfono: «12» encontraría casi todo.
MIN_DIGITOS_TELEFONO = 4
SOLO_TELEFONO = re.compile(r'^[\d\s+\-().]+$')
# Las palabras que se piden juntas en UNA línea del pedido («crema rojo» = esa crema en rojo).
MAX_PALABRAS = 6


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_buscar = fields.Char(
        'Buscar en todo', compute='_compute_dcasa_buscar', search='_search_dcasa_buscar', readonly=True,
        help='Número de pedido o de factura, cliente, teléfono, referencia de pago o producto (también su variante).')

    @api.depends()
    def _compute_dcasa_buscar(self):
        self.dcasa_buscar = False

    @api.model
    def _search_dcasa_buscar(self, operator, value):
        if operator not in ('ilike', 'like', '=') or not isinstance(value, str):
            return NotImplemented
        texto = value.strip()
        if not texto:
            return Domain.TRUE
        orden = self.sudo().with_context(active_test=False)
        consulta = orden._search(Domain.OR(self._dcasa_buscar_dominios(texto)))
        return [('id', 'in', consulta)]

    @api.model
    def _dcasa_buscar_dominios(self, texto):
        """Los caminos por donde se busca ``texto`` (se juntan con «o»)."""
        dominios = [
            # Pedido y referencia del cliente.
            Domain('name', 'ilike', texto),
            Domain('client_order_ref', 'ilike', texto),
            # Factura (o nota de crédito) del pedido.
            Domain('order_line', 'any', Domain('invoice_lines', 'any', Domain('move_id', 'any', Domain.OR([
                Domain('name', 'ilike', texto), Domain('payment_reference', 'ilike', texto)])))),
            # Cliente: el de la factura y el de la entrega también.
            Domain('partner_id', 'any', Domain.OR([
                Domain('name', 'ilike', texto), Domain('complete_name', 'ilike', texto),
                Domain('email', 'ilike', texto), Domain('ref', 'ilike', texto)])),
            Domain('partner_shipping_id', 'any', Domain('name', 'ilike', texto)),
            # Referencia de pago (Tilopay, Yappy, transferencia…).
            Domain('transaction_ids', 'any', self._dcasa_buscar_dominio_pago(texto)),
        ]
        socios = self._dcasa_buscar_telefono(texto)
        if socios:
            dominios.append(Domain.OR([Domain('partner_id', 'in', socios), Domain('partner_shipping_id', 'in', socios),
                                       Domain('partner_invoice_id', 'in', socios)]))
        producto = self._dcasa_buscar_dominio_producto(texto)
        if producto:
            dominios.append(Domain('order_line', 'any', producto))
        return dominios

    @api.model
    def _dcasa_buscar_dominio_pago(self, texto):
        campos = ['reference', 'provider_reference', 'dcasa_tilopay_orden', 'dcasa_yappy_orden']
        tx = self.env['payment.transaction']
        return Domain.OR([Domain(campo, 'ilike', texto) for campo in campos if campo in tx._fields])

    @api.model
    def _dcasa_buscar_telefono(self, texto):
        """Los ids de los contactos cuyo teléfono lleva esos dígitos, o ``[]`` si el texto no parece un teléfono."""
        if not SOLO_TELEFONO.match(texto):
            return []
        digitos = re.sub(r'\D', '', texto)
        if len(digitos) < MIN_DIGITOS_TELEFONO:
            return []
        self.env.cr.execute(
            r"SELECT id FROM res_partner WHERE regexp_replace(COALESCE(phone, ''), '\D', '', 'g') LIKE %s",
            [f'%{digitos}%'])
        return [fila[0] for fila in self.env.cr.fetchall()]

    @api.model
    def _dcasa_buscar_dominio_producto(self, texto):
        """Una línea del pedido que tenga TODAS las palabras: en su descripción (que lleva la variante), en el código
        interno, en el código de barras o en los valores de la variante (color, talla…)."""
        palabras = texto.split()[:MAX_PALABRAS]
        if not palabras:
            return None
        por_palabra = []
        for palabra in palabras:
            por_palabra.append(Domain.OR([
                Domain('name', 'ilike', palabra),
                Domain('product_id', 'any', Domain.OR([
                    Domain('default_code', 'ilike', palabra),
                    Domain('barcode', '=', palabra),
                    Domain('product_template_attribute_value_ids', 'any', Domain('name', 'ilike', palabra)),
                ]))]))
        return Domain.AND(por_palabra)


PARAMETRO_STOCK_BAJO = 'dcasa_pedidos.stock_bajo'


class SaleOrderStockBajo(models.Model):
    _inherit = 'sale.order'

    dcasa_stock_bajo = fields.Boolean(
        'Con variantes con poco stock', compute='_compute_dcasa_stock_bajo', search='_search_dcasa_stock_bajo',
        readonly=True,
        help='El pedido sigue abierto y alguna de sus variantes está agotada o con poco stock. «Poco» lo define la '
             'dueña en el parámetro dcasa_pedidos.stock_bajo (unidades); si no se escribe, solo cuentan las agotadas.')

    @api.depends()
    def _compute_dcasa_stock_bajo(self):
        self.dcasa_stock_bajo = False

    @api.model
    def _dcasa_umbral_stock_bajo(self):
        """Hasta cuántas unidades cuenta como «poco stock»: lo escribe la dueña; vacío o inválido = 0 (agotado)."""
        valor = self.env['ir.config_parameter'].sudo().get_param(PARAMETRO_STOCK_BAJO) or ''
        try:
            return max(float(valor.replace(',', '.')), 0.0)
        except ValueError:
            return 0.0

    @api.model
    def _search_dcasa_stock_bajo(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            return NotImplemented
        productos = self.env['product.product'].sudo()._search(
            [('is_storable', '=', True), ('qty_available', '<=', self._dcasa_umbral_stock_bajo())])
        cerrados = ['entregado', 'cancelado', 'devuelto', 'reembolsado']
        abiertos = Domain('state', '=', 'sale') & Domain('dcasa_estado_simple', 'not in', cerrados)
        con_poco = abiertos & Domain('order_line', 'any', Domain('product_id', 'in', productos))
        consulta = self.sudo()._search(con_poco)
        return [('id', 'in' if (operator == '=') == value else 'not in', consulta)]
