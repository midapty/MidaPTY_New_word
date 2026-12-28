"""«Envío gratis desde $X»: se anuncia solo si se cumple al pagar (models/envio.py)."""
from odoo import models


class Website(models.Model):
    _inherit = 'website'

    def _cierre_umbral_envio(self):
        """El monto desde el que la entrega a domicilio sale gratis, o ``0.0`` si no rige: apagado, sin monto, con el
        envío gratis de todo el sitio (ya es gratis siempre) o con las dos entregas (ahí el envío lleva otra regla)."""
        if not self or not self._impulso_on('envio_gratis') or self.sudo().dcasa_flete_activo \
                or self._dcasa_envio_gratis_activo():
            return 0.0
        return max(self._impulso().envio_gratis_desde, 0.0)

    def _impulso_umbral_envio(self):
        # Con un monto escrito, la barra, el sello y el anuncio salen solo si el pago de verdad lo cumple.
        if self._impulso().envio_gratis_desde > 0 and not self._cierre_umbral_envio():
            return None
        return super()._impulso_umbral_envio()
