"""Garantía, cambios y términos: fuera el «PENDIENTE» que se imprimía en cada factura y cotización (2026-12-12).

Una base ya instalada trae «PENDIENTE: garantía de la tienda.» (y los otros dos) en la empresa. Aquí se vacían, pero
SOLO donde el texto sigue siendo exactamente ese: lo que la dueña escribió no se toca. Es seguro de repetir.
"""
import logging

from odoo import SUPERUSER_ID, api
from odoo.addons.dcasa_invoice.models.res_company import TEXTOS_PENDIENTE_ANTERIOR

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    for empresa in env['res.company'].search([]):
        cambios = {campo: False for campo, viejo in TEXTOS_PENDIENTE_ANTERIOR.items() if empresa[campo] == viejo}
        if cambios:
            empresa.write(cambios)
            _logger.info('Empresa %s: se vació el PENDIENTE de %s.', empresa.id, ', '.join(cambios))
