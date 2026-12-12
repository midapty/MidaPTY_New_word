"""La marca de MidaPTY en los sitios que ya existen: logo y favicon.

``data/website_data.xml`` es ``noupdate``: en una base creada antes, el sitio sigue con la «T» de marcador como logo y
favicon. Aquí pasan, una sola vez, al logo completo de MidaPTY y a su favicon (el monograma). Lo que el sitio sí tenga
propio se respeta: solo se cambia lo que falta o es el marcador de antes (una imagen cuadrada de 512 × 512, o el
favicon que ya es el nuevo). El nombre del sitio NO se toca aquí. Es seguro de repetir.
"""
import base64
import io
import logging

from odoo import SUPERUSER_ID, api
from odoo.tools.misc import file_open

_logger = logging.getLogger(__name__)


def _cuadrada_de_512(imagen):
    if not imagen:
        return True
    try:
        from PIL import Image
        with Image.open(io.BytesIO(base64.b64decode(imagen))) as foto:
            return foto.size == (512, 512)
    except Exception:   # noqa: BLE001
        return True


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    with file_open('dcasa_base/static/img/logo.png', 'rb') as archivo:
        logo = base64.b64encode(archivo.read())
    with file_open('website_dcasa/static/src/img/favicon.png', 'rb') as archivo:
        favicon = base64.b64encode(archivo.read())
    for sitio in env['website'].with_context(active_test=False).search([]):
        cambios = {}
        if _cuadrada_de_512(sitio.logo):
            cambios['logo'] = logo
        # El favicon lo guarda Odoo como .ico (del tamaño que sea): solo se pisa si falta o era el marcador.
        if not sitio.favicon or _cuadrada_de_512(sitio.favicon) or _es_marcador_ico(sitio.favicon):
            cambios['favicon'] = favicon
        if cambios:
            sitio.write(cambios)
            _logger.info('Marca de MidaPTY en el sitio %s: %s.', sitio.id, ', '.join(sorted(cambios)))


def _es_marcador_ico(imagen):
    """El favicon de antes (la «T» gris): sin colores de la marca. Un .ico propio de la dueña tendría los suyos, pero
    no se puede saber de qué es: se pisa solo si es gris puro (sin tono), que es lo único que tenía el marcador."""
    try:
        from PIL import Image
        with Image.open(io.BytesIO(base64.b64decode(imagen))) as foto:
            colores = foto.convert('RGBA').getcolors(maxcolors=100000) or []
        visibles = [color for cantidad, color in colores if color[3] > 24]
        return bool(visibles) and all(max(color[:3]) - min(color[:3]) < 8 for color in visibles)
    except Exception:   # noqa: BLE001
        return False
