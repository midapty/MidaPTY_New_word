"""«A dónde no vamos» nace con lo que pidió el dueño: las islas y Darién (2026-12-31)."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if version:
        api.Environment(cr, SUPERUSER_ID, {})['dcasa.envio.no.vamos']._poner_los_de_la_tienda()
