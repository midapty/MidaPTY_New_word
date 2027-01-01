"""La consulta de pagos de Yappy («Integraciones» de Yappy Comercial): SOLO LECTURA. Sin ORM.

Es OTRO producto que el Botón de Pago (``yappy_api``) y tiene sus propias tres claves. Sirve para una cosa: encontrar el
cobro de una orden nuestra cuyo aviso firmado se perdió. De los servicios del manual oficial (v1.0.0) aquí se usan dos:
abrir la sesión y leer los movimientos. **El de devolver dinero (``PUT /transaction/…``) no está en el código, a
propósito.**

Reglas:

* Las claves se leen del entorno en el momento de usarlas; nunca van a la base, a un registro ni a una pantalla. El
  token vive lo que dura una consulta. No se registran cuerpos (traen nombres y celulares de clientes).
* Lo que no se entiende es un error, nunca un pago: ``cobro_de_la_orden`` solo dice que sí con UN movimiento que cuadre
  en todo.
* Lo que el manual deja ambiguo (con cuál de las dos claves se firma, qué fecha manda y la forma de pedir la lista) se
  prueba en orden y SOLO cuando Yappy rechaza lo anterior; si nada sirve se descansa un rato (``PAUSA``) para no
  insistir. Ver ``docs/YAPPY.md`` §17.
"""
import hashlib
import hmac
import logging
import re
import socket
import threading
import time
from collections import namedtuple
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

import requests

from odoo.addons.dcasa_base import DCASA_TZ

from . import yappy_api as api
from .yappy_api import ErrorYappy

_logger = logging.getLogger(__name__)

VARIABLE_API_KEY = 'YAPPY_API_KEY'
VARIABLE_CLAVE = 'YAPPY_API_CLAVE_SECRETA'
VARIABLE_SEMILLA = 'YAPPY_API_SEMILLA'
VARIABLES = (VARIABLE_API_KEY, VARIABLE_CLAVE, VARIABLE_SEMILLA)

# El manual no escribe la dirección del servidor: estas salen de los ejemplos de la comunidad de Yappy (mismos dominios
# que el Botón de Pago). «Probar conexión» lo confirma con las claves reales.
HOSTS = {api.PRODUCCION: 'https://api-integration-business.yappy.cloud',
         api.PRUEBA: 'https://api-integration-business-uat.yappycloud.com'}
# Cabecera obligatoria según la ficha de Yappy Comercial, que no dice qué valores acepta: este es un supuesto.
CANAL = 'API'
RUTA_SESION = '/v1/session/login'
RUTA_MOVIMIENTOS = '/v1/movement/history'

BIEN = 'YP-0000'
SIN_DATOS = 'YP-0001'
PARAMETROS_MALOS = 'YP-0010'
RECHAZO_DE_SESION = 'YP-0006'
RE_CODIGO = re.compile(r'YP-\d{4}')

COMPLETADO = 'COMPLETED'
RECIBIDO = 'CREDIT'            # el comercio es quien recibe
ENVIADO = 'DEBIT'              # el comercio es quien paga: puede ser una devolución
DEL_BOTON = 'TXN-ECOM'         # «Transacciones generadas por botón de pago»; un Yappy suelto trae otro tipo
POR_PAGINA = 10                # el de todos los ejemplos de Yappy; el máximo que acepta no lo dice
MAX_PAGINAS = 40               # hasta 400 movimientos en los 2 o 3 días que mira; con más no decide y le queda a Caja
DIAS_DE_PRUEBA = timedelta(days=7)      # «Probar conexión» pide una semana: los ejemplos nunca piden un solo día
PLAZO_TOTAL = 60               # segundos para TODA la consulta: el hilo de tareas de la tienda es uno solo
PAUSA = timedelta(hours=1)     # tras un «no» a las claves, la tarea no vuelve a intentar en este rato
RE_TROZO = re.compile(r'[A-Za-z0-9]+', re.ASCII)

