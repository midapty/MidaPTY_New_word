"""El plazo de entrega y los «días hábiles para despachar» del abono son UNA sola fuente.

``website_dcasa`` dice el plazo de la entrega a domicilio con el texto que la dueña escribe en Ajustes › Sitio web ›
«Plazo
de entrega a domicilio» (``website.dcasa_plazo_entrega``). Este módulo ya tenía su propio ajuste de «Días hábiles para
despachar» (``dcasa_abono_precio.dias_de_despacho``). Para no decir dos veces lo mismo (ni dos cosas distintas):

* si la dueña escribió el texto del sitio, ese gana;
* si no, y puso un número de días, se dice «Tu pedido se despacha en N días hábiles.» (la frase de
  ``frase_de_despacho``);
* si no hay ni texto ni número, no se dice nada: el sistema nunca inventa un día.

La frase sale en los mismos lugares que el plazo de ``website_dcasa`` (entrega, pago, confirmación, correo y Mi cuenta,
solo con entrega a domicilio) y, además, en el resumen del carrito cuando se ofrece el abono. En el pago y la
confirmación el abono no la repite si el recuadro del plazo ya la dice (ver ``tienda_templates.xml``).
"""
from odoo import models

from .ajustes import frase_de_despacho


class Website(models.Model):
    _inherit = 'website'

    def _dcasa_plazo_texto_de_respaldo(self):
        """Sin texto escrito en el sitio, la frase de los días hábiles de despacho (vacía si no hay número)."""
        return frase_de_despacho(self.env) or super()._dcasa_plazo_texto_de_respaldo()
