"""El chat de la tienda web da el envío con las tarifas por provincia, igual que el carrito (2026-12-31): antes, sin
la calculadora de lugares aprobada, mandaba a una vendedora aunque el carrito ya dijera $0.00."""
from odoo.addons.dcasa_conversaciones.controllers.juan import ORIGEN_TIENDA
from odoo.addons.dcasa_ubicacion.controllers.juan import JuanAPIUbicacion
from odoo.addons.dcasa_ubicacion.motor import geo

MAX_PRODUCTOS = 20
MAX_CANTIDAD = 999


def _entero(valor, maximo):
    return isinstance(valor, int) and not isinstance(valor, bool) and 0 < valor <= maximo


class JuanAPIZonas(JuanAPIUbicacion):

    @staticmethod
    def _contexto_de_herramienta(entorno, cuerpo, nombre):
        """``productos`` (``[{producto_id, cantidad}]``): lo que lleva el carrito del visitante, o el producto que mira.
        Es dato de la página: solo sirve para la cuenta del envío. Lo que venga mal se ignora."""
        contexto = JuanAPIUbicacion._contexto_de_herramienta(entorno, cuerpo, nombre)
        if cuerpo.get('origen') != ORIGEN_TIENDA or nombre != 'cotizar_envio':
            return contexto
        productos = cuerpo.get('productos')
        cantidades = {}
        for linea in productos[:MAX_PRODUCTOS] if isinstance(productos, list) else []:
            if isinstance(linea, dict) and _entero(linea.get('producto_id'), 2 ** 31 - 1) \
                    and _entero(linea.get('cantidad'), MAX_CANTIDAD):
                cantidades[linea['producto_id']] = cantidades.get(linea['producto_id'], 0) + linea['cantidad']
        return dict(contexto, dcasa_zona_carrito=list(cantidades.items()))

    @staticmethod
    def _ubicacion_a_lugar(entorno, argumentos, contexto):
        """«Usar mi ubicación»: la provincia, el distrito y el corregimiento del punto dan la tarifa. Donde no hay, lo
        de siempre. Las coordenadas no siguen de aquí."""
        punto = geo.punto(argumentos.get('lat'), argumentos.get('lon'))
        zona = entorno['dcasa.ubicacion'].sudo()._zona(*punto) if punto else None
        del punto
        directo = zona and zona['provincia'] and entorno['brian.herramientas'].with_context(
            **contexto)._j_envio_al_punto(zona)
        if directo:
            return {}, directo
        return JuanAPIUbicacion._ubicacion_a_lugar(entorno, argumentos, contexto)
