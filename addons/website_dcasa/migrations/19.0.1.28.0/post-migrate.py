"""El correo de atención en la empresa, para el pie, los términos y la factura: ``clientes@`` más el dominio de la
tienda, como lo pidió el dueño el 2026-12-26. Solo si la empresa no tiene correo y la tienda ya usa su propio dominio
(nunca el de una tienda de ensayo). Se cambia en Ajustes › Empresas.
"""
from urllib.parse import urlsplit

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    dominio = (urlsplit(env['ir.config_parameter'].get_param('web.base.url') or '').hostname or '').removeprefix('www.')
    empresa = env['website'].search([], limit=1).company_id
    # Un solo punto: «tienda.com» sí; «ensayo.tienda.com», «localhost» o una dirección de números, no.
    if empresa and not (empresa.email or '').strip() and dominio.count('.') == 1:
        empresa.email = f'clientes@{dominio}'