# Cómo pedir los movimientos. Los papeles de Yappy no coinciden: el ejemplo del manual para la primera página no
# lleva ``has_next_page`` y la ficha de Yappy Comercial lo exige (su ejemplo, en ``true``); ``client-ip`` y ``channel``
# solo salen en la ficha; y unos mandan el token solo y otros con ``Bearer``. Con YP-0002 Yappy no dice qué le molestó.
# Por eso se prueban en orden y se recuerda la que sirva. Todas son de lectura.
Forma = namedtuple('Forma', 'hay_mas ficha bearer')
FORMAS = [Forma(hay_mas, ficha, bearer)
          for hay_mas, ficha in ((None, True), (False, True), (True, True), (None, False))
          for bearer in (False, True)]

# Memoria del proceso (nunca una clave): hasta cuándo descansar y qué forma sirvió. Al cambiar las claves el servidor
# arranca de nuevo.
_MEMORIA = {'pausa_hasta': 0.0, 'forma': None}


class Credenciales(namedtuple('Credenciales', 'api_key clave semilla')):
    """Las tres claves de la consulta. Imprimirla NO las muestra."""
    __slots__ = ()

    def __repr__(self):
        return 'Credenciales(***)'

    __str__ = __repr__


Movimiento = namedtuple('Movimiento', 'id tipo estado rol monto moneda trozos')


def credenciales():
    valores = [api._variable(nombre) for nombre in VARIABLES]
    return Credenciales(*valores) if all(valores) else None


def faltantes():
    """Los NOMBRES de las variables que faltan. Nunca un valor."""
    return [nombre for nombre in VARIABLES if not api._variable(nombre)]


def en_pausa():
    return time.monotonic() < _MEMORIA['pausa_hasta']


def olvidar_la_pausa():
    _MEMORIA['pausa_hasta'] = 0.0


def _descansar():
    _MEMORIA['pausa_hasta'] = time.monotonic() + PAUSA.total_seconds()


def numero_de_forma():
    """El número (desde 1) de la forma de pedir que Yappy aceptó, o ``None``. Lo enseña «Probar conexión»."""
    return FORMAS.index(_MEMORIA['forma']) + 1 if _MEMORIA['forma'] else None


def codigo_de_sesion(api_key, fecha, llave):
    """El ``code`` de la entrada: HMAC-SHA256, en hexadecimal, de la API Key y la fecha (``AAAA-MM-DD``) pegadas."""
    return hmac.new(llave.encode(), f'{api_key}{fecha}'.encode(), hashlib.sha256).hexdigest()


def fechas_de_hoy(ahora=None):
    """La fecha de hoy en UTC y, si es otra (de 7 de la noche a medianoche), la de Panamá."""
    ahora = ahora or datetime.now(UTC)
    fechas = [ahora.strftime('%Y-%m-%d'), ahora.astimezone(ZoneInfo(DCASA_TZ)).strftime('%Y-%m-%d')]
    return list(dict.fromkeys(fechas))


def leer_movimiento(crudo):
    """Un ``Movimiento`` con lo justo para decidir (sin nombres ni celulares), o ``None`` si le falta lo esencial."""
    if not isinstance(crudo, dict):
        return None
    cargo = crudo.get('charge') if isinstance(crudo.get('charge'), dict) else {}
    identificador = api._texto(crudo.get('id'))
    if not identificador or len(identificador) > 100:
        return None
    try:
        monto = Decimal(str(cargo.get('amount')))
    except InvalidOperation:
        monto = None
    if monto is not None and not monto.is_finite():
        monto = None
    # La orden viaja en la descripción («Por pedido: S00011…»); en cuál de los dos campos no lo dice el manual.
    texto = ' '.join(crudo[campo] for campo in ('description', 'bill_description') if isinstance(crudo.get(campo), str))
    return Movimiento(identificador, api._texto(crudo.get('type')), api._texto(crudo.get('status')),
                      api._texto(crudo.get('role')), monto,
                      api._texto(cargo.get('currency')), frozenset(RE_TROZO.findall(texto.upper())))


def de_la_orden(movimientos, orden):
    """Los movimientos que nombran la orden ENTERA (no un pedazo de otra palabra)."""
    return [movimiento for movimiento in movimientos if orden.upper() in movimiento.trozos]


