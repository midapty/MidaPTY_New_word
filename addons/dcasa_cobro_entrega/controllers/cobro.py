"""Las rutas del cobro del chofer, todas bajo ``/entrega/<secreto>/cobro/…`` (el borde ya las trata como «nunca en
caché» y esconde el secreto del registro; ``/entrega/`` está en ``NEVER_CACHE_PREFIXES`` y en ``ENLACE_ENTREGA``).

Quién puede: SOLO quien trae la cookie firmada del repartidor (``models/cookie.py``) y solo para una entrega que ESE
repartidor lleva. Cada ruta pasa por la misma puerta, en este orden y con la MISMA respuesta 404 para todo lo que falle
(no distingue «no existe» de «no es tuyo»): (1) el cobro está encendido, (2) el secreto del QR abre una entrega vigente,
(3) la cookie es de un repartidor activo y su secreto no cambió, (4) la salida de ESE pedido está asignada a ese
repartidor, (5) el cobro (si la ruta lo trae) es de ese pedido y de ese repartidor. Recién entonces se arma algo con
``sudo``.

Los POST son JSON (un formulario de otro sitio no puede mandar JSON con cookies sin CORS, y no damos CORS), de a lo sumo
2 KB, con ``Sec-Fetch-Site: same-origin`` (o, si falta, ``Origin`` de este mismo sitio) y con el token CSRF de la página
(``models/cookie.py``). **El monto nunca viaja en la petición**: lo calcula el servidor del pedido. **Nada marca un pago
aquí**: ``/estado`` solo lee, y la pasarela (aviso firmado de Yappy, consulta a Tilopay o el botón de Caja) es la única
que paga.
"""
import base64
import logging
import secrets
from collections import namedtuple
from urllib.parse import urlencode, urlsplit

import psycopg2

from odoo import Command, http
from odoo.addons.dcasa_base.red import llave_ip
from odoo.addons.dcasa_envios.controllers.choferes import excede
from odoo.addons.dcasa_pago_tilopay.controllers.main import TilopayController
from odoo.addons.dcasa_pago_tilopay.models import tilopay_api as api_tilopay
from odoo.addons.dcasa_pago_yappy.models import yappy_api as api_yappy
from odoo.addons.dcasa_ubicacion.controllers.publico import MAX_CUERPO, _cabeceras, _cuerpo, _demasiado, _json, _limite
from odoo.exceptions import ValidationError
from odoo.http import request
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from ..models import ajustes, cookie
from ..models.cobro import METODOS

_logger = logging.getLogger(__name__)

RUTA = '/entrega/<string:token>/cobro/'
MAX_CELULAR = 40
RITMO_DE_ABRIR = 8        # cobros que abre una conexión por minuto (como RITMO_DE_INICIAR de Yappy)
RITMO_DE_ESTADO = 40      # consultas de estado por minuto (la pantalla pregunta cada 4 s)
NO_ENCONTRADO = {'error': 'No encontrado.'}
CHOQUES_DE_CONCURRENCIA = PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

# La página del cobro lleva SU PROPIA política (distinta de la del mapa). La de tarjeta y la del estado son cerradas: un
# QR (data:), nuestro script y consultas a nosotros. La de Yappy deja entrar al botón de Yappy (docs/YAPPY.md §3.2 y
# lista de anfitriones): no se le da NINGÚN dato del cliente (ni dirección ni teléfono) y su lista exacta se confirma en
# la compra de ensayo con la pestaña «Red».
CSP_COBRO = ("default-src 'none'; script-src 'self' 'nonce-{nonce}'; style-src 'nonce-{nonce}'; style-src-attr "
    "'unsafe-inline'; "
             "font-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; "
             "frame-ancestors 'none'")
_GOOGLE_DEL_BOTON = "https://apis.google.com https://www.google.com https://www.gstatic.com"
_FIREBASE_DE_YAPPY = ("https://identitytoolkit.googleapis.com https://securetoken.googleapis.com "
                      "https://yappy-pa.firebaseapp.com https://yappy-pa-default-rtdb.firebaseio.com "
                      "wss://yappy-pa-default-rtdb.firebaseio.com https://firestore.googleapis.com")
