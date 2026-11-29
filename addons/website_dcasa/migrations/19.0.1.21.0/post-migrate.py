"""Pago contra entrega en bases que ya tenían el módulo (staging).

El proveedor «Pago contra entrega» se crea una sola vez al instalar (``_dcasa_configurar_tienda``): una actualización
con ``-u`` no lo vuelve a escribir. Aquí se crea (o se pone al día su método de pago y su mensaje) sin tocar lo que
Gerencia haya decidido de los demás pagos: el contra entrega nace encendido y publicado y, si ya existía, se deja como
está. El tope de monto queda vacío (sin tope: lo decide Tommalo). Se puede repetir.
"""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['website']._dcasa_pagos()
