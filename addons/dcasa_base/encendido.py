"""Lo que ya está construido y listo sale ENCENDIDO (pedido del dueño, 2026-12-31: «prefiero mil veces apagarlo yo a
tener que ir a encender una función que creí que ya funcionaba»).

Lo llama el arranque (``docker/entrypoint.sh``, paso «2c5») cuando el negocio lo pide con
``DCASA_ENCENDER_LO_LISTO=1`` en ``docker/negocio.env``. Reglas:

* **Cada pieza se enciende UNA sola vez.** Lo ya hecho se anota en ``dcasa_base.encendido_hecho``: si después Gerencia
  apaga una pieza en su pantalla, ni un arranque ni una actualización la vuelven a encender.
* **Solo entra a la lista lo que no necesita una clave, una cifra ni un texto del dueño**, y no espera al abogado ni
  a la contadora. Lo demás (y por qué) está en ``docs/ENCENDIDO.md``.
* Una pieza cuyo módulo no está instalado no se anota: se intenta en el próximo arranque.
* Nada falla el arranque: cada pieza va en su ``savepoint`` y, si una revienta, se salta y se dice.

Para sumar una pieza nueva: una línea en ``PIEZAS`` con una clave que no exista. Las claves no se cambian ni se reusan.
"""
import json
import logging

_logger = logging.getLogger(__name__)

PARAMETRO_HECHO = 'dcasa_base.encendido_hecho'

# (clave, dónde, campo o parámetro, cómo se llama en su pantalla)
#   «impulso»: Sitio web › Configuración › Tienda de impulso (``dcasa.impulso`` del sitio).
#   «sitio»: el sitio web. «empresa»: la empresa del sitio. «juan»: Ajustes de Juan. «zona»: Ajustes del Seguimiento de
#   ventas. «parametro»: un parámetro del sistema que se lee como sí/no.
PIEZAS = (
    ('tienda_impulso', 'impulso', 'activo', 'Tienda de impulso encendida'),
    # Las que ya encendió una vez la migración 19.0.1.1.0 de ``dcasa_ficha_venta`` (2026-12-23) en la tienda que ya
    # existía: aquí están para que una base nueva nazca igual. Donde ya estaban, solo se anotan.
    ('portada', 'impulso', 'usar_portada', 'Portada de impulso'),
    ('chips', 'impulso', 'usar_chips', 'Categorías con íconos'),
    ('nuevos', 'impulso', 'usar_nuevos', 'Nuevos'),
    ('mas_vendidos', 'impulso', 'usar_mas_vendidos', 'Lo más vendido'),
    ('tarjetas', 'impulso', 'usar_tarjetas', 'Tarjetas con ahorro y estrellas'),
    ('ficha', 'impulso', 'usar_ficha', 'Ficha: «Te ahorras»'),
    ('volumen', 'impulso', 'usar_volumen', 'Ficha: precios por cantidad'),
    ('compra_rapida', 'impulso', 'usar_compra_rapida', 'Ficha: botón «Compra rápida»'),
    ('barra_movil', 'impulso', 'usar_barra_movil', 'Barra inferior fija en el celular'),
    ('upsell_ficha', 'impulso', 'usar_upsell_ficha', 'Ficha: «Completa tu pedido»'),
    ('vende_rapido', 'impulso', 'usar_vende_rapido', '«Se vende rápido» (con ventas reales)'),
    ('carrito_lateral', 'impulso', 'usar_carrito_lateral', 'Carrito al lado'),
    ('upsell_carrito', 'impulso', 'usar_upsell_carrito', 'Carrito: «Completa tu pedido»'),
    ('resumen_carrito', 'impulso', 'usar_resumen_carrito', 'Carrito: ahorro total y resumen'),
    ('recordatorio', 'impulso', 'usar_recordatorio', 'Recordatorio de carrito en la página'),
    ('popup_salida', 'impulso', 'usar_popup_salida', 'Aviso al salir (computadora)'),
    ('postcompra', 'impulso', 'usar_postcompra', 'Oferta de un clic tras la compra'),
    ('mi_cuenta', 'impulso', 'usar_mi_cuenta', 'Mi cuenta: ofertas y puntos'),
    ('paga_al_recibir', 'impulso', 'usar_paga_al_recibir', '«Paga al recibir» junto al botón'),
    ('resena_foto', 'impulso', 'usar_resena_foto', 'Opiniones con foto'),
    # Las nuevas del 2026-12-31.
    ('pago_una_pagina', 'impulso', 'usar_pago_una_pagina', 'Pago en una sola página'),
    ('envio_carrito', 'impulso', 'usar_envio_carrito', 'Envío a la vista desde el carrito'),
    ('opiniones_pago', 'impulso', 'usar_opiniones_pago', 'Opiniones al pagar'),
    ('insignias', 'impulso', 'usar_insignias', 'Insignias: Oferta, Nuevo, Más vendido'),
    ('combos', 'impulso', 'usar_combos', 'Combos en la portada'),
    ('guia_tallas', 'impulso', 'usar_guia_tallas', 'Guía de tallas'),
    ('seo_disponibilidad', 'sitio', 'dcasa_seo_disponibilidad', 'Decirle a Google si hay existencias'),
    ('hora_corte_antes', 'sitio', 'dcasa_hora_corte_avisar_antes',
     'Aviso de la hora de corte también antes de la hora'),
    ('qr_documentos', 'empresa', 'dcasa_mostrar_qr_documentos', 'Código QR en la factura y la cotización'),
    ('entrega_facil', 'empresa', 'dcasa_entrega_facil', 'Nota de entrega fácil de leer'),
    ('busqueda_semantica', 'juan', 'busqueda_semantica', 'Juan busca en el conocimiento por significado'),
    ('enlace_pago_vendedoras', 'zona', 'enlace_pago_vendedoras', 'Enlace de pago para las vendedoras'),
    ('cliente_completa_datos', 'zona', 'cliente_completa_datos', 'El cliente puede completar sus datos'),
    ('caja_conversaciones', 'zona', 'caja_conversaciones', '«Mandar a Caja» y «Mandar al chofer» en Conversaciones'),
    ('cobro_entrega', 'parametro', 'dcasa_cobro_entrega.activo', 'El chofer cobra con Yappy o tarjeta en la puerta'),
)
# El módulo que tiene que estar instalado para que un parámetro signifique algo.
MODULO_DEL_PARAMETRO = {'dcasa_cobro_entrega.activo': 'dcasa_cobro_entrega'}
SI = ('1', 'true', 'yes', 'si', 'sí')