CSP_COBRO_YAPPY = (
    "default-src 'none'; script-src 'self' 'nonce-{nonce}' {cdn} " + _GOOGLE_DEL_BOTON + "; "
    # Con un nonce en style-src el navegador IGNORA 'unsafe-inline' y avisa en la consola. Los estilos en línea del
    # botón
    # de Yappy (atributos style="") van aparte, en style-src-attr; los <style> nuestros llevan el nonce.
    "style-src 'nonce-{nonce}' https://fonts.googleapis.com; style-src-attr 'unsafe-inline'; font-src 'self' "
    "https://fonts.gstatic.com; "
    "img-src 'self' data: {cdn} https://www.gstatic.com; "
    "connect-src 'self' {cdn} {api} " + _FIREBASE_DE_YAPPY + " https://www.google.com; "
    "frame-src https://www.google.com https://yappy-pa.firebaseapp.com; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")

Puerta = namedtuple('Puerta', 'entrega transportista orden galleta')


def _anfitrion(url):
    partes = urlsplit(url)
    return f'{partes.scheme}://{partes.netloc}'


def _ip():
    return llave_ip(request.httprequest.remote_addr or '')


def _no_encontrado(en_json):
    """La misma respuesta para todo lo que falle (no existe / no es tuyo / no hay cookie)."""
    if en_json:
        return _json(NO_ENCONTRADO, 404)
    return request.make_response('No encontrado', status=404, headers=_cabeceras(**{
        'Content-Type': 'text/plain; charset=utf-8'}))


def _puerta(token):
    """Los pasos 1 a 4 de la puerta, o ``None`` (el mismo 404 para todo). Nada de esto escribe."""
    env = request.env
    if not ajustes.activo(env):
        return None
    entrega = env['dcasa.ubicacion.entrega']._del_secreto(token)
    if not entrega:
        return None
    galleta = request.httprequest.cookies.get(cookie.NOMBRE)
    transportista = cookie.transportista_de(env, galleta)
    if not transportista:
        return None
    orden = entrega.order_id.sudo()
    if not orden.dcasa_contra_entrega or orden.state != 'sale':
        return None
    lleva = orden.picking_ids.filtered(
        lambda p: p.picking_type_code == 'outgoing' and p.state != 'cancel' and p.dcasa_transportista_id ==
        transportista)
    if not lleva:
        return None
    return Puerta(entrega, transportista, orden, galleta)


def _cobro_de(puerta, codigo):
    """El cobro con ese código si es de ESTE pedido y de ESTE repartidor; si no, vacío (el código de otro pedido y un
    código inventado dan lo mismo)."""
    if not isinstance(codigo, str) or not 16 <= len(codigo) <= 40:
        return request.env['dcasa.cobro.entrega'].sudo().browse()
    return request.env['dcasa.cobro.entrega'].sudo().search([
        ('codigo', '=', codigo), ('order_id', '=', puerta.orden.id),
        ('transportista_id', '=', puerta.transportista.id)], limit=1)


def _mismo_origen():
    """La petición viene de NUESTRA página: ``Sec-Fetch-Site: same-origin`` o, si el navegador no lo manda, un
    ``Origin`` de este mismo sitio. Sin ninguno de los dos, no."""
    sitio = request.httprequest.headers.get('Sec-Fetch-Site')
    if sitio:
        return sitio == 'same-origin'
    origen = request.httprequest.headers.get('Origin')
    if not origen:
        return False
    propios = {request.httprequest.host}
    base = request.env['ir.config_parameter'].sudo().get_param('web.base.url') or ''
    if base:
        propios.add(urlsplit(base).netloc)
    return urlsplit(origen).netloc in propios


def _exigir_post(puerta):
    """El JSON del POST si pasa JSON + mismo origen + CSRF; si no, una respuesta de error ya armada. Devuelve
    ``(cuerpo, respuesta)``."""
    if (request.httprequest.mimetype or '').lower() != 'application/json':
        return None, _json({'error': 'Petición no válida.'}, 415)
    if not _mismo_origen():
        return None, _json({'error': 'Petición no válida.'}, 403)
    cuerpo = _cuerpo()
    if cuerpo is None:
        return None, _json({'error': 'Petición no válida.'}, 400)
    if not cookie.csrf_vale(request.env, cuerpo.get('csrf'), puerta.galleta, puerta.entrega.token):
        return None, _json({'error': 'La página se venció: recárgala.'}, 403)
    return cuerpo, None


def _pagina(plantilla, valores, csp):
    nonce = secrets.token_urlsafe(16)
    html = request.env['ir.qweb']._render(plantilla, dict(valores, nonce=nonce))
    return request.make_response(html, headers=_cabeceras(**{
        'Content-Type': 'text/html; charset=utf-8', 'Content-Security-Policy': csp.format(nonce=nonce, cdn='', api=''),
        'Permissions-Policy': 'geolocation=(), camera=(), microphone=()'}))


