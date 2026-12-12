"""El código de socio pasa de «DCA…» (inicial de D'Casa) a «MPA…» (MidaPTY): se conservan los 6 símbolos.

Solo cambia el prefijo (``reglas.PREFIJO_CODIGO``, única fuente). El UNIQUE no se toca: cambiar el prefijo en todos por
igual no repite ninguno. Seguro de repetir: solo toca los que todavía empiezan por «DCA».
"""
import logging

from odoo.addons.dcasa_socios.models.reglas import PREFIJO_CODIGO

_logger = logging.getLogger(__name__)
PREFIJO_VIEJO = 'DCA'


def migrate(cr, version):
    cr.execute("SELECT 1 FROM information_schema.columns "
               "WHERE table_name = 'res_partner' AND column_name = 'dcasa_socio_codigo'")
    if not cr.fetchone():
        return
    cr.execute(
        'UPDATE res_partner SET dcasa_socio_codigo = %s || substr(dcasa_socio_codigo, %s) '
        'WHERE dcasa_socio_codigo LIKE %s',
        [PREFIJO_CODIGO, len(PREFIJO_VIEJO) + 1, PREFIJO_VIEJO + '%'])
    _logger.info('Código de socio: %s contactos pasaron de «%s» a «%s».', cr.rowcount, PREFIJO_VIEJO, PREFIJO_CODIGO)