def cobro_de_la_orden(movimientos, orden, monto):
    """``(movimiento, None)`` si hay EXACTAMENTE un movimiento de esa orden y es un cobro recibido, completado, en
    dólares y por el monto justo. Si no, ``(None, motivo)``; ``(None, None)`` si la orden no aparece. Solo vale un
    cobro del Botón de Pago: un Yappy suelto con la orden escrita a mano pudo usarse ya para pagar otra cosa. Cómo se ve
    una devolución no lo dice el manual: si salió dinero por el mismo monto, tampoco se decide solo."""
    suyos = de_la_orden(movimientos, orden)
    if not suyos:
        return None, None
    if len(suyos) > 1:
        return None, 'aparece más de una vez'
    movimiento = suyos[0]
    if movimiento.rol != RECIBIDO:
        return None, 'no es un cobro recibido'
    if movimiento.tipo != DEL_BOTON:
        return None, 'no se pagó con el botón de la tienda'
    if movimiento.estado != COMPLETADO:
        return None, 'no figura como completada'
    if movimiento.moneda != 'USD' or movimiento.monto is None \
            or movimiento.monto != Decimal(api.importe(monto)):
        return None, 'el monto no es el que se mandó a cobrar'
    if any(otro.rol == ENVIADO and otro.monto == movimiento.monto for otro in movimientos):
        return None, 'salió dinero por el mismo monto y puede ser su devolución'
    return movimiento, None


