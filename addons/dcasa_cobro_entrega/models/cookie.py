"""La cookie firmada del repartidor (lo ÚNICO que deja cobrar desde la página del QR) y el CSRF de cada cobro.

* Se pone al abrir ``/repartidor/<secreto>`` (``dcasa_ubicacion``): ``dcasa_rep = <id>.<vence>.<firma>``, 12 horas,
  ``HttpOnly``, ``Secure`` (con https), ``SameSite=Lax`` (escanear un QR con la cámara es una navegación desde otro
  sitio: con ``Strict`` la cookie no viajaría) y solo para la ruta ``/entrega/``.
* ``firma = HMAC(database.secret, "rep:<id>:<vence>:<sha256(secreto del enlace)[:16]>")``. Atada al secreto del enlace:
  si Caja usa «Crear un enlace nuevo», TODAS las cookies viejas dejan de valer al instante; si el transportista se
  archiva, también. No usa ``request.session``.
* El CSRF de un cobro: ``HMAC(database.secret, "csrf:<cookie>:<secreto del QR>")``. Solo lo conoce quien trae la cookie
  y abrió la página de ESTE pedido; se compara en tiempo constante.
"""
import hashlib
import hmac
import time
from datetime import timedelta

NOMBRE = 'dcasa_rep'
VIGENCIA = timedelta(hours=12)


def _llave(env):
    return (env['ir.config_parameter'].sudo().get_param('database.secret') or '').encode()


def _huella_del_secreto(token):
    return hashlib.sha256((token or '').encode()).hexdigest()[:16]


def _firma(env, transportista_id, vence, token):
    mensaje = f'rep:{transportista_id}:{vence}:{_huella_del_secreto(token)}'.encode()
    return hmac.new(_llave(env), mensaje, hashlib.sha256).hexdigest()


def _ahora_epoch():
    return int(time.time())


def valor_para(transportista):
    """El valor de la cookie de ese transportista (con la vigencia de ahora)."""
    transportista = transportista.sudo()
    vence = _ahora_epoch() + int(VIGENCIA.total_seconds())
    return f'{transportista.id}.{vence}.{_firma(transportista.env, transportista.id, vence, transportista.token)}'


def transportista_de(env, valor):
    """El transportista ACTIVO que firma esa cookie, o un registro vacío (cookie mal hecha, vencida, firmada con un
    secreto que ya cambió, o de un transportista archivado: todas lo mismo)."""
    vacio = env['dcasa.transportista'].sudo().browse()
    if not isinstance(valor, str) or not 10 <= len(valor) <= 200 or not _llave(env):
        return vacio
    partes = valor.split('.')
    if len(partes) != 3 or not partes[0].isdigit() or not partes[1].isdigit() or len(partes[0]) > 12:
        return vacio
    transportista_id, vence, firma = int(partes[0]), int(partes[1]), partes[2]
    if vence < _ahora_epoch():
        return vacio
    transportista = env['dcasa.transportista'].sudo().search(
        [('id', '=', transportista_id), ('active', '=', True)], limit=1)
    if not transportista or not transportista.token:
        return vacio
    esperada = _firma(env, transportista_id, vence, transportista.token)
    return transportista if hmac.compare_digest(esperada, firma) else vacio


def csrf_de(env, valor_de_la_cookie, token_de_entrega):
    """El token CSRF de la página de ese pedido para quien trae esa cookie."""
    mensaje = f'csrf:{valor_de_la_cookie}:{token_de_entrega}'.encode()
    return hmac.new(_llave(env), mensaje, hashlib.sha256).hexdigest()[:40]


def csrf_vale(env, enviado, valor_de_la_cookie, token_de_entrega):
    if not isinstance(enviado, str) or not enviado:
        return False
    return hmac.compare_digest(csrf_de(env, valor_de_la_cookie, token_de_entrega), enviado)
