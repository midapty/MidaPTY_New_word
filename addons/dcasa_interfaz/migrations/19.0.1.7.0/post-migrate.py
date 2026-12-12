"""El acento de fábrica del panel pasa del dorado claro (#F3E3A6) al dorado de la marca (#C9A227).

El panel mezclaba dos dorados (botones en dorado claro y bandas en dorado). Ahora el relleno es el dorado de la marca,
con la letra azul marino encima (6.8 a 1), y el dorado claro queda para brillos. Una empresa que tenía guardado el
dorado claro «de fábrica» pasa al de ahora; un color que sí eligió no se toca. La versión de la marca cambia para que
los navegadores pidan la hoja nueva. Es seguro de repetir.
"""
import logging
import secrets

from odoo.addons.dcasa_interfaz.marca import colores as C

_logger = logging.getLogger(__name__)

DORADO_CLARO_DE_ANTES = '#F3E3A6'


def migrate(cr, version):
    cr.execute("SELECT id FROM res_company WHERE UPPER(dcasa_panel_color_acento) = %s", (DORADO_CLARO_DE_ANTES,))
    for (empresa,) in cr.fetchall():
        cr.execute('UPDATE res_company SET dcasa_panel_color_acento = %s, dcasa_panel_version = %s WHERE id = %s',
                   (C.FABRICA_ACENTO, secrets.token_hex(4), empresa))
        _logger.info('Marca del panel: la empresa %s pasa del dorado claro al dorado de la marca.', empresa)
