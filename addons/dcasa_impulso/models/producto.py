"""Datos reales por producto: ahorro de un combo, volumen, complementos y «también compraron»."""
from datetime import timedelta

from odoo import fields, models
from odoo.fields import Domain


class ProductPublicCategory(models.Model):
    _inherit = 'product.public.category'

    dcasa_icono = fields.Char('Ícono (chip de la portada)', help='Nombre de un ícono, como fa-heart. Vacío = fa-tag.')


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _impulso_ahorro_combo(self, website):
        """«Ahorras desde $X» de un combo de Odoo: suma del producto MÁS BARATO de cada grupo del combo (lo mínimo que
        costarían sueltas) menos el precio del combo. ``None`` si no hay ahorro real."""
        self.ensure_one()
        piezas = sum(self.sudo().combo_ids.mapped('base_price'))
        ahorro = piezas - self.list_price
        if website.currency_id.compare_amounts(ahorro, 0) <= 0:
            return None
        return {'piezas': piezas, 'ahorro': ahorro}

    def _impulso_complementos(self, website, limite=4):
        """Productos que la dueña marcó como accesorios de este (campo estándar de Odoo), publicados y con
        compra directa o ficha."""
        self.ensure_one()
        accesorios = self.sudo().accessory_product_ids.mapped('product_tmpl_id')
        return self._impulso_publicados(website, accesorios, limite)

    def _impulso_publicados(self, website, plantillas, limite):
        ids = plantillas.ids
        if not ids:
            return self.browse()
        return self.search(Domain.AND([website._dcasa_dominio_publicado(), [('id', 'in', ids)]]), limit=limite)

    def _impulso_tambien_compraron(self, website, limite=4):
        """Productos que más aparecen junto a este en pedidos confirmados de los últimos 180 días, solo si al menos
        ``minimo_tambien`` pedidos distintos lo respaldan. Sin suficientes datos, vacío (no se inventa)."""
        self.ensure_one()
        minimo = website._impulso().minimo_tambien
        if minimo <= 0:
            return self.browse()
        Linea = self.env['sale.order.line'].sudo()
        desde = fields.Datetime.now() - timedelta(days=180)
        pedidos = Linea._read_group(
            [('product_id.product_tmpl_id', '=', self.id), ('state', 'in', ('sale', 'done')),
             ('order_id.date_order', '>=', desde)], ['order_id'])
        orden_ids = [o.id for (o,) in pedidos]
        if len(orden_ids) < minimo:
            return self.browse()
        grupos = Linea._read_group(
            [('order_id', 'in', orden_ids), ('product_id', '!=', False), ('product_id.product_tmpl_id', '!=', self.id),
             ('is_delivery', '=', False)],
            ['product_id'], ['order_id:count_distinct'], order='order_id:count_distinct desc', limit=limite * 6)
        validos = []
        for prod, n in grupos:
            if n >= minimo and prod.product_tmpl_id.id not in validos:
                validos.append(prod.product_tmpl_id.id)
        return self._impulso_publicados(website, self.browse(validos), limite).sorted(key=lambda p: validos.index(p.id))

    def _impulso_volumen(self, website, variante):
        """Escalones reales de precio por cantidad de ``variante``: ``[{'cantidad', 'total', 'ahorro', 'texto'}]``.

        Fuentes: el «Precio por par» (dcasa_catalogo) y las reglas de la tarifa con cantidad mínima. Solo entran
        escalones donde comprar más cuesta menos que comprar suelto; si no hay ninguno, lista vacía."""
        self.ensure_one()
        moneda = website.currency_id
        if not (request_tiene_tarifa(self.env)):
            return []
        precio1 = self._impulso_precio_cantidad(variante, 1)
        if not precio1:
            return []
        escalones = {}
        par = variante.sudo().dcasa_precio_par if 'dcasa_precio_par' in variante._fields else 0
        if par > 0:
            for cantidad in (2, 3, 4):
                total = (cantidad // 2) * self._impulso_precio_par(variante, par) + (cantidad % 2) * precio1
                escalones[cantidad] = total
        from odoo.http import request
        tarifa = request.pricelist.sudo()
        minimos = sorted({i.min_quantity for i in tarifa.item_ids if i.min_quantity > 1})[:3]
        for cantidad in minimos:
            c = int(cantidad)
            escalones[c] = min(escalones.get(c, float('inf')), self._impulso_precio_cantidad(variante, c) * c)
        salida = []
        for cantidad in sorted(escalones):
            total = escalones[cantidad]
            ahorro = precio1 * cantidad - total
            if moneda.compare_amounts(ahorro, 0) > 0:
                salida.append({'cantidad': cantidad, 'total': total, 'ahorro': ahorro})
        return salida[:3]

    def _impulso_volumen_variantes(self, website):
        """``{variante_id: escalones}`` solo de las variantes que tienen alguno (máximo 12 variantes)."""
        self.ensure_one()
        salida = {}
        for variante in self.sudo().product_variant_ids[:12]:
            escalones = self._impulso_volumen(website, variante)
            if escalones:
                salida[variante.id] = escalones
        return salida

    def _impulso_precio_cantidad(self, variante, cantidad):
        """Precio unitario que cobra la tarifa del visitante a esa cantidad, con impuestos como los muestra el sitio."""
        from odoo.http import request
        website = request.website
        variante = variante.sudo()
        precio, _regla = request.pricelist._get_product_price_rule(
            product=variante, quantity=cantidad, uom=variante.uom_id, currency=website.currency_id)
        impuestos = variante.taxes_id._filter_taxes_by_company(self.env.company)
        return self._apply_taxes_to_price(
            precio, website.currency_id, impuestos, request.fiscal_position.map_tax(impuestos), variante,
                website=website)

    def _impulso_precio_par(self, variante, par):
        """Un par (2 unidades) con los mismos impuestos que el precio mostrado."""
        from odoo.http import request
        website = request.website
        impuestos = variante.sudo().taxes_id._filter_taxes_by_company(self.env.company)
        return self._apply_taxes_to_price(
            par, website.currency_id, impuestos, request.fiscal_position.map_tax(impuestos), variante, website=website)


def request_tiene_tarifa(env):
    from odoo.http import request
    return bool(request) and hasattr(request, 'pricelist') and hasattr(request, 'fiscal_position')
