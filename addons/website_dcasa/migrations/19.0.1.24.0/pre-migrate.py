"""El producto «Entrega» de la tienda: su referencia «DCASA-ENTREGA» pasa a «MPA-ENTREGA». Seguro de repetir."""
import logging

_logger = logging.getLogger(__name__)
CAMBIOS = (('DCASA-ENTREGA', 'MID-ENTREGA'),)


def migrate(cr, version):
    for viejo, nuevo in CAMBIOS:
        cr.execute('UPDATE product_product SET default_code = %s WHERE default_code = %s', [nuevo, viejo])
        _logger.info('Referencia interna «%s» → «%s»: %s productos.', viejo, nuevo, cr.rowcount)