def _pagina_yappy(plantilla, valores, proveedor):
    """La página del botón de Yappy: su CSP deja al CDN del entorno actual (producción o pruebas), nunca a los dos."""
    nonce = secrets.token_urlsafe(16)
    cdn = proveedor._dcasa_yappy_cdn()
    html = request.env['ir.qweb']._render(plantilla, dict(valores, nonce=nonce, script_yappy=cdn))
    csp = CSP_COBRO_YAPPY.format(nonce=nonce, cdn=_anfitrion(cdn), api=api_yappy.host(proveedor._dcasa_yappy_entorno()))
    return request.make_response(html, headers=_cabeceras(**{
        'Content-Type': 'text/html; charset=utf-8', 'Content-Security-Policy': csp,
        'Permissions-Policy': 'geolocation=(), camera=(), microphone=()'}))


def _base_de_la_pagina(puerta):
    env = request.env
    orden = puerta.orden
    return {
        'empresa': puerta.entrega._nombre_de_la_tienda(), 'pedido': orden.name, 'token': puerta.entrega.token,
        'csrf': cookie.csrf_de(env, puerta.galleta, puerta.entrega.token),
        'volver': f'/entrega/{puerta.entrega.token}', 'monto_txt': _monto_txt(orden),
    }


def _monto_txt(orden):
    """Lo que se cobra: SIEMPRE el del servidor (total − ya cobrado), nunca algo que mande el navegador."""
    return orden._dcasa_monto_txt()


def _ruta_del_cobro(puerta, cobro):
    return f'/entrega/{puerta.entrega.token}/cobro/{cobro.codigo}'


