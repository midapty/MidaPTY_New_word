"""«Quedan 3»: el número real de la talla elegida, en lugar de «Quedan pocas»."""
from odoo import models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _dcasa_disponibilidad_ficha(self, variante=None):
        ficha = super()._dcasa_disponibilidad_ficha(variante)
        if ficha['estado'] != 'pocas':
            return ficha
        website = self.env['website'].get_current_website()
        ajuste = website._impulso()
        if not (website._impulso_on('quedan') and ajuste.inventario_confiable):
            return ficha
        if not variante:
            # Con varias tallas, la suma no le dice nada a quien busca la suya.
            variante = self.product_variant_ids if len(self.product_variant_ids) == 1 else None
        libres = website._impulso_libres(variante) if variante else None
        if libres and 1 <= int(libres) <= ajuste.quedan_hasta:
            ficha['texto'] = self.env._('Queda 1') if int(libres) == 1 else self.env._('Quedan %s', int(libres))
        return ficha
