"""Promociones «Lleva N, paga M» (2x1, 3x2…): una regla que define la dueña y un descuento que calcula el sistema.

La regla: dentro de los productos que alcanza la promo, por cada grupo de ``lleva`` unidades se cobran ``paga`` y las
``lleva - paga`` MÁS BARATAS salen gratis (lo normal en las tiendas: la que no pagas es la de menor precio).

Cómo queda en el pedido (nada se calcula a ojo ni en el navegador):

* El carrito web lleva UNA línea negativa por promo (y por juego de impuestos) con un producto de servicio
  «Descuento por promoción»; sus impuestos son los de los productos que rebaja, así que el ITBMS queda bien. El total,
  el
  pedido y la factura suman solos y el ahorro se ve línea por línea en la factura.
* Esa línea la pone, la cambia y la quita SOLO el servidor (``_impulso_promos_al_dia``) cada vez que cambia una línea
del
  carrito, al pagar y al confirmar. Si la promo termina (fecha ``hasta``, 23:59 de Panamá) o se apaga, la línea se va al
  siguiente cambio o, a más tardar, antes de cobrar.
* Solo carritos de la tienda en línea sin confirmar. Las ventas del mostrador y las cotizaciones de las vendedoras no
  llevan promos automáticas.
* No se suma a otra cosa: no entran combos, el envío, premios de puntos, anticipos ni productos con «Precio por par»
  (ya tienen su propia regla de pares). Una unidad entra a una sola promo.
* La línea negativa la paga el programa, no la vendedora: no cuenta contra el tope de descuento de nadie.
"""
from odoo import api, fields, models
from odoo.addons.dcasa_base.models.venta_online import CLAVE_PRECIO, PRECIO_DEL_SISTEMA
from odoo.addons.website_dcasa.models.campana import limites_utc
from odoo.exceptions import AccessError, ValidationError

from .oferta_diaria import hoy_en_panama

# Un objeto, no ``True``: el contexto de una llamada RPC es JSON y nunca puede traerlo. Solo lo pone este módulo.
PERMISO = object()
APLICANDO = 'dcasa_impulso_aplicando_promos'
FIJOS_DE_LA_PROMO = {'dcasa_promo_id', 'product_id', 'product_uom_qty', 'price_unit', 'discount', 'order_id'}
TOPE_DE_UNIDADES = 400   # un carrito más grande que esto no se calcula por unidad (no existe en la práctica)


def con_permiso(registros):
    return registros.with_context(**{APLICANDO: PERMISO})


def aplicando(env):
    return env.context.get(APLICANDO) is PERMISO