class CobroEntrega(http.Controller):

    # --- Las dos pantallas de elegir (no escriben nada: un GET no abre cobros) ---------------------------------------

    def _entrada(self, token, metodo):
        """La puerta para ver la pantalla de elegir ``metodo``: ``(puerta, respuesta)``. Con un cobro abierto de este
        repartidor, lleva a él."""
        if _limite():
            return None, _demasiado(en_json=False)
        puerta = _puerta(token)
        if not puerta:
            return None, _no_encontrado(False)
        abiertos = puerta.orden._dcasa_cobro_abiertos().filtered(lambda c: c.transportista_id == puerta.transportista)
        if abiertos:
            return None, request.redirect(_ruta_del_cobro(puerta, abiertos[0]), code=303, local=True)
        if puerta.orden._dcasa_cobro_motivo(puerta.transportista) \
                or not puerta.orden._dcasa_cobro_metodos().get(metodo):
            return None, request.redirect(f'/entrega/{puerta.entrega.token}', code=303, local=True)
        return puerta, None

    @http.route(RUTA + 'yappy', type='http', auth='public', methods=['GET'], csrf=False, save_session=False)
    def pantalla_yappy(self, token, **_parametros):
        puerta, respuesta = self._entrada(token, 'yappy')
        if respuesta:
            return respuesta
        proveedor = request.env.ref('dcasa_pago_yappy.payment_provider_yappy').sudo()
        valores = dict(_base_de_la_pagina(puerta), modo='yappy',
                       celular=proveedor._dcasa_yappy_celular_sugerido(puerta.orden),
                       nuevo=f'/entrega/{puerta.entrega.token}/cobro/nuevo')
        return _pagina_yappy('dcasa_cobro_entrega.cobro_yappy_pagina', valores, proveedor)

    @http.route(RUTA + 'tarjeta', type='http', auth='public', methods=['GET'], csrf=False, save_session=False)
    def pantalla_tarjeta(self, token, **_parametros):
        puerta, respuesta = self._entrada(token, 'tarjeta')
        if respuesta:
            return respuesta
        valores = dict(_base_de_la_pagina(puerta), modo='tarjeta',
                       nuevo=f'/entrega/{puerta.entrega.token}/cobro/nuevo')
        return _pagina('dcasa_cobro_entrega.cobro_tarjeta_pagina', valores, CSP_COBRO)

    # --- Abrir el cobro ---------------------------------------------------------------------------------------------

    @http.route(RUTA + 'nuevo', type='http', auth='public', methods=['POST'], csrf=False, save_session=False,
                max_content_length=MAX_CUERPO)
    def nuevo(self, token, **_parametros):
        """Abre UN cobro (``metodo``: ``yappy`` o ``tarjeta``). El monto lo calcula el servidor del pedido."""
        if _limite() or excede('cobro-nuevo:' + _ip(), maximo=RITMO_DE_ABRIR):
            return _demasiado()
        puerta = _puerta(token)
        if not puerta:
            return _no_encontrado(True)
        cuerpo, error = _exigir_post(puerta)
        if error:
            return error
        metodo = cuerpo.get('metodo')
        if metodo not in dict(METODOS):
            return _json({'error': 'Petición no válida.'}, 400)
        orden = puerta.orden
        # El candado del pedido (el mismo con que Caja anota efectivo): lo que sigue lo ve todo con la última foto.
        orden._dcasa_cobro_tomar()
        propio = orden._dcasa_cobro_abiertos().filtered(lambda c: c.transportista_id == puerta.transportista)
        if propio:
            return _json({'error': 'Ya hay un cobro abierto.', 'codigo': propio[0].codigo,
                          'url': _ruta_del_cobro(puerta, propio[0])}, 409)
        motivo = orden._dcasa_cobro_motivo(puerta.transportista)
        if motivo:
            return _json({'error': motivo}, 409)
        if not orden._dcasa_cobro_metodos().get(metodo):
            return _json({'error': 'Ese método no está disponible ahora: cobra de otra forma.'}, 409)
        salida = orden._dcasa_cobro_salida_de(puerta.transportista)
        try:
            with request.env.cr.savepoint():
                cobro = self._abrir(orden, salida, puerta.transportista, metodo)
        except ValidationError as error:
            return _json({'error': error.args[0] if error.args else 'No se pudo abrir el cobro.'}, 422)
        except psycopg2.IntegrityError:
            # Otro cobro se abrió justo antes (el índice único: un solo cobro abierto por pedido).
            return _json({'error': 'Ya hay un cobro abierto en este pedido.'}, 409)
        return _json({'ok': True, 'codigo': cobro.codigo, 'url': _ruta_del_cobro(puerta, cobro)})

    def _abrir(self, orden, salida, transportista, metodo):
        """La transacción y el cobro. El monto es SIEMPRE ``_dcasa_por_cobrar()`` del servidor (que, con nada cobrado,
        es el total del pedido: las dos pasarelas solo cobran el pedido completo)."""
        env = request.env
        Tx = env['payment.transaction'].sudo()
        Cobro = env['dcasa.cobro.entrega'].sudo()
        monto = orden._dcasa_por_cobrar()
        if metodo == 'yappy':
            proveedor = env.ref('dcasa_pago_yappy.payment_provider_yappy').sudo()
            metodo_de_pago = env.ref('dcasa_pago_yappy.payment_method_yappy')
            operacion = 'online_direct'
        else:
            proveedor = env.ref('dcasa_pago_tilopay.payment_provider_tilopay').sudo()
            metodo_de_pago = env.ref('dcasa_pago_tilopay.payment_method_tilopay')
            operacion = 'online_redirect'
        tx = Tx.create({
            'provider_id': proveedor.id, 'payment_method_id': metodo_de_pago.id, 'amount': monto,
            'currency_id': orden.currency_id.id, 'partner_id': orden.partner_invoice_id.id, 'operation': operacion,
            'sale_order_ids': [Command.set(orden.ids)]})
        if metodo == 'yappy':
            tx._dcasa_yappy_exigir_listo()
            return Cobro._abrir(orden, salida, transportista, 'yappy', tx,
                                huella=tx._dcasa_yappy_huella_de_la_conexion())
        # Tarjeta: la misma página de pago que la tienda (``_get_specific_rendering_values`` revisa que todo esté listo,
        # guarda la orden y llama a Tilopay). El enlace es la ``url`` que devolvió Tilopay.
        valores = tx._get_specific_rendering_values({})
        enlace = valores['api_url']
        if valores.get('url_params'):
            enlace += '?' + urlencode(valores['url_params'])
        if not enlace.startswith('https://'):
            raise ValidationError(env._('No pudimos abrir la página de pago de la tarjeta. Cobra de otra forma.'))
        return Cobro._abrir(orden, salida, transportista, 'tarjeta', tx, url_pago=enlace,
                            huella=tx._dcasa_tilopay_huella_de_la_conexion())

    # --- La pantalla del cobro y su estado --------------------------------------------------------------------------

    @http.route(RUTA + '<string:codigo>', type='http', auth='public', methods=['GET'], csrf=False, save_session=False)
    def pantalla_del_cobro(self, token, codigo, **_parametros):
        if _limite():
            return _demasiado(en_json=False)
        puerta = _puerta(token)
        cobro = _cobro_de(puerta, codigo) if puerta else None
        if not cobro:
            return _no_encontrado(False)
        pantalla = cobro._pantalla()
        base = f'/entrega/{puerta.entrega.token}/cobro/{cobro.codigo}'
        valores = dict(_base_de_la_pagina(puerta), modo='estado', pantalla=pantalla, codigo=cobro.codigo,
                       estado_url=base + '/estado', cancelar_url=base + '/cancelar',
                       qr='', enlace='', abrir_aqui='', puede_cancelar=False)
        valores['monto_txt'] = pantalla['monto']
        if cobro.estado in ('abierto', 'esperando') and cobro.metodo == 'tarjeta' and cobro.url_pago:
            valores.update(qr=_qr(cobro.url_pago), enlace=cobro.url_pago, puede_cancelar=True,
                           abrir_aqui=cobro.url_pago if ajustes.abrir_aqui(request.env) else '')
        elif cobro.estado in ('abierto', 'esperando') and cobro.metodo == 'yappy':
            valores['puede_cancelar'] = cobro.estado == 'abierto'
        return _pagina('dcasa_cobro_entrega.cobro_pagina', valores, CSP_COBRO)

    @http.route(RUTA + '<string:codigo>/estado', type='http', auth='public', methods=['GET'], csrf=False,
                save_session=False)
    def estado(self, token, codigo, **_parametros):
        """Lo que dice el cobro AHORA. Solo lee la transacción (y, con tarjeta, le pregunta a Tilopay, que es quien
        paga); nunca marca un pago. Devuelve una lista blanca: estado, textos, monto y cuánto queda."""
        if _limite() or excede('cobro-estado:' + _ip(), maximo=RITMO_DE_ESTADO):
            return _demasiado()
        puerta = _puerta(token)
        cobro = _cobro_de(puerta, codigo) if puerta else None
        if not cobro:
            return _no_encontrado(True)
        tx = cobro.transaction_id
        cobro._bloquear_transaccion(tx)
        if cobro.estado in ('abierto', 'esperando') and tx.provider_code == 'tilopay' and tx.state in ('draft',
        'pending'):
            try:
                with request.env.cr.savepoint():
                    tx._dcasa_tilopay_confirmar('estado')
            except CHOQUES_DE_CONCURRENCIA:
                raise
            except Exception:  # noqa: BLE001 - la pasarela no contesta: la pantalla sigue esperando
                _logger.exception('Cobro del chofer: no se pudo preguntar a Tilopay por %s.', tx.reference)
        cobro.invalidate_recordset()
        cobro._sincronizar()
        return _json(cobro._pantalla())

    # --- Mandar la solicitud de Yappy -------------------------------------------------------------------------------

    @http.route(RUTA + '<string:codigo>/yappy/iniciar', type='http', auth='public', methods=['POST'], csrf=False,
                save_session=False, max_content_length=MAX_CUERPO)
    def yappy_iniciar(self, token, codigo, **_parametros):
        """Manda la solicitud al celular de Yappy del cliente (la misma función de la tienda) y devuelve SOLO los tres
        datos que necesita el botón. La clave secreta nunca sale del servidor."""
        if _limite() or excede('cobro-iniciar:' + _ip(), maximo=RITMO_DE_ABRIR):
            return _demasiado()
        puerta = _puerta(token)
        cobro = _cobro_de(puerta, codigo) if puerta else None
        if not cobro:
            return _no_encontrado(True)
        cuerpo, error = _exigir_post(puerta)
        if error:
            return error
        celular = cuerpo.get('celular')
        if not (isinstance(celular, str) and len(celular) <= MAX_CELULAR):
            return _json({'ok': False, 'mensaje': 'Escribe el celular de Yappy del cliente.'}, 400)
        tx = cobro.transaction_id
        cobro._bloquear_transaccion(tx)
        cobro.invalidate_recordset()
        if cobro.metodo != 'yappy' or cobro.estado != 'abierto':
            return _json({'ok': False, 'mensaje': 'Este cobro ya se mandó o se cerró.'}, 409)
        try:
            datos = tx._dcasa_yappy_iniciar(celular)
        except ValidationError as error:
            # Lo escrito (la transacción cerrada, el código de Yappy) se queda para poder entender qué pasó.
            cobro._sincronizar()
            return _json({'ok': False, 'mensaje': error.args[0] if error.args else 'No se pudo mandar el cobro.'}, 422)
        cobro._sincronizar()
        return _json({'ok': True, 'transactionId': datos['transactionId'], 'token': datos['token'],
                      'documentName': datos['documentName']})

    # --- Cancelar ---------------------------------------------------------------------------------------------------

    @http.route(RUTA + '<string:codigo>/cancelar', type='http', auth='public', methods=['POST'], csrf=False,
                save_session=False, max_content_length=MAX_CUERPO)
    def cancelar(self, token, codigo, **_parametros):
        """El chofer cancela. Con Yappy solo ANTES de mandar la solicitud (después la solicitud sigue viva hasta que
        Yappy la cierre y no se toca la transacción mientras pueda entrar dinero). Con tarjeta el cobro se cierra como
        «cancelado» y, si el cliente alcanza a pagar, el dinero queda para revisión de Caja. Si el aviso de pago llegó
        justo antes, gana el aviso: el cobro no se cancela con dinero adentro."""
        if _limite():
            return _demasiado()
        puerta = _puerta(token)
        cobro = _cobro_de(puerta, codigo) if puerta else None
        if not cobro:
            return _no_encontrado(True)
        cuerpo, error = _exigir_post(puerta)
        if error:
            return error
        tx = cobro.transaction_id
        cobro._bloquear_transaccion(tx)
        cobro.invalidate_recordset()
        cobro._sincronizar()                      # lo último que dijo la pasarela, antes de decidir
        if cobro.estado not in ('abierto', 'esperando'):
            return _json(dict(cobro._pantalla(), ok=False))
        if cobro.metodo == 'yappy' and cobro.estado == 'esperando':
            hasta = cobro.vence
            return _json(dict(cobro._pantalla(), ok=False, mensaje=(
                'La solicitud ya salió y sigue viva: no se puede cancelar desde aquí. Espera a que venza o llama a '
                'Caja.'), vence=hasta.isoformat() if hasta else ''), 409)
        cobro._cerrar('anulado', 'repartidor')
        return _json(dict(cobro._pantalla(), ok=True))

    # --- Gracias (la página que ve el CLIENTE al volver de Tilopay) -------------------------------------------------

    @http.route('/entrega/gracias', type='http', auth='public', methods=['GET'], csrf=False, save_session=False)
    def gracias(self, **_parametros):
        """El cliente vuelve de la página de pago de Tilopay en SU celular: una página genérica, sin pedido, sin monto y
        sin datos. Lo que confirma el pago es Tilopay con el chofer, no esta página."""
        if _limite():
            return _demasiado(en_json=False)
        empresa = request.env['website'].sudo().search([], limit=1).name or request.env.company.sudo().name
        return _pagina('dcasa_cobro_entrega.cobro_gracias_pagina', {'empresa': empresa}, CSP_COBRO)