def _hechas(env):
    try:
        hechas = json.loads(env['ir.config_parameter'].sudo().get_param(PARAMETRO_HECHO) or '[]')
    except ValueError:
        hechas = []
    return [clave for clave in hechas if isinstance(clave, str)] if isinstance(hechas, list) else []


def _registro(env, donde):
    """El registro donde vive el interruptor, o ``None`` si su módulo no está instalado."""
    if 'website' not in env:
        return None
    sitio = env['website'].sudo().search([], limit=1)
    if donde == 'sitio':
        return sitio or None
    if donde == 'empresa':
        return (sitio.company_id or env.company).sudo()
    if donde == 'impulso':
        if 'dcasa.impulso' not in env or not sitio:
            return None
        Ajuste = env['dcasa.impulso'].sudo()
        return Ajuste.search([('website_id', '=', sitio.id)], limit=1) or Ajuste.create({'website_id': sitio.id})
    modelo = {'juan': 'dcasa.juan.ajustes', 'zona': 'dcasa.za.ajustes'}[donde]
    return env[modelo].sudo().obtener() if modelo in env else None


def _encender(env, donde, campo):
    """``True`` si la encendió, ``False`` si ya estaba y ``None`` si todavía no se puede (falta su módulo)."""
    if donde == 'parametro':
        modulo = env['ir.module.module'].sudo().search(
            [('name', '=', MODULO_DEL_PARAMETRO[campo]), ('state', '=', 'installed')], limit=1)
        if not modulo:
            return None
        Parametro = env['ir.config_parameter'].sudo()
        if str(Parametro.get_param(campo) or '').strip().lower() in SI:
            return False
        Parametro.set_param(campo, 'True')
        return True
    registro = _registro(env, donde)
    if registro is None or campo not in registro._fields:
        return None
    if registro[campo]:
        return False
    registro.write({campo: True})
    return True


def encender_lo_listo(env):
    """Enciende lo que falte de ``PIEZAS`` y lo anota. Devuelve ``{'encendidas', 'ya_estaban', 'esperan', 'fallaron'}``
    con los nombres de pantalla, para el registro del arranque. Seguro de repetir."""
    hechas = _hechas(env)
    resultado = {'encendidas': [], 'ya_estaban': [], 'esperan': [], 'fallaron': []}
    for clave, donde, campo, nombre in PIEZAS:
        if clave in hechas:
            continue
        try:
            with env.cr.savepoint():
                encendida = _encender(env, donde, campo)
        except Exception:  # noqa: BLE001 - una pieza que falla no puede dejar la tienda sin arrancar
            _logger.exception('No se pudo encender «%s»: se enciende en su pantalla.', nombre)
            resultado['fallaron'].append(nombre)
            continue
        if encendida is None:
            resultado['esperan'].append(nombre)
            continue
        hechas.append(clave)
        resultado['encendidas' if encendida else 'ya_estaban'].append(nombre)
    env['ir.config_parameter'].sudo().set_param(PARAMETRO_HECHO, json.dumps(hechas))
    if resultado['encendidas'] and 'dcasa.tienda.pendiente' in env:
        # Varias piezas cambian páginas que el borde tiene guardadas: se rehacen.
        env['dcasa.tienda.pendiente']._dcasa_marcar([0], 'piezas encendidas')
    return resultado


def piezas_pendientes(env):
    """¿Queda alguna pieza de la lista sin anotar? Lo pregunta el arranque antes de abrir una sesión de Odoo."""
    hechas = set(_hechas(env))
    return [clave for clave, _donde, _campo, _nombre in PIEZAS if clave not in hechas]
