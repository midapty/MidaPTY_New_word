"""Paquetes: un descuento por llevar 2 o 3 del mismo producto.

Es una promo más (``dcasa.impulso.promo``) con otra cuenta: la línea que descuenta la pone, la cambia y la quita el
mismo motor del carrito, así la ficha y el cobro dicen lo mismo. El monto es el que escribe Gerencia, sin impuesto.
"""
from odoo import api, fields, models
from odoo.exceptions import ValidationError


def mejor_reparto(cuantas, ahorro_2, ahorro_3):
    """``(ahorro, paquetes de 3, paquetes de 2)`` más conveniente para el cliente con ``cuantas`` unidades."""
    opciones = [(0.0, 0, 0)]
    for tres in range(cuantas // 3 + 1 if ahorro_3 > 0 else 1):
        dos = (cuantas - 3 * tres) // 2 if ahorro_2 > 0 else 0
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
                    if promo.ahorro_2 >= producto.list_price * 2 or promo.ahorro_3 >= producto.list_price * 3:
                        raise ValidationError(self.env._(
                            'El descuento del paquete es mayor que lo que cuesta «%s».', producto.name))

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

    def _paquete_ahorro(self, cuantas, valor):
        """Lo que se rebaja al llevar ``cuantas`` unidades que juntas valen ``valor``; nunca todo lo que valen."""
        self.ensure_one()
        ahorro, tres, dos = mejor_reparto(cuantas, self.ahorro_2, self.ahorro_3)
        return (ahorro, 3 * tres + 2 * dos) if 0 < ahorro < valor else (0.0, 0)

    def _paquete_falta(self, cuantas):
        """Cuántas unidades más mejoran el descuento (1 o 2), o 0. Solo hasta el primer paquete de 3."""
        self.ensure_one()
        ahora = mejor_reparto(cuantas, self.ahorro_2, self.ahorro_3)[0]
        for mas in range(1, 3 - cuantas + 1):
            if mejor_reparto(cuantas + mas, self.ahorro_2, self.ahorro_3)[0] > ahora:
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
            total = sum(valor for valor, _linea in suyas)
            ahorro, dentro = self._paquete_ahorro(len(suyas), total)
            partes += [(linea_id, ahorro * valor / total) for valor, linea_id in suyas if ahorro]
            usadas += [linea_id for _valor, linea_id in suyas[:dentro]]
            if mas := self._paquete_falta(len(suyas)):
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
        for cantidad, ahorro in ((2, paquete.ahorro_2), (3, paquete.ahorro_3)):
            if ahorro <= 0 or not self._paquete_alcanza_el_inventario(variante, cantidad):
                continue
            total = self._impulso_precio_cantidad(variante, cantidad) * cantidad
            rebaja = self._impulso_precio_par(variante, ahorro)
            if rebaja < total:
                por_cantidad[cantidad] = {'cantidad': cantidad, 'total': total - rebaja,
                                          'ahorro': suelto * cantidad - total + rebaja}
        return [por_cantidad[cantidad] for cantidad in sorted(por_cantidad)][:3]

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
