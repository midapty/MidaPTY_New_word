"""«Envío incluido» o «envío aparte»: la parte del precio de cada producto que es envío, y cómo se saca y se devuelve.

* ``dcasa_envio_parte``: cuánto del precio es envío. Lo anota Gerencia; sin anotar, su precio no trae envío.
* ``dcasa_envio_quitado``: cuánto se le quitó al precio al pasar a «envío aparte». En 0, el precio lo trae dentro.

Pasar a «aparte» le RESTA esa parte al precio que el producto tenga ese día, y volver le SUMA exactamente lo que se le
quitó. Por eso repetir el cambio no resta ni suma dos veces, y un precio que alguien cambió en el medio se respeta. Los
pedidos ya hechos no cambian; los carritos abiertos de la tienda se ponen al día.
"""
from odoo import api, fields, models
from odoo.addons.dcasa_base.models.product import _puede_cambiar_precios
from odoo.exceptions import AccessError, ValidationError

MODOS = [('incluido', 'Envío incluido en el precio'), ('aparte', 'Envío aparte')]
# Solo este objeto (que una llamada por RPC no puede fabricar) deja escribir lo que se le quitó al precio.
CLAVE, PERMISO = 'dcasa_envio_mover_precio', object()


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    dcasa_envio_parte = fields.Float(
        'Parte del precio que es envío (USD)', digits='Product Price', copy=False, groups='base.group_user',
        help='Se le descuenta al envío del cliente, para no cobrárselo dos veces. En 0, el precio no trae envío.')
    dcasa_envio_quitado = fields.Float(
        'Envío que se le quitó al precio (USD)', digits='Product Price', copy=False, readonly=True,
        groups='base.group_user',
        help='Con «Envío aparte», el precio de venta ya no trae esta parte. Al volver a «Envío incluido» se le '
             'suma otra vez.')

    @api.constrains('dcasa_envio_parte')
    def _check_dcasa_envio_parte(self):
        for producto in self.sudo():
            precio = producto.list_price + producto.dcasa_envio_quitado
            if producto.dcasa_envio_parte < 0 or (producto.dcasa_envio_parte and producto.dcasa_envio_parte >= precio):
                raise ValidationError(self.env._(
                    'La parte de envío de «%s» tiene que ser menor que su precio y no puede ser negativa.',
                    producto.name))

    @api.model_create_multi
    def create(self, vals_list):
        self._dcasa_envio_exigir(vals_list)
        return super().create(vals_list)

    def write(self, vals):
        self._dcasa_envio_exigir([vals])
        return super().write(vals)

    def _dcasa_envio_exigir(self, vals_list):
        if any(vals.get('dcasa_envio_quitado') or (self and 'dcasa_envio_quitado' in vals) for vals in vals_list) \
                and self.env.context.get(CLAVE) is not PERMISO:
            raise AccessError(self.env._('Lo que se le quitó al precio lo anota «Envío incluido o aparte».'))
        if any(vals.get('dcasa_envio_parte') or (self and 'dcasa_envio_parte' in vals) for vals in vals_list) \
                and not _puede_cambiar_precios(self.env):
            raise AccessError(self.env._('Solo Gerencia cambia la parte del precio que es envío.'))

    def _dcasa_envio_en_el_precio(self):
        """El envío que trae HOY el precio de venta de una unidad."""
        self.ensure_one()
        producto = self.sudo()
        return 0.0 if producto.dcasa_envio_quitado else producto.dcasa_envio_parte

    def _dcasa_envio_con_otro_precio(self):
        """Los que llevan además un precio puesto a mano (campaña, par, combo o lista de precios fija). Su precio no se
        mueve solo: habría que mover también el otro. Siguen como estaban, y el cliente paga lo correcto porque el envío
        se descuenta por producto."""
        productos = self.sudo()
        variantes = productos.product_variant_ids
        otros = productos.filtered(lambda p: p.type == 'combo' or p.dcasa_campana_precio > 0)
        for campo in ('dcasa_precio_par', 'dcasa_precio_combo'):
            if campo in variantes._fields:
                otros |= variantes.filtered(lambda v, campo=campo: v[campo] > 0).product_tmpl_id
        otros |= self.env['product.combo.item'].sudo().search(
            [('product_id', 'in', variantes.ids)]).product_id.product_tmpl_id
        fijos = self.env['product.pricelist.item'].sudo().search([
            ('compute_price', '=', 'fixed'), '|', ('product_tmpl_id', 'in', productos.ids),
            ('product_id', 'in', variantes.ids)])
        return productos & (otros | fijos.product_tmpl_id | fijos.product_id.product_tmpl_id)

    def _dcasa_envio_cambiar_modo(self, modo):
        """Pasa estos productos a ``modo``. Devuelve ``(cambiados, saltados)``; a los que ya están así no los toca."""
        if not _puede_cambiar_precios(self.env):
            raise AccessError(self.env._('Solo Gerencia cambia los precios.'))
        pendientes = self.filtered(
            lambda p: p.dcasa_envio_parte > 0 and not p.dcasa_envio_quitado if modo == 'aparte'
            else p.dcasa_envio_quitado > 0)
        saltados = pendientes._dcasa_envio_con_otro_precio()
        if modo == 'aparte':
            saltados |= pendientes.filtered(lambda p: p.list_price <= p.dcasa_envio_parte)
        cambiados = pendientes - saltados
        # Lo pedido hasta ahora guarda el envío que traía su precio ANTES de moverlo.
        self.env['sale.order.line'].flush_model(['dcasa_envio_parte'])
        for producto in cambiados.with_context(**{CLAVE: PERMISO}):
            if modo == 'aparte':
                parte = producto.dcasa_envio_parte
                producto.write({'list_price': producto.list_price - parte, 'dcasa_envio_quitado': parte})
            else:
                producto.write({'list_price': producto.list_price + producto.dcasa_envio_quitado,
                                'dcasa_envio_quitado': 0.0})
        if cambiados:
            self.env['sale.order']._dcasa_envio_carritos_de(cambiados)._dcasa_campana_al_dia(cambiados.ids)
        return cambiados, saltados


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    dcasa_envio_parte = fields.Float(
        'Envío dentro del precio, por unidad', compute='_compute_dcasa_envio_parte', store=True, compute_sudo=True,
        digits='Product Price', groups='base.group_user',
        help='Se guarda con el precio de la línea: si después cambia el producto, esta línea conserva la suya.')

    @api.depends('product_id', 'price_unit')
    def _compute_dcasa_envio_parte(self):
        for linea in self:
            producto = linea.product_id.product_tmpl_id
            linea.dcasa_envio_parte = producto._dcasa_envio_en_el_precio() if producto else 0.0


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    @api.model
    def _dcasa_envio_carritos_de(self, plantillas):
        """Los carritos abiertos de la tienda que llevan alguno de estos productos."""
        return self.sudo().search([('state', '=', 'draft'), ('website_id', '!=', False),
                                   ('order_line.product_id.product_tmpl_id', 'in', plantillas.ids)])


