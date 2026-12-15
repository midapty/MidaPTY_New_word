"""La marca de campaña pasa de «DCN-0007» (inicial de D'Casa) a «MPN-0007» (MidaPTY): se conservan los dígitos.

Odoo guarda ese texto como nombre de la campaña UTM (``utm.campaign``) cuando alguien entra por el enlace del correo, y
Camila busca los pedidos por ese nombre (``reglas.marca``, única fuente del prefijo): se renombran los que ya existen.
Seguro de repetir: solo toca los que todavía empiezan por «DCN-».
"""
import logging

from odoo.addons.dcasa_camila.models.reglas import PREFIJO_MARCA

_logger = logging.getLogger(__name__)
PREFIJO_VIEJO = 'DCN-'


def migrate(cr, version):
    cr.execute("SELECT data_type FROM information_schema.columns WHERE table_name = 'utm_campaign' AND column_name = "
               "'name'")
    columna = cr.fetchone()
    if not columna or columna[0] == 'jsonb':
        return
    cr.execute(
        'UPDATE utm_campaign SET name = %s || substr(name, %s) WHERE name LIKE %s',
        [PREFIJO_MARCA + '-', len(PREFIJO_VIEJO) + 1, PREFIJO_VIEJO + '%'])
    _logger.info('Marca de campaña: %s campañas UTM pasaron de «%s» a '
                 '«%s-».', cr.rowcount, PREFIJO_VIEJO, PREFIJO_MARCA)
