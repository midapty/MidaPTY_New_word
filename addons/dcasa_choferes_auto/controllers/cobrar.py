"""Cobrar desde el panel del chofer (``/choferes``): el efectivo con un botón, y Yappy o tarjeta con la página de cobro
que ya existía (``dcasa_cobro_entrega``).

Misma puerta que el resto del panel (celular y PIN, CSRF, tope por IP). El monto lo calcula el servidor; la petición
solo dice cuál vio el chofer en su pantalla, para no anotar un monto distinto del que cobró.
"""

from odoo import http
from odoo.addons.dcasa_choferes.controllers.main import (
    MAX_CUERPO,
    RAIZ,
    MisEntregas,
    _a,
    _aviso,
    _limite,
    _no_hay,
    _tope,
)
from odoo.exceptions import UserError


class MisEntregasCobrar(MisEntregas):
    @http.route()
    def entrega(self, codigo, **parametros):
        """La página del pedido pone la misma cookie firmada que el enlace del repartidor: con ella, la página de cobro
        sabe qué chofer es (dura 12 horas y solo sirve para los pedidos que él lleva)."""
        respuesta = super().entrega(codigo, **parametros)
        chofer, salida = self._con_sesion()
        if salida or respuesta.status_code != 200:
            return respuesta
        pedido = self._pedido(codigo, chofer, mio=True)
        if pedido and pedido.estado == 'tomada' and pedido.order_id.dcasa_contra_entrega and chofer.transportista_id:
            cookie = chofer.transportista_id._cookie_para_cobrar()
            if cookie:
                nombre, valor, opciones = cookie
                respuesta.set_cookie(nombre, valor, **opciones)
        return respuesta

    @http.route(RAIZ + '/entrega/<string:codigo>/efectivo', type='http', auth='public', methods=['POST'],
                max_content_length=MAX_CUERPO)
    def efectivo(self, codigo, visto='', **_parametros):
        """«Sí, lo recibí en efectivo»: queda en el libro del efectivo a nombre del chofer. Dos toques no lo repiten."""
        chofer, salida = self._con_sesion()
        if salida:
            return salida
        if _limite():
            return _tope(chofer)
        entrega = self._pedido(codigo, chofer, mio=True)
        if not entrega or entrega.estado != 'tomada':
            return _no_hay(chofer)
        try:
            monto = entrega._anotar_efectivo_del_viaje(entrega, chofer, visto if isinstance(visto, str) else '')
        except UserError as error:
            _aviso(error.args[0], 'error')
            return _a(RAIZ + '/entrega/' + entrega.codigo)
        if monto:
            _aviso(f'Anotado: recibiste {entrega.order_id._dcasa_monto_txt(monto)} en efectivo. Ya puedes marcar '
                   '«Entregado».', 'ok')
        else:
            _aviso('Este pedido ya estaba cobrado: no se anotó nada de nuevo.', 'info')
        return _a(RAIZ + '/entrega/' + entrega.codigo)