class EnvioModo(models.TransientModel):
    _name = 'dcasa.envio.modo'
    _description = 'Envío incluido o aparte'

    modo = fields.Selection(MODOS, 'Cómo está hoy', readonly=True,
                            default=lambda self: self.env['website'].get_current_website().dcasa_zonas_modo)
    parte = fields.Float('Envío que trae hoy el precio de cada producto (USD)', digits='Product Price')
    resumen = fields.Text(compute='_compute_resumen')
    resultado = fields.Text(readonly=True)

    def _compute_display_name(self):
        self.display_name = self.env._('Envío incluido o aparte')

    def _con_parte(self):
        return self.env['product.template'].search(['|', ('dcasa_envio_parte', '>', 0),
                                                    ('dcasa_envio_quitado', '>', 0)])

    def _sin_parte(self):
        """Lo que se vende en la tienda y todavía no dice cuánto de su precio es envío."""
        return self.env['product.template'].search([
            ('sale_ok', '=', True), ('is_published', '=', True), ('type', 'in', ('consu', 'combo')),
            ('list_price', '>', 0),
            ('dcasa_envio_parte', '=', 0), ('dcasa_envio_quitado', '=', 0)])

    @api.depends('modo', 'resultado')
    def _compute_resumen(self):
        for asistente in self:
            con_parte = asistente._con_parte()
            asistente.resumen = self.env._(
                'Productos con el envío dentro del precio: %(dentro)s\n'
                'Productos con el envío aparte: %(aparte)s\n'
                'Productos de la tienda sin anotar: %(sin)s',
                dentro=len(con_parte.filtered(lambda p: not p.dcasa_envio_quitado)),
                aparte=len(con_parte.filtered('dcasa_envio_quitado')), sin=len(asistente._sin_parte()))

    def _exigir(self):
        self.ensure_one()
        if not _puede_cambiar_precios(self.env):
            raise AccessError(self.env._('Solo Gerencia cambia los precios.'))

    def _abrir(self):
        return {'type': 'ir.actions.act_window', 'name': self.env._('Envío incluido o aparte'), 'res_model': self._name,
                'res_id': self.id, 'view_mode': 'form', 'target': 'new'}

    def action_anotar(self):
        """Anota la parte de envío en los productos de la tienda que no la tienen. No cambia ningún precio."""
        self._exigir()
        if self.parte <= 0:
            raise ValidationError(self.env._('Escribe cuánto del precio es envío.'))
        faltan = self._sin_parte()
        baratos = faltan.filtered(lambda p: p.list_price <= self.parte)
        anotados = faltan - baratos
        anotados.dcasa_envio_parte = self.parte
        # Sus líneas en los carritos abiertos ya traían ese envío: se anota ahí también.
        lineas = self.env['sale.order']._dcasa_envio_carritos_de(anotados).order_line.filtered(
            lambda ln: ln.product_id.product_tmpl_id in anotados)
        lineas._compute_dcasa_envio_parte()
        self.resultado = self._texto(self.env._('Productos anotados: %s', len(anotados)), baratos, self.env._(
            'Sin anotar, porque su precio no alcanza:'))
        return self._abrir()

    def action_aparte(self):
        return self._cambiar('aparte')

    def action_incluido(self):
        return self._cambiar('incluido')

    def _cambiar(self, modo):
        self._exigir()
        cambiados, saltados = self._con_parte()._dcasa_envio_cambiar_modo(modo)
        self.env['website'].sudo().search([]).dcasa_zonas_modo = modo
        self.write({'modo': modo, 'resultado': self._texto(
            self.env._('Precios cambiados: %s', len(cambiados)), saltados,
            self.env._('Siguen como estaban, porque tienen otro precio puesto a mano (campaña, par, combo o lista):'))})
        return self._abrir()

    def _texto(self, primero, productos, titulo):
        if not productos:
            return primero
        return '\n'.join([primero, '', titulo, *(f'- {nombre}' for nombre in productos.mapped('name'))])
