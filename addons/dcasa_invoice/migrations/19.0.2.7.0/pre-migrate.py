"""La referencia interna del flete deja de llevar el nombre del molde: «DCASA-FLETE» pasa a «MPA-FLETE» (sale impresa en la factura).
Seguro de repetir. El registro del producto es noupdate: sin esta migración las bases viejas conservarían el nombre viejo."""
import logging

_logger = logging.getLogger(__name__)
CAMBIOS = (('DCASA-FLETE', 'MID-FLETE'),)


def migrate(cr, version):
    for viejo, nuevo in CAMBIOS:
        cr.execute('UPDATE product_product SET default_code = %s WHERE default_code = %s', [nuevo, viejo])
        _logger.info('Referencia interna «%s» → «%s»: %s productos.', viejo, nuevo, cr.rowcount)
