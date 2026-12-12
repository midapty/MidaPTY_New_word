"""El plazo de la entrega a domicilio en la compra web (models/plazo_entrega.py), en bases que ya tenían el módulo.

* El campo ``dcasa_plazo_entrega`` es nuevo y queda VACÍO: MidaPTY no trae ningún plazo de fábrica (no se promete ni se
  inventa un día que la dueña no haya dicho). Mientras esté vacío, el sitio no dice nada; cuando la dueña escribe la
  frase en Ajustes › Sitio web (o pone «Días hábiles para despachar»), se muestra en la tienda, el correo y Mi cuenta.
* El correo de confirmación del pedido (plantilla de Odoo) recibe el bloque con el plazo (``plazo_en_correo``); el bloque
  no pinta nada mientras no haya texto.

Se puede volver a correr: no agrega el bloque dos veces.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    plantilla = env['website']._dcasa_plazo_en_correo()
    _logger.info('Plazo de entrega: correo de confirmación %s.', 'actualizado' if plantilla else 'sin cambios')