class DcasaImpulsoPromo(models.Model):
    _name = 'dcasa.impulso.promo'
    _description = 'Promoción «Lleva N, paga M»'
    _order = 'sequence, id'

    impulso_id = fields.Many2one('dcasa.impulso', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    activo = fields.Boolean('Activa', default=True)
    lleva = fields.Integer('Lleva', default=3, required=True, help='Cuántas unidades forman un grupo (3 en «lleva 3, '
        'paga 2»).')
    paga = fields.Integer('Paga', default=2, required=True, help='Cuántas de ese grupo se cobran (2 en «lleva 3, '
        'paga 2»).')
    alcance = fields.Selection([
        ('todo', 'Todos los productos'), ('categorias', 'Categorías de la tienda'), ('productos',
            'Productos que elijo'),
    ], 'Aplica a', required=True, default='productos')
    categoria_ids = fields.Many2many('product.public.category', 'dcasa_impulso_promo_categoria_rel', 'promo_id',
                                     'categoria_id', string='Categorías')
    producto_ids = fields.Many2many('product.template', 'dcasa_impulso_promo_producto_rel', 'promo_id', 'producto_id',
                                    string='Productos')
    desde = fields.Date('Desde', help='Primer día (desde las 00:00, hora de Panamá). Vacío = ya está vigente.')
    hasta = fields.Date('Hasta (último día)', help='Último día (hasta las 11:59 p. m., hora de Panamá). Sale la cuenta '
                                                   'regresiva hasta ese momento. Vacío = sin fin y sin reloj.')
    nombre = fields.Char('Cómo se llama', compute='_compute_nombre', translate=False)
    titulo = fields.Char('Texto propio (opcional)', translate=True,
                         help='Si lo dejas vacío, el cartel dice «Lleva 3, paga 2». Escribe solo lo que sea cierto.')

    @api.depends('lleva', 'paga', 'titulo')
    def _compute_nombre(self):
        for promo in self:
            promo.nombre = (promo.titulo or '').strip() or self.env._(
                'Lleva %(lleva)s, paga %(paga)s', lleva=promo.lleva, paga=promo.paga)

    @api.constrains('lleva', 'paga', 'alcance', 'categoria_ids', 'producto_ids', 'desde', 'hasta')
    def _check_regla(self):
        for promo in self:
            if promo.lleva < 2 or promo.paga < 1 or promo.paga >= promo.lleva:
                raise ValidationError(self.env._(
                    'Una promo «Lleva N, paga M» necesita N de 2 o más, M de 1 o más y M menor que N.'))
            if promo.alcance == 'categorias' and not promo.categoria_ids:
                raise ValidationError(self.env._('Elige al menos una categoría para la promo.'))
            if promo.alcance == 'productos' and not promo.producto_ids:
                raise ValidationError(self.env._('Elige al menos un producto para la promo.'))
            if promo.desde and promo.hasta and promo.hasta < promo.desde:
                raise ValidationError(self.env._('La fecha final de la promo no puede ser antes de la inicial.'))

    def _avisar(self):
        self.impulso_id._avisar_borde()

    @api.model_create_multi
    def create(self, vals_list):
        promos = super().create(vals_list)
        promos._avisar()
        return promos

    def write(self, vals):
        resultado = super().write(vals)
        self._avisar()
        return resultado

    # ------------------------------------------------------------------ vigencia y alcance
    def _vigente(self, hoy=None):
        self.ensure_one()
        hoy = hoy or hoy_en_panama()
        return bool(self.activo and (not self.desde or self.desde <= hoy) and (not self.hasta or self.hasta >= hoy))

    def _fin_utc(self):
        """El instante real en que termina (23:59:59 de Panamá del día ``hasta``) o ``None`` sin fecha de fin."""
        self.ensure_one()
        return limites_utc(self.hasta, self.hasta)[1] if self.hasta else None

    def _plantillas_que_alcanza(self, plantillas):
        """De ``plantillas``, las que esta promo alcanza (sin combos ni productos con «Precio por par»)."""
        self.ensure_one()
        plantillas = plantillas.sudo().filtered(lambda p: p.type != 'combo' and not p._impulso_tiene_par())
        if self.alcance == 'productos':
            return plantillas & self.producto_ids
        if self.alcance == 'categorias':
            return plantillas.filtered(lambda p: p.public_categ_ids
                                       and self.env['product.public.category'].search_count(
                [('id', 'in', p.public_categ_ids.ids), ('id', 'child_of', self.categoria_ids.ids)], limit=1))
        return plantillas

    @api.model
    def _vigentes_del_sitio(self, website):
        """Las promos vigentes hoy de este sitio, si la tienda de impulso y las promos están encendidas."""
        if not website._impulso_on('promos'):
            return self.browse()
        memo = website._impulso_memo()
        clave = ('promos', website.id)
        if clave not in memo:
            memo[clave] = website._impulso().promo_ids.sudo().filtered(lambda p: p._vigente())
        return memo[clave]

    @api.model
    def _del_carrito(self, website):
        """Las promos que rebajan el carrito, en orden. Otro módulo suma aquí las suyas."""
        return self._vigentes_del_sitio(website)

    def _rebajar(self, unidades, orden):
        """Lo que descuenta esta promo de ``unidades`` (``[(precio, id de la línea)]``) del pedido ``orden``.

        ``partes``: ``[(id de la línea, monto sin impuesto)]``; ``usadas``: el id de la línea de cada unidad que ya no
        puede entrar a otra promo; ``gratis`` y ``falta``: lo que se le dice al cliente."""
        self.ensure_one()
        cuantas = len(unidades)
        gratis = cuantas // self.lleva * (self.lleva - self.paga)
        regaladas = sorted(unidades)[:gratis]
        return {
            'gratis': gratis, 'falta': -cuantas % self.lleva,
            'partes': [(linea_id, valor) for valor, linea_id in regaladas],
            'usadas': [linea_id for _valor, linea_id in regaladas]}


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _impulso_tiene_par(self):
        self.ensure_one()
        return any(v.dcasa_precio_par > 0 for v in self.sudo().product_variant_ids
                   if 'dcasa_precio_par' in v._fields)

    def _impulso_promo(self, website):
        """La primera promo vigente que alcanza este producto, o vacío."""
        self.ensure_one()
        for promo in self.env['dcasa.impulso.promo']._vigentes_del_sitio(website):
            if promo._plantillas_que_alcanza(self):
                return promo
        return self.env['dcasa.impulso.promo']


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _impulso_lineas_carrito(self):
        """Las líneas que se pintan como productos del carrito (las de promo van en su propio bloque)."""
        self.ensure_one()
        return self.website_order_line.filtered(lambda linea: not linea.dcasa_promo_id)

    @api.depends('order_line.product_uom_qty', 'order_line.product_id')
    def _compute_cart_info(self):
        """La línea de una promo es un descuento: no suma un producto al número del carrito."""
        super()._compute_cart_info()
        for orden in self:
            orden.cart_quantity -= len(orden.website_order_line.filtered('dcasa_promo_id'))

    def _impulso_promos_calcular(self):
        """``[{'promo', 'gratis', 'bases': {(impuestos): base sin impuesto}, 'falta'}]`` para este carrito."""
        self.ensure_one()
        promos = self.env['dcasa.impulso.promo']._del_carrito(self.website_id)
        if not promos:
            return []
        lineas = self.order_line.filtered(lambda linea: linea._impulso_elegible())
        libres = {linea.id: int(linea.product_uom_qty) for linea in lineas}
        precio = {linea.id: linea.price_subtotal / linea.product_uom_qty for linea in lineas}
        resultado = []
        for promo in promos:
            alcanzadas = promo._plantillas_que_alcanza(lineas.product_id.product_tmpl_id)
            unidades = []
            for linea in lineas:
                if linea.product_id.product_tmpl_id in alcanzadas:
                    unidades += [(precio[linea.id], linea.id)] * libres[linea.id]
            if len(unidades) > TOPE_DE_UNIDADES:
                continue
            rebaja = promo._rebajar(unidades, self)
            bases = {}
            por_id = {linea.id: linea for linea in lineas}
            for linea_id, valor in rebaja.pop('partes'):
                clave = tuple(sorted(por_id[linea_id].tax_ids.ids))
                bases[clave] = bases.get(clave, 0.0) + valor
            for linea_id in rebaja.pop('usadas'):
                libres[linea_id] -= 1
            resultado.append({'promo': promo, 'bases': bases, 'unidades': len(unidades), **rebaja})
        return resultado

    def _get_copiable_order_lines(self):
        # Copiada perdería su marca y quedaría como un descuento a mano: en la copia la vuelve a poner el servidor.
        return super()._get_copiable_order_lines().filtered(lambda linea: not linea.dcasa_promo_id)

    def _get_update_prices_lines(self):
        # «Actualizar precios» no toca la línea de la promo: no tiene precio de lista, la calcula el servidor.
        return super()._get_update_prices_lines().filtered(lambda linea: not linea.dcasa_promo_id)

    def _impulso_promos_al_dia(self):
        """Deja las líneas de promo del carrito iguales a lo que toca ahora (crea, ajusta o quita)."""
        for orden in self.exists():
            if orden.state not in ('draft', 'sent') or orden.locked or aplicando(orden.env):
                continue
            existentes = orden.order_line.filtered('dcasa_promo_id')
            # Un pedido que dejó de ser de la tienda no conserva el descuento de la tienda.
            if not existentes and (not orden.website_id or not self.env['dcasa.impulso.promo'].sudo().search_count(
                    [('activo', '=', True)], limit=1)):
                continue
            deseadas = {}
            for dato in orden._impulso_promos_calcular() if orden.website_id else ():
                for impuestos, base in dato['bases'].items():
                    deseadas[(dato['promo'].id, impuestos)] = (dato, base)
            Linea = con_permiso(self.env['sale.order.line'].sudo()).with_context(**{CLAVE_PRECIO: PRECIO_DEL_SISTEMA})
            producto = self.env.ref('dcasa_impulso.product_descuento_promo').sudo()
            moneda = orden.currency_id
            vistas = set()
            for linea in existentes:
                clave = (linea.dcasa_promo_id.id, tuple(sorted(linea.tax_ids.ids)))
                if clave in deseadas and clave not in vistas:
                    vistas.add(clave)
                    dato, base = deseadas[clave]
                    valores = {'price_unit': -moneda.round(base), 'name': orden._impulso_promo_texto(dato),
                               'product_uom_qty': 1}
                    if linea.price_unit != valores['price_unit'] or linea.name != valores['name'] \
                            or linea.product_uom_qty != 1:
                        Linea.browse(linea.id).write(valores)
                else:
                    Linea.browse(linea.id).unlink()
            for clave, (dato, base) in deseadas.items():
                if clave in vistas:
                    continue
                Linea.create({
                    'order_id': orden.id, 'product_id': producto.id, 'product_uom_qty': 1,
                    'price_unit': -moneda.round(base), 'name': orden._impulso_promo_texto(dato),
                    'tax_ids': [(6, 0, list(clave[1]))], 'dcasa_promo_id': dato['promo'].id, 'sequence': 9000})

    def _impulso_promo_texto(self, dato):
        return self.env._('Promo «%(nombre)s»: %(gratis)s gratis', nombre=dato['promo'].nombre, gratis=dato['gratis'])

    def _impulso_promos_resumen(self):
        """Para el carrito: lo que ya ahorra cada promo y lo que le falta para la siguiente. Solo cifras del pedido."""
        self.ensure_one()
        ahorrado = {}
        for linea in self.order_line.filtered('dcasa_promo_id'):
            ahorrado[linea.dcasa_promo_id.id] = ahorrado.get(linea.dcasa_promo_id.id, 0.0) - linea.price_subtotal
        salida = []
        for dato in self._impulso_promos_calcular():
            promo = dato['promo']
            if not dato['unidades']:
                continue
            fin = promo._fin_utc()
            salida.append({
                'promo': promo, 'nombre': promo.nombre, 'gratis': dato['gratis'], 'falta': dato['falta'],
                'ahorro': ahorrado.get(promo.id, 0.0), 'reloj': self.website_id._impulso_reloj(fin) if fin else None})
        return salida

    def _impulso_ahorro_promos(self):
        self.ensure_one()
        return -sum(self.order_line.filtered('dcasa_promo_id').mapped('price_subtotal'))

    def _check_cart_is_ready_to_be_paid(self):
        # El último paso antes de cobrar: una promo que terminó se va y el precio de ayer (oferta del día) se corrige.
        self._impulso_diaria_al_dia()
        self._impulso_promos_al_dia()
        return super()._check_cart_is_ready_to_be_paid()

    def _impulso_diaria_al_dia(self):
        Regla = self.env['product.pricelist.item'].sudo()
        if not self or not hasattr(self, '_dcasa_campana_al_dia'):
            return
        reglas = Regla.with_context(active_test=False).search([('dcasa_impulso_diaria', '=', True)])
        if reglas:
            self._dcasa_campana_al_dia(set(reglas.product_tmpl_id.ids))

    def write(self, vals):
        resultado = super().write(vals)
        # Al volver a borrador también: cancelado no se recalcula, y pudo cambiar mientras tanto.
        if 'website_id' in vals or vals.get('state') in ('draft', 'sent'):
            self._impulso_promos_al_dia()
        return resultado

    def _impulso_con_pago(self):
        self.ensure_one()
        return self._dcasa_comprobante_en_revision() or bool(
            self.sudo().transaction_ids.filtered(lambda tx: tx.state in ('pending', 'authorized', 'done')))

    def action_confirm(self):
        # Con un pago ya hecho (o su comprobante en Caja) se respeta lo que el cliente vio al pagar, aunque la promo
        # haya terminado en ese rato.
        web = self.filtered(lambda o: o.website_id and o.state in ('draft', 'sent') and not o._impulso_con_pago())
        if web:
            web._impulso_diaria_al_dia()
            web._impulso_promos_al_dia()
        self.filtered(lambda o: not o.website_id)._impulso_promos_al_dia()
        return super().action_confirm()


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    dcasa_promo_id = fields.Many2one(
        'dcasa.impulso.promo', 'Promo «Lleva N, paga M»', readonly=True, copy=False, ondelete='set null', index=True,
        help='La línea negativa que pone el sistema por una promo. Nadie la cambia a mano.')

    def _impulso_elegible(self):
        """¿Esta línea puede entrar a una promo? Producto normal, de venta, sin nada raro encima."""
        self.ensure_one()
        producto = self.product_id
        recompensa = 'is_reward_line' in self._fields and self.is_reward_line
        return bool(
            producto and not self.display_type and not self.dcasa_promo_id and not self.is_delivery
            and not self.is_downpayment and producto.type != 'combo' and not self.combo_item_id
            and not self.linked_line_id and not recompensa
            and not ('dcasa_canje_id' in self._fields and self.dcasa_canje_id)
            and self.product_uom_qty >= 1 and self.price_subtotal > 0
            and not producto.product_tmpl_id._impulso_tiene_par())

    def _dcasa_pagada_por_el_programa(self):
        return bool(self.dcasa_promo_id) or super()._dcasa_pagada_por_el_programa()

    # --- cada cambio del carrito vuelve a calcular las promos ---------------------------------------------------
    def _impulso_al_dia(self):
        if aplicando(self.env) or self.env.context.get('install_mode'):
            return
        # ``exists()``: una línea repetida de la promoción de envío se borra DENTRO de su propio ``create`` (la
        # sincronización deja una sola); sin esto, leer su pedido da «Record does not exist» (corrida de la CI).
        ordenes = self.exists().order_id.filtered(lambda o: o.website_id and o.state in ('draft', 'sent'))
        if ordenes:
            ordenes._impulso_promos_al_dia()

    def _impulso_corrige_gerencia(self):
        """Con el pedido ya confirmado el sistema no recalcula: Gerencia puede corregir la línea a mano."""
        usuario = self.env.user
        return (not self.order_id.filtered(lambda o: o.state in ('draft', 'sent'))
                and (usuario.has_group('dcasa_base.group_gerencia') or usuario.has_group('base.group_system')))

    # La marca y las cifras de la línea de promoción son solo del servidor.
    def _impulso_solo_el_servidor(self, afecta):
        if afecta and not self.env.su and not aplicando(self.env):
            raise AccessError(self.env._('La línea de una promoción la pone y la cambia solo el sistema.'))

    @api.model_create_multi
    def create(self, vals_list):
        self._impulso_solo_el_servidor(any(vals.get('dcasa_promo_id') for vals in vals_list))
        lineas = super().create(vals_list)
        lineas._impulso_al_dia()
        return lineas

    def write(self, vals):
        if FIJOS_DE_LA_PROMO & vals.keys():
            de_promo = self.sudo().filtered('dcasa_promo_id').with_env(self.env)
            self._impulso_solo_el_servidor(vals.get('dcasa_promo_id') or (de_promo and (
                vals.keys() & {'dcasa_promo_id', 'order_id'} or not de_promo._impulso_corrige_gerencia())))
        if 'product_uom_qty' in vals and not self.env.su and not aplicando(self.env):
            nueva = vals['product_uom_qty']
            menos = self.filtered(lambda linea: linea.state == 'sale' and nueva < linea.product_uom_qty
                                  and linea.sudo().order_id.order_line.dcasa_promo_id)
            if menos and not menos._impulso_corrige_gerencia():
                raise AccessError(self.env._(
                    'Este pedido confirmado lleva un descuento por cantidad: solo Gerencia puede bajar la cantidad.'))
        antes = self.order_id if 'order_id' in vals else self.env['sale.order']
        resultado = super().write(vals)
        if antes and not aplicando(self.env):
            antes._impulso_promos_al_dia()
        if {'product_id', 'product_uom_qty', 'price_unit', 'discount', 'tax_ids', 'order_id'} & set(vals):
            self._impulso_al_dia()
        return resultado

    def unlink(self):
        ordenes = self.order_id
        resultado = super().unlink()
        if not aplicando(self.env):
            ordenes.exists().filtered(lambda o: o.website_id and o.state in ('draft', 'sent'))._impulso_promos_al_dia()
        return resultado
