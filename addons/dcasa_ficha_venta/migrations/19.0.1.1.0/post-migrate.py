"""Enciende la Tienda de impulso con las piezas que no necesitan una cifra del dueño (lo pidió el 2026-12-23).

Corre una sola vez, en una tienda que ya tenía el módulo; una instalación nueva sigue naciendo apagada. Si alguien ya la
encendió a mano, no toca nada. Lo que no está en la lista queda apagado aunque ya tuviera un monto o una regla escrita
(envío gratis, promos, oferta del día, paquetes): al encender el interruptor general no puede despertarse solo.
"""
from odoo import SUPERUSER_ID, api

ENCENDER = (
    'portada', 'chips', 'nuevos', 'mas_vendidos',
    'tarjetas', 'ficha', 'volumen', 'compra_rapida', 'barra_movil', 'upsell_ficha', 'vende_rapido',
    'carrito_lateral', 'upsell_carrito', 'resumen_carrito', 'recordatorio', 'popup_salida', 'postcompra',
    'mi_cuenta', 'paga_al_recibir', 'resena_foto',
)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    Ajuste = env['dcasa.impulso']
    sitio = env['website'].search([], limit=1)
    ajuste = Ajuste.search([('website_id', '=', sitio.id)], limit=1)
    if not sitio or ajuste.activo:
        return
    valores = {campo: False for campo in Ajuste._fields if campo.startswith('usar_')}
    valores.update({f'usar_{pieza}': True for pieza in ENCENDER}, mostrar_progreso=False, activo=True)
    if ajuste:
        ajuste.write(valores)
    else:
        Ajuste.create({'website_id': sitio.id, **valores})
