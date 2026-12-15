"""Las «Condiciones de abono» de otra tienda ya no se instalan (MidaPTY: la política la escribe la dueña con su
abogado).

Una base que quedó con EXACTAMENTE el texto que antes se instalaba solo (sin que nadie lo cambiara) lo pierde: queda
vacío (PENDIENTE) y la tienda no ofrece abono hasta que la dueña escriba el suyo. Si alguien lo cambió aunque sea una
letra, no se toca. Se puede volver a correr.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

# El texto que se instalaba solo hasta 19.0.1.0.1 (sirve únicamente para reconocerlo y vaciarlo).
TEXTO_QUE_SE_INSTALABA = '\n'.join([
    'Deberá presentar la factura original para poder retirar la mercancía abonada.',
    'Los artículos abonados no podrán ser cambiados por ningún otro artículo.',
    'En el caso de no poder retirar su abono en el tiempo estipulado, la mercancía será colocada nuevamente a la '
    'venta y se le penalizará con el 10% del valor total de la factura.',
    'En caso que desista del abono realizado, deberá pagar una penalidad del 10% del monto total de la factura, y de '
    'haber un excedente se devolverá a través de una nota de crédito que deberá usarse en la misma sucursal donde se '
    'realizó el abono y en un periodo de tiempo no mayor a 3 meses.',
    'El atraso en el pago mayor al tiempo de vencimiento generará un recargo sobre el valor de la factura del 15%.',
    'No hay devolución de dinero.',
])


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    vaciadas = 0
    empresas = env['res.company'].with_context(active_test=False).search([('dcasa_abono_condiciones', '!=', False)])
    for empresa in empresas:
        if (empresa.dcasa_abono_condiciones or '').replace('\r\n', '\n').strip() == TEXTO_QUE_SE_INSTALABA:
            empresa.dcasa_abono_condiciones = False
            vaciadas += 1
    _logger.info('Condiciones de abono: se vaciaron %s empresa(s) que tenían el texto de fábrica de otra '
                 'tienda.', vaciadas)
