"""El carrito: cuánto ahorra el cliente y cuánto le falta para el envío gratis, con cifras del propio pedido."""
from odoo import models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _impulso_ahorro_total(self):
        """Suma de (precio de lista − precio cobrado) × cantidad de las líneas normales del carrito. Es lo que de
        verdad ahorra el cliente frente al precio de lista; sin diferencia, 0."""
        self.ensure_one()
        moneda = self.currency_id
        total = 0.0
        for linea in self.website_order_line:
            recompensa = 'is_reward_line' in linea._fields and linea.is_reward_line
            if linea.display_type or linea.product_type == 'combo' or linea.combo_item_id or linea.is_delivery \
                    or recompensa:
                continue
            lista = linea.product_id.lst_price
            if lista and linea.product_uom_qty:
                cobrado = linea.price_unit * (1 - (linea.discount or 0) / 100)
                dif = lista - cobrado
                if moneda.compare_amounts(dif, 0) > 0:
                    total += dif * linea.product_uom_qty
        return moneda.round(total + self._impulso_ahorro_promos())

    def _impulso_envio_gratis(self, umbral):
        """``{'falta', 'pct', 'logrado', 'monto'}`` de la compra frente al umbral real; ``None`` sin umbral."""
        self.ensure_one()
        if not umbral:
            return None
        lineas = self.website_order_line.filtered(lambda lin: not lin.is_delivery)
        # Un combo se ve en una línea de $0; lo que vale está en sus piezas.
        lineas |= self.order_line.filtered(lambda lin: lin.combo_item_id and lin.linked_line_id in lineas)
        compra = sum(lineas.mapped('price_subtotal' if umbral['mide'] == 'sin_itbms' else 'price_total'))
        monto = umbral['monto']
        logrado = self.currency_id.compare_amounts(compra, monto) > 0
        falta = max(0.0, monto - compra)
        return {'falta': falta, 'pct': 100 if logrado else int(min(99, compra * 100 / monto)), 'logrado': logrado,
                'monto': monto}

    def _impulso_complementos_carrito(self, website, limite=4):
        """Qué ofrecer en el carrito: primero los accesorios que la dueña marcó, después los que otros compraron junto
        con lo que ya hay. ``(productos, rótulo)``; nunca algo que ya está en el carrito."""
        self.ensure_one()
        en_carrito = self.website_order_line.product_id.product_tmpl_id
        Plantilla = self.env['product.template']
        accesorios = Plantilla
        for plantilla in en_carrito:
            accesorios |= plantilla._impulso_complementos(website, limite)
        accesorios -= en_carrito
        if accesorios:
            return accesorios[:limite], 'accesorio'
        juntos = Plantilla
        for plantilla in en_carrito:
            juntos |= plantilla._impulso_tambien_compraron(website, limite)
        juntos -= en_carrito
        return juntos[:limite], 'tambien'