def _qr(url):
    """El QR (``data:image/png;base64,…``) con el enlace de pago, para que el cliente lo escanee con SU celular."""
    png = request.env['ir.actions.report'].barcode('QR', url, width=260, height=260, quiet=0, barLevel='M')
    return 'data:image/png;base64,' + base64.b64encode(png).decode()


class TilopayRetornoDelCobro(TilopayController):
    """Un cobro del chofer con tarjeta vuelve a una página genérica (``/entrega/gracias``), no a ``/payment/status``: el
    celular del cliente no tiene la sesión de la tienda y ahí no vería nada útil. El retorno SOLO sirve para saber qué
    orden mirar (lo sigue haciendo Tilopay); no paga."""

    @http.route()
    def tilopay_retorno(self, **datos):
        respuesta = super().tilopay_retorno(**datos)
        try:
            Tx = request.env['payment.transaction'].sudo()
            tx = Tx._dcasa_tilopay_buscar(datos.get('order')) or Tx._dcasa_tilopay_buscar(
                api_tilopay.orden_de_return_data(datos.get('returnData')))
            if tx and request.env['dcasa.cobro.entrega'].sudo().search_count([('transaction_id', '=', tx.id)], limit=1):
                return request.redirect('/entrega/gracias', local=True)
        except Exception:  # noqa: BLE001 - el cliente igual vuelve a donde Odoo lo mandó
            _logger.exception('Cobro del chofer: no se pudo ver si el retorno de Tilopay es de un cobro.')
        return respuesta
