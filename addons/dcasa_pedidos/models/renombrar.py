"""Los nombres de la lista y del menú «Pedidos» en TODOS los idiomas instalados.

Odoo trae «Órdenes» (menú) y «Pedidos de venta» (acción) con su traducción. Al cambiar el nombre desde un archivo XML solo
cambia el texto base: la traducción vieja se queda y en español se seguiría viendo «Órdenes». Por eso, además del XML,
se escribe el nombre en cada idioma instalado (los nombres de esta tienda ya están en español).
"""
from odoo import api, models

NOMBRES = {
    'sale.menu_sale_order': 'Pedidos',
    'sale.sale_order_menu': 'Cotizaciones y más',
    'sale.action_orders': 'Pedidos',
}


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    @api.model
    def _dcasa_renombrar_pantallas(self):
        """Pone los nombres de ``NOMBRES`` en todos los idiomas instalados (se puede repetir sin efecto)."""
        idiomas = [codigo for codigo, _nombre in self.env['res.lang'].get_installed()]
        for xmlid, nombre in NOMBRES.items():
            registro = self.env.ref(xmlid, raise_if_not_found=False)
            if not registro:
                continue
            for idioma in idiomas:
                registro.with_context(lang=idioma).write({'name': nombre})
        return True