def ip_del_servidor():
    """La dirección desde la que sale este servidor (la que pide la cabecera ``client-ip``). No manda nada a la red:
    conectar un socket UDP solo elige por dónde saldría."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as enchufe:
            enchufe.connect(('192.0.2.1', 443))      # dirección reservada para documentación
            return enchufe.getsockname()[0]
    except OSError:
        return '127.0.0.1'


def _con_plazo(segundos, llamar):
    """Hace la llamada en un hilo aparte y no espera más de ``segundos``. El ``timeout`` de ``requests`` cuenta entre un
    pedazo y otro: una respuesta a goteo lo pasa siempre y dejaría colgado el único hilo de tareas."""
    caja = {}

    def trabajo():
        try:
            caja['respuesta'] = llamar()
        except Exception as error:  # noqa: BLE001 - se lanza abajo, en el hilo que espera
            caja['error'] = error

    hilo = threading.Thread(target=trabajo, name='yappy-consulta', daemon=True)
    hilo.start()
    hilo.join(max(segundos, 0))
    if hilo.is_alive():
        raise requests.exceptions.Timeout('plazo total')
    if 'error' in caja:
        raise caja['error']
    return caja['respuesta']


class Cliente:
    """Una consulta: abre la sesión y lee los movimientos. Un fallo es ``ErrorYappy``."""

    def __init__(self, creds, entorno=None):
        self._creds = creds
        self._entorno = entorno or api.entorno_esperado()
        self._token = ''
        self._intentos = ''    # qué contestó a cada forma de pedir la lista
        self._forma = None     # la que Yappy entendió en la primera página: vale para las siguientes
        self._http = None      # el último número HTTP que contestó Yappy
        self._ip = ip_del_servidor()
        self._dicho = []       # lo que contestó a cada intento de entrar, ya limpio: es lo que explica un «no»
        self._limite = time.monotonic() + PLAZO_TOTAL

    def _post(self, ruta, cuerpo, autorizacion=None, ficha=True):
        """``(rechazo, codigo, datos)``. ``rechazo``: Yappy no aceptó quiénes somos (no es que se haya caído)."""
        cabeceras = {'Content-Type': 'application/json', 'Accept': 'application/json', 'User-Agent': 'Odoo/19.0',
                     'api-key': self._creds.api_key, 'secret-key': self._creds.clave}
        if ficha:
            cabeceras.update({'client-ip': self._ip, 'channel': CANAL})
        if autorizacion:
            cabeceras['Authorization'] = autorizacion
        self._http = None
        queda = self._limite - time.monotonic()
        if queda <= 0:
            raise ErrorYappy('red', 'la consulta tardó demasiado')
        try:
            with api.cupo():
                respuesta = _con_plazo(min(queda, sum(api.TIEMPO_ESPERA)), lambda: requests.post(
                    HOSTS[self._entorno] + ruta, json={'body': cuerpo}, headers=cabeceras, timeout=api.TIEMPO_ESPERA,
                    allow_redirects=False))
        except requests.exceptions.RequestException as error:
            _logger.warning('Yappy (consulta) %s: sin conexión (%s).', ruta, type(error).__name__)
            raise ErrorYappy('red', 'sin conexión') from None
        if len(respuesta.content or b'') > api.MAX_RESPUESTA:
            raise ErrorYappy('respuesta', 'demasiado grande')
        try:
            datos = respuesta.json()
        except ValueError:
            datos = None
        self._http = respuesta.status_code
        self._anotar_lo_dicho(datos)
        estado = datos.get('status') if isinstance(datos, dict) else None
        codigo = str(estado.get('code') or '') if isinstance(estado, dict) else ''
        codigo = codigo if RE_CODIGO.fullmatch(codigo) else None
        _logger.info('Yappy (consulta) %s: HTTP %s %s.', ruta, respuesta.status_code, codigo or '-')
        if respuesta.status_code in (401, 403) or codigo == RECHAZO_DE_SESION:
            return True, codigo, {}
        if respuesta.status_code >= 500 or respuesta.status_code == 429:
            raise ErrorYappy('red', f'HTTP {respuesta.status_code}', codigo=codigo)
        if not isinstance(datos, dict):
            raise ErrorYappy('respuesta', f'no se entiende (HTTP {respuesta.status_code})')
        return False, codigo, datos if respuesta.status_code < 400 else {}

    def _anotar_lo_dicho(self, datos):
        """Número HTTP, código y frase de la respuesta, sin claves ni nada largo que parezca una. Lo ve quien pulsa
        «Probar conexión» y queda en el registro."""
        estado = datos.get('status') if isinstance(datos, dict) else None
        frase = (' '.join(str(estado.get(campo) or '') for campo in ('code', 'description'))
                 if isinstance(estado, dict) else datos.get('message') if isinstance(datos, dict) else 'no son datos')
        frase = api.limpiar(frase, (*self._creds, self._token))[:120]
        dicho = f'HTTP {self._http} · {frase}' if frase else f'HTTP {self._http}'
        if dicho not in self._dicho:
            self._dicho.append(dicho)

    def entrar(self):
        """Abre la sesión. El manual dice que la llave de la firma es la clave secreta y el ejemplo que sí se pudo
        comprobar usa la semilla: se prueba la semilla y, SOLO si Yappy la rechaza, la clave."""
        self._dicho = []
        for llave in (self._creds.semilla, self._creds.clave):
            for fecha in fechas_de_hoy():
                rechazo, codigo, datos = self._post(
                    RUTA_SESION, {'code': codigo_de_sesion(self._creds.api_key, fecha, llave)})
                cuerpo = datos.get('body') if isinstance(datos.get('body'), dict) else {}
                # El ejemplo del manual trae el token como texto; su ficha técnica, dentro de otro «token».
                token = cuerpo.get('token')
                token = api._texto(token.get('token') if isinstance(token, dict) else token)
                if not rechazo and token and len(token) <= 8192 and token.isascii() and token.isprintable():
                    return token
                if not rechazo and (codigo == BIEN or self._http not in (200, 400)):
                    # Un 404, o un «bien» sin token, no habla de las claves: la dirección o la forma de pedir o de leer
                    # no es la que Yappy usa.
                    raise ErrorYappy('respuesta', f'la entrada no es la esperada (HTTP {self._http})',
                                     codigo='; '.join(self._dicho))
        _descansar()
        raise ErrorYappy('comercio', 'Yappy no aceptó las claves de la consulta',
                         codigo='; '.join(self._dicho))

    def _pagina(self, token, paginacion):
        """Una página, pedida de la forma que Yappy entienda (``FORMAS``; primero la que sirvió la última vez). Con la
        primera página aceptada, las siguientes van igual."""
        self._token, self._dicho, intentos = token, [], []
        buena = self._forma or _MEMORIA['forma']
        formas = [self._forma] if self._forma else sorted(FORMAS, key=lambda forma: forma != buena)
        malos, caido = False, None
        for forma in formas:
            cuerpo = dict(paginacion)
            if 'token' in cuerpo:
                cuerpo['has_next_page'] = True
            elif forma.hay_mas is not None:
                cuerpo['has_next_page'] = forma.hay_mas
            try:
                rechazo, codigo, datos = self._post(RUTA_MOVIMIENTOS, {'pagination': cuerpo}, ficha=forma.ficha,
                                                    autorizacion=f'Bearer {token}' if forma.bearer else token)
            except ErrorYappy as error:
                # Sin respuesta, con «vas muy rápido» o con la forma que ya servía, el problema no es la forma.
                if self._http in (None, 429) or forma == buena:
                    raise
                rechazo, codigo, datos = True, error.codigo, {}
                caido = error if error.tipo == 'red' and caido is not False else False
            else:
                caido = False
            if not rechazo and codigo in (BIEN, SIN_DATOS):
                self._forma = _MEMORIA['forma'] = forma
                return codigo, datos
            malos = malos or codigo == PARAMETROS_MALOS
            intentos.append(f'{FORMAS.index(forma) + 1}: {self._http} {codigo or "-"}')
            if malos and forma == buena:
                break      # esta forma servía: lo que no le gustó es la fecha
        if caido:
            raise caido    # todas contestaron 5xx: está caído, no es la forma
        self._intentos = f'historial, {", ".join(intentos)}; {"; ".join(self._dicho)}'
        if self._forma:
            raise ErrorYappy('respuesta', 'una página siguiente no llegó bien', codigo=self._intentos)
        if malos:
            return PARAMETROS_MALOS, {}      # puede ser la fecha: ``movimientos`` prueba la otra
        raise self._ninguna_forma()

    def _ninguna_forma(self):
        # La entrada ya salió bien: las claves sirven, aunque aquí conteste 401.
        _MEMORIA['forma'] = None
        _descansar()
        return ErrorYappy('respuesta', 'Yappy no dejó leer los movimientos', codigo=self._intentos)

    def movimientos(self, desde, limite=POR_PAGINA, paginas=MAX_PAGINAS, solo_la_primera=False):
        """Todos los movimientos desde el día ``desde`` (``date``) hasta hoy. Si no se pudieron leer TODOS es un error:
        con una lista a medias no se puede decir «hay exactamente uno». ``solo_la_primera`` es para «Probar conexión»,
        que no decide nada."""
        token = self.entrar()
        fechas = fechas_de_hoy()
        for hasta in fechas:
            codigo, leidos = self._leer(token, desde.strftime('%Y-%m-%d'), hasta, limite, paginas, solo_la_primera)
            if codigo != PARAMETROS_MALOS:
                return leidos
        raise self._ninguna_forma()

    def _leer(self, token, desde, hasta, limite, paginas, solo_la_primera=False):
        leidos, siguiente = {}, None
        for _vuelta in range(paginas):
            paginacion = {'start_date': desde, 'end_date': hasta, 'limit': limite}
            if siguiente:
                paginacion['token'] = siguiente
            codigo, datos = self._pagina(token, paginacion)
            if codigo == PARAMETROS_MALOS and not leidos:
                return codigo, []
            if codigo == SIN_DATOS and not siguiente:
                return codigo, list(leidos)
            cuerpo = datos.get('body')
            if codigo != BIEN or not isinstance(cuerpo, dict) or not isinstance(cuerpo.get('transactions'), list):
                raise ErrorYappy('respuesta', 'la lista de movimientos no vino como dice el manual', codigo=codigo)
            crudos = cuerpo['transactions']
            pagina = cuerpo.get('pagination') if isinstance(cuerpo.get('pagination'), dict) else {}
            sigue = pagina.get('has_next_page')
            if not isinstance(sigue, bool) and len(crudos) >= limite:
                raise ErrorYappy('respuesta', 'una página llena que no dice si hay más')
            for crudo in crudos:
                movimiento = leer_movimiento(crudo)
                if movimiento is None:
                    raise ErrorYappy('respuesta', 'un movimiento no vino como dice el manual')
                leidos[movimiento] = True      # el mismo movimiento repetido en dos páginas cuenta una vez
            if not sigue or solo_la_primera:
                return codigo, list(leidos)
            siguiente = api._texto(pagina.get('token'))
            if not siguiente:
                break
        raise ErrorYappy('respuesta', 'hay más movimientos de los que se pudieron leer')

    def probar(self):
        """«Probar conexión»: entra y pide los movimientos de la última semana (solo mira que Yappy conteste bien)."""
        self.movimientos(datetime.now(ZoneInfo(DCASA_TZ)).date() - DIAS_DE_PRUEBA, solo_la_primera=True)
        olvidar_la_pausa()
        return True
