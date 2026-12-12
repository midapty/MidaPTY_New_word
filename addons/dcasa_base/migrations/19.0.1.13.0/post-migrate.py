"""La marca de MidaPTY en las empresas que ya existen (colores de los documentos y logo).

``data/res_company_data.xml`` es ``noupdate``: en una base creada antes, los colores de las facturas, los correos y los
reportes siguen en los grises provisionales y el logo en la «T» de marcador. Aquí pasan, una sola vez, a la marca
aprobada: azul marino ``#0F1E3D`` y dorado ``#C9A227``, y el logo completo (``static/img/logo.png``).

Lo que la empresa sí eligió se respeta:

* un color solo se cambia si está vacío o es uno de los grises provisionales de antes (``#262626``, ``#D4D4D4``);
* el logo solo se cambia si falta, es el marcador de antes (el mismo archivo, o una imagen cuadrada de 512 × 512, que
  era la forma del marcador y no la de un logo con letras) o ya es el nuevo.

El nombre de la empresa NO se toca aquí (lo cambia otro paquete, desde la configuración). Es seguro de repetir.
"""
import base64
import io
import logging

from odoo import SUPERUSER_ID, api
from odoo.tools.misc import file_open

_logger = logging.getLogger(__name__)

COLORES = {   # campo: (grises provisionales de antes, color de la marca)
    'primary_color': ({'#262626'}, '#0F1E3D'),
    'secondary_color': ({'#D4D4D4'}, '#C9A227'),
}


def es_el_marcador(imagen):
    """¿Es el marcador provisional (la «T» en círculo, 512 × 512)? Sin logo propio, nada que respetar."""
    if not imagen:
        return True
    try:
        from PIL import Image
        with Image.open(io.BytesIO(base64.b64decode(imagen))) as foto:
            return foto.size == (512, 512)
    except Exception:   # noqa: BLE001 — una imagen que no se lee no es un logo que cuidar
        return True


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    with file_open('dcasa_base/static/img/logo.png', 'rb') as archivo:
        logo = base64.b64encode(archivo.read())
    for empresa in env['res.company'].with_context(active_test=False).search([]):
        cambios = {}
        for campo, (provisionales, nuevo) in COLORES.items():
            actual = (empresa[campo] or '').strip().upper()
            if not actual or actual in provisionales:
                cambios[campo] = nuevo
        if es_el_marcador(empresa.logo):
            cambios['logo'] = logo
        if cambios:
            empresa.write(cambios)
            _logger.info('Marca de MidaPTY en la empresa %s: %s.', empresa.id, ', '.join(sorted(cambios)))
