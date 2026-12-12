"""El código público pasa de «DC-XXXXXX» (inicial de D'Casa) a «MP-XXXXXX» (MidaPTY): se conservan los 6 símbolos.

Va ANTES de que Odoo cargue el modelo: se suelta el CHECK de la forma (con el prefijo viejo no deja escribir «MP-»),
se renombran los códigos con SQL y se vuelve a crear el CHECK con el patrón de ``codigo_publico.PATRON_SQL`` (la única
fuente del prefijo). El UNIQUE no se toca: cambiar el prefijo en todos por igual no puede producir repetidos.
Es seguro de repetir: solo toca los que todavía empiezan por «DC-».
"""
import logging

from odoo.addons.dcasa_base.models.codigo_publico import PATRON_SQL, PREFIJO

_logger = logging.getLogger(__name__)
PREFIJO_VIEJO = 'DC-'
CHECK = 'product_template_dcasa_codigo_publico_forma'


def migrate(cr, version):
    cr.execute("SELECT 1 FROM information_schema.columns "
               "WHERE table_name = 'product_template' AND column_name = 'dcasa_codigo_publico'")
    if not cr.fetchone():
        return
    cr.execute(f'ALTER TABLE product_template DROP CONSTRAINT IF EXISTS {CHECK}')
    cr.execute(
        'UPDATE product_template SET dcasa_codigo_publico = %s || substr(dcasa_codigo_publico, %s) '
        'WHERE dcasa_codigo_publico LIKE %s',
        [PREFIJO, len(PREFIJO_VIEJO) + 1, PREFIJO_VIEJO + '%'])
    _logger.info('Código público: %s productos pasaron de «%s» a «%s».', cr.rowcount, PREFIJO_VIEJO, PREFIJO)
    cr.execute(
        f'ALTER TABLE product_template ADD CONSTRAINT {CHECK} '
        "CHECK (dcasa_codigo_publico IS NULL OR dcasa_codigo_publico ~ %s)", [PATRON_SQL])
