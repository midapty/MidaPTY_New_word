"""Enciende las promociones que el dueño pidió el 2026-12-26: paquetes, oferta del día, premio por pagar antes y
producto extra. Nos dejó escoger los productos: los de más ganancia, con existencias confirmadas por el proveedor.

Corre una sola vez. Una pieza que alguien ya encendió o ya llenó a mano no se toca, y sin la Tienda de impulso encendida
no hace nada. Cada producto se reconoce por el código de una de sus variantes; el que no exista o no esté publicado se
salta. Es un «end»: corre con todos los módulos cargados, porque los paquetes los trae ``dcasa_ficha_venta``, del que
este módulo no depende. Todo se cambia después en Sitio web › Configuración › Tienda de impulso.
"""
import logging

from odoo import SUPERUSER_ID, Command, api

_logger = logging.getLogger(__name__)

AHORRO_2, AHORRO_3 = 3, 6
PCT_OFERTA_DIARIA = 10
PCT_PAGO_ADELANTADO = 5
# Un código que termina en «-» es el principio del código de sus tallas y colores.
PAQUETES = ('DRP-10913-', 'DRP-8716-', 'DRP-6310-', 'DRP-10934-', 'DRP-11014-', 'DRP-7642-', 'DRP-10944-',
            'DRP-11114-', 'DRP-11113-', 'DRP-10134-')
# Una por día, siete días: ninguno está en los paquetes, para que no se sumen dos rebajas.
OFERTA_DIARIA = ('DRP-3360-', 'LABRADA-60', 'CRUZ LISA', 'CC-2', 'DPA-01', 'SH-2024', '19673')
# Lo mismo que dicen los Términos (dcasa_invoice, migración 19.0.2.9.0), en una frase junto al total.
GARANTIA = 'Garantía de 30 días contra defectos de fábrica y 7 días para cambios. Mira las condiciones en Términos.'
# Los dos sin talla ni color, para sumarlos con un toque.
EXTRA_PAGO = ('14109', '974903324515')


def _productos(env, codigos):
    productos = env['product.template']
    for codigo in codigos:
        operador, valor = ('=like', f'{codigo}%') if codigo.endswith('-') else ('=', codigo)
        productos |= env['product.product'].search([('default_code', operador, valor)]).product_tmpl_id.filtered(
            lambda p: p.is_published and p.sale_ok)
    return productos


def migrate(cr, version):
    # Una promoción que no se pudo encender no puede dejar la tienda sin arrancar.
    try:
        with cr.savepoint():
            encender(api.Environment(cr, SUPERUSER_ID, {}))
    except Exception:  # noqa: BLE001
        _logger.exception('No se pudieron encender las promociones: se encienden en Tienda de impulso.')


def encender(env):
    sitio = env['website'].search([], limit=1)
    ajuste = env['dcasa.impulso'].search([('website_id', '=', sitio.id)], limit=1)
    if not ajuste.activo:
        return
    valores = {}
    if not ajuste.usar_pago_adelantado:
        valores.update(usar_pago_adelantado=True, pago_adelantado_pct=PCT_PAGO_ADELANTADO)
    if not ajuste.garantia_texto:
        valores['garantia_texto'] = GARANTIA
    extra = _productos(env, EXTRA_PAGO)
    if extra and not (ajuste.usar_extra_pago or ajuste.extra_pago_producto_ids):
        valores.update(usar_extra_pago=True, extra_pago_producto_ids=[Command.set(extra.ids)])
    # Un paquete descuenta en dólares: el producto tiene que valer más que lo que se rebaja.
    paquetes = _productos(env, PAQUETES).filtered(lambda p: p.list_price > AHORRO_3)
    if paquetes and 'usar_paquetes' in ajuste._fields and not (ajuste.usar_paquetes or ajuste.paquete_ids):
        env['dcasa.impulso.promo'].create({
            'impulso_id': ajuste.id, 'tipo': 'paquete', 'alcance': 'productos', 'ahorro_2': AHORRO_2,
            'ahorro_3': AHORRO_3, 'producto_ids': [Command.set(paquetes.ids)]})
        valores['usar_paquetes'] = True
    diaria = _productos(env, OFERTA_DIARIA)
    if diaria and not (ajuste.usar_oferta_diaria or ajuste.oferta_diaria_producto_ids):
        # La rebaja es una regla de tarifa: sin las tarifas de Odoo encendidas no saldría.
        if not env['res.groups']._is_feature_enabled('product.group_product_pricelist'):
            env['res.config.settings'].create({'group_product_pricelist': True}).execute()
        valores.update(usar_oferta_diaria=True, oferta_diaria_pct=PCT_OFERTA_DIARIA, oferta_diaria_cuantas=1,
                       oferta_diaria_producto_ids=[Command.set(diaria.ids)])
    if valores:
        ajuste.write(valores)
