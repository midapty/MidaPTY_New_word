"""Paquetes: un descuento por llevar 2 o 3 del mismo producto.

Es una promo más (``dcasa.impulso.promo``) con otra cuenta: la línea que descuenta la pone, la cambia y la quita el
mismo motor del carrito, así la ficha y el cobro dicen lo mismo. El monto es el que escribe Gerencia, sin impuesto.
"""
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.http import request


def mejor_reparto(valores, ahorro_2, ahorro_3):
    """``(ahorro, paquetes de 3, paquetes de 2)`` más conveniente para el cliente. ``valores``: lo que vale cada unidad,
    de mayor a menor.

    Una unidad entra a un paquete solo si vale al menos lo que ese paquete rebaja de más por llevarla. Así, llevar más
    nunca cuesta menos que llevar menos, por barato que sea el producto."""
    para_2 = sum(1 for valor in valores if valor >= ahorro_2) if ahorro_2 > 0 else 0
    minimo_3 = max(ahorro_2, ahorro_3 - ahorro_2) if ahorro_2 > 0 else ahorro_3
    para_3 = sum(1 for valor in valores if valor >= minimo_3) if ahorro_3 > 0 else 0
    opciones = []
    for tres in range(para_3 // 3 + 1):
        dos = max(para_2 - 3 * tres, 0) // 2
        opciones.append((tres * ahorro_3 + dos * ahorro_2, tres, dos))
    return max(opciones, key=lambda opcion: opcion[0])


class DcasaImpulsoPromo(models.Model):
    _inherit = 'dcasa.impulso.promo'

    tipo = fields.Selection([('lleva', 'Lleva N, paga M'), ('paquete', 'Paquete de 2 y 3')], required=True,
                            default='lleva')
    ahorro_2 = fields.Float('Descuento por llevar 2 ($)', digits=(10, 2),
                            help='Lo que se rebaja en total al llevar 2, sin impuesto. 0 = no hay paquete de 2.')
    ahorro_3 = fields.Float('Descuento por llevar 3 ($)', digits=(10, 2),
                            help='Lo que se rebaja en total al llevar 3, sin impuesto. 0 = no hay paquete de 3.')

    @api.depends('tipo', 'ahorro_2', 'ahorro_3', 'impulso_id.website_id')
    def _compute_nombre(self):
        paquetes = self.filtered(lambda promo: promo.tipo == 'paquete')
        super(DcasaImpulsoPromo, self - paquetes)._compute_nombre()
        for promo in paquetes:
            cantidad, ahorro = (2, promo.ahorro_2) if promo.ahorro_2 > 0 else (3, promo.ahorro_3)
            moneda = promo.impulso_id.website_id.currency_id or self.env.company.currency_id
            promo.nombre = (promo.titulo or '').strip() or self.env._(
                'Lleva %(cantidad)s y ahorra %(ahorro)s', cantidad=cantidad, ahorro=moneda.format(ahorro))

    @api.constrains('tipo', 'ahorro_2', 'ahorro_3', 'producto_ids', 'alcance')
    def _check_paquete(self):
        for promo in self.filtered(lambda p: p.tipo == 'paquete'):
            if min(promo.ahorro_2, promo.ahorro_3) < 0 or not (promo.ahorro_2 or promo.ahorro_3):
                raise ValidationError(self.env._('Escribe cuánto se descuenta por llevar 2, por llevar 3 o por ambos.'))
            if promo.ahorro_2 and promo.ahorro_3 and promo.ahorro_3 < promo.ahorro_2:
                raise ValidationError(self.env._('Llevar 3 no puede descontar menos que llevar 2.'))
            if promo.alcance == 'productos':
                for producto in promo.producto_ids:
                    if max(promo.ahorro_2, promo.ahorro_3 - promo.ahorro_2) > producto.list_price:
                        raise ValidationError(self.env._(
                            'Ese descuento es muy alto para «%s»: llevar uno más costaría menos.', producto.name))

    @api.model
    def _paquetes_vigentes(self, website):
        if not website._impulso_on('paquetes'):
            return self.browse()
        return website._impulso().paquete_ids.sudo().filtered(lambda p: p.tipo == 'paquete' and p._vigente())

    @api.model
    def _vigentes_del_sitio(self, website):
        return super()._vigentes_del_sitio(website).filtered(lambda p: p.tipo == 'lleva')

    @api.model
    def _del_carrito(self, website):
        # Los paquetes primero: una unidad que ya entró a uno no vuelve a descontar en otra promo.
        return self._paquetes_vigentes(website) + super()._del_carrito(website)

    def _plantillas_que_alcanza(self, plantillas):
        """Un producto con paquete no entra en «Lleva N, paga M»: la ficha y el carrito muestran un solo descuento."""
        alcanzadas = super()._plantillas_que_alcanza(plantillas)
        if self.tipo == 'lleva':
            for paquete in self._paquetes_vigentes(self.impulso_id.website_id) if alcanzadas else ():
                alcanzadas -= paquete._plantillas_que_alcanza(alcanzadas)
        return alcanzadas

    def _paquete_reparto(self, valores):
        self.ensure_one()
        return mejor_reparto(valores, self.ahorro_2, self.ahorro_3)

    def _paquete_falta(self, valores):
        """Cuántas unidades más, iguales a la más barata que lleva, mejoran el descuento (1 o 2), o 0. Solo hasta el
        primer paquete de 3."""
        self.ensure_one()
        ahora = self._paquete_reparto(valores)[0]
        for mas in range(1, 3 - len(valores) + 1):
            if self._paquete_reparto(valores + valores[-1:] * mas)[0] > ahora:
                return mas
        return 0

    def _rebajar(self, unidades, orden):
        if self.tipo != 'paquete':
            return super()._rebajar(unidades, orden)
        producto_de = {linea.id: linea.product_id.product_tmpl_id for linea in orden.order_line}
        por_producto = {}
        for valor, linea_id in sorted(unidades, reverse=True):
            por_producto.setdefault(producto_de[linea_id], []).append((valor, linea_id))
        partes, usadas, falta = [], [], {}
        for producto, suyas in por_producto.items():
            if producto._paquete(orden.website_id) != self:
                continue   # otro paquete va primero: el mismo que promete la ficha
            valores = [valor for valor, _linea in suyas]
            ahorro, tres, dos = self._paquete_reparto(valores)
            dentro = suyas[:3 * tres + 2 * dos]
            total = sum(valor for valor, _linea in dentro)
            partes += [(linea_id, ahorro * valor / total) for valor, linea_id in dentro]
            usadas += [linea_id for _valor, linea_id in dentro]
            if mas := self._paquete_falta(valores):
                falta.setdefault(mas, producto)
        mas = min(falta, default=0)
        return {'gratis': 0, 'falta': mas, 'falta_producto': falta.get(mas), 'partes': partes, 'usadas': usadas}


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _paquete(self, website):
        """El primer paquete vigente que alcanza este producto, o vacío."""
        self.ensure_one()
        Promo = self.env['dcasa.impulso.promo']
        return next((p for p in Promo._paquetes_vigentes(website) if p._plantillas_que_alcanza(self)), Promo)

    def _impulso_volumen(self, website, variante):
        """Los botones de cantidad de la ficha, también con los paquetes. El total es el que cobra el carrito."""
        escalones = super()._impulso_volumen(website, variante) if website._impulso_on('volumen') else []
        paquete = self._paquete(website)
        if not paquete:
            return escalones
        suelto = self._impulso_precio_cantidad(variante, 1)
        por_cantidad = {escalon['cantidad']: escalon for escalon in escalones}
        nuevas = {cantidad for cantidad, escrito in ((2, paquete.ahorro_2), (3, paquete.ahorro_3))
                  if escrito > 0 and self._paquete_alcanza_el_inventario(variante, cantidad)} - set(por_cantidad)
        for cantidad in {*por_cantidad, *nuevas}:
            ahorro, *paquetes = paquete._paquete_reparto([self._ficha_importes(variante, cantidad)[0]] * cantidad)
            if not ahorro or (cantidad in nuevas and not paquetes[3 - cantidad]):
                continue
            total = self._impulso_precio_cantidad(variante, cantidad) * cantidad
            rebaja = self._impulso_precio_par(variante, ahorro)
            por_cantidad[cantidad] = {'cantidad': cantidad, 'total': total - rebaja,
                                      'ahorro': suelto * cantidad - total + rebaja}
        return [por_cantidad[cantidad] for cantidad in sorted(por_cantidad)][:3]

    def _ficha_importes(self, producto, cantidad=1):
        """``(sin impuesto, con impuesto)`` de una unidad de ``producto`` (variante o plantilla) al llevar ``cantidad``:
        lo que tendrá la línea del carrito, diga lo que diga la tienda sobre mostrar o no el impuesto."""
        moneda, producto = request.website.currency_id, producto.sudo()
        precio, _regla = request.pricelist._get_product_price_rule(
            product=producto, quantity=cantidad, uom=producto.uom_id, currency=moneda)
        propios = producto.taxes_id._filter_taxes_by_company(self.env.company)
        impuestos = request.fiscal_position.map_tax(propios)
        precio = self.env['product.product']._get_tax_included_unit_price_from_price(
            precio, propios, product_taxes_after_fp=impuestos)
        importes = impuestos.compute_all(precio, moneda, 1, producto, self.env.user.partner_id)
        return importes['total_excluded'], importes['total_included']

    def _paquete_alcanza_el_inventario(self, variante, cantidad):
        variante = variante.sudo()
        return not variante.is_storable or variante.allow_out_of_stock_order or variante.free_qty >= cantidad


class Website(models.Model):
    _inherit = 'website'

    def _impulso_ficha_volumen(self):
        return super()._impulso_ficha_volumen() or self._impulso_on('paquetes')


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _impulso_promo_texto(self, dato):
        if dato['promo'].tipo == 'paquete':
            return self.env._('Descuento por paquete')
        return super()._impulso_promo_texto(dato)

    def _impulso_promos_resumen(self):
        """Suma a cada paquete el producto al que le falta una unidad para el siguiente descuento."""
        salida = super()._impulso_promos_resumen()
        faltan = {dato['promo'].id: dato.get('falta_producto') for dato in self._impulso_promos_calcular()} \
            if salida else {}
        for fila in salida:
            fila['paquete'] = fila['promo'].tipo == 'paquete'
            fila['falta_producto'] = faltan.get(fila['promo'].id)
        return [fila for fila in salida if not fila['paquete'] or fila['ahorro'] or fila['falta']]
