"""Carga del catálogo de origen DENTRO del servidor, por partes y sin abrir ninguna puerta (docs/CATALOGO.md).

El catálogo real (JSON + fotos) no viaja en la imagen: trae precios para revendedores. Para cargarlo en la nube:

1. ``scripts/cargar_catalogo_nube.py`` (dentro del contenedor, lo lanza el borde con ``exec``) baja el paquete del
   almacén privado a una carpeta del disco (``<data_dir>/catalogo_origen``), deja el archivo ``PAQUETE`` (la huella del
   paquete) y ``PEDIDO`` (un identificador de esta petición) y despierta esta acción planificada.
2. Esta acción lee la carpeta y arranca UN hilo de trabajo que carga unos pocos productos por vuelta, confirmando
   cada vuelta: si el servidor se reinicia, sigue donde quedó. Corre en el mismo proceso de Odoo (no hay un segundo
   Odoo en memoria: la caja de staging tiene 1 GiB). Va en un hilo aparte y no en la propia acción planificada porque
   Odoo REINICIA el servidor cuando una pasada de acciones planificadas dura más de ``limit_time_real`` (300 s), y esta
   carga dura mucho más (las fotos son grandes).
3. Al terminar borra la carpeta (los precios para revendedores no se quedan en el disco) y deja el resultado en el
   parámetro ``dcasa_catalogo.carga_origen`` (solo conteos y referencias; nunca precios).

Sin carpeta no hace nada. No hay ruta HTTP: nadie de fuera puede pedir una carga ni subir un archivo.
"""
import json
import logging
import os
import shutil
import threading
import time

from odoo import SUPERUSER_ID, api, fields, models, modules
from odoo.modules.registry import Registry
from odoo.tools import config

from ..catalogo import aplicar_stock_prueba
from ..origen import cargar_parte, convertir_origen, nuevo_resumen_de_carga

_logger = logging.getLogger(__name__)

PARAM_ESTADO = 'dcasa_catalogo.carga_origen'
NOMBRE_JSON = 'CATALOGO_COMPLETO.json'
PRODUCTOS_POR_VUELTA = 3
INTENTOS_MAXIMOS = 3
PAUSA_TRAS_FALLO_S = 5
# Candado de PostgreSQL (de sesión): una sola carga a la vez en la base, aunque haya dos procesos de Odoo.
CANDADO = 5310412
# Listas del resumen de la conversión que se guardan (referencias del origen, sin precios) y cuántas como mucho.
LISTAS_DEL_RESUMEN = ('sin_precio', 'sin_nombre', 'revisar_precio', 'precio_no_representable', 'clave_repetida')
MAXIMO_POR_LISTA = 20

# Catálogo ya convertido, por paquete: convertirlo (limpiar las descripciones) tarda, y la carga da muchas vueltas.
_CONVERTIDO = {}
# El hilo de trabajo de este proceso, por base de datos.
_HILOS = {}
_HILOS_CANDADO = threading.Lock()


def carpeta_del_origen():
    """Carpeta del disco donde el descargador deja el paquete (``DCASA_CATALOGO_ORIGEN_DIR`` o ``<data_dir>/…``)."""
    return os.environ.get('DCASA_CATALOGO_ORIGEN_DIR') or os.path.join(config['data_dir'], 'catalogo_origen')


def _leer(carpeta, nombre):
    try:
        with open(os.path.join(carpeta, nombre), encoding='utf-8') as archivo:
            return archivo.read().strip()[:200]
    except OSError:
        return ''


class CargaOrigen(models.AbstractModel):
    _name = 'dcasa.catalogo.carga.origen'
    _description = "Carga del catálogo de origen por partes"

    @api.model
    def _estado(self):
        try:
            estado = json.loads(self.env['ir.config_parameter'].sudo().get_param(PARAM_ESTADO) or '{}')
        except ValueError:
            estado = {}
        return estado if isinstance(estado, dict) else {}

    @api.model
    def _guardar(self, estado):
        estado['actualizado'] = fields.Datetime.to_string(fields.Datetime.now())
        self.env['ir.config_parameter'].sudo().set_param(PARAM_ESTADO, json.dumps(estado, ensure_ascii=False))

    @api.model
    def _convertido(self, carpeta, paquete):
        """``(catálogo interno, resumen de la conversión)`` del JSON de la carpeta (se recuerda por paquete)."""
        if paquete not in _CONVERTIDO:
            with open(os.path.join(carpeta, NOMBRE_JSON), encoding='utf-8') as archivo:
                origen = json.load(archivo)
            _CONVERTIDO.clear()
            _CONVERTIDO[paquete] = convertir_origen(origen)
        return _CONVERTIDO[paquete]

    @api.model
    def _estado_inicial(self, estado, paquete, pedido, catalogo, conversion):
        """El estado con que arranca (o sigue) este pedido. El mismo paquete a medias sigue donde quedó."""
        sigue = (estado.get('paquete') == paquete and estado.get('estado') in ('en_curso', 'error')
                 and isinstance(estado.get('resumen'), dict))
        nuevo = {
            'paquete': paquete, 'pedido': pedido, 'estado': 'en_curso',
            'intentos': estado.get('intentos', 0) if estado.get('pedido') == pedido else 0,
            'total': len(catalogo['productos']),
            'siguiente': estado.get('siguiente', 0) if sigue else 0,
            'resumen': estado.get('resumen') if sigue else None,
        }
        if not nuevo['resumen']:
            resumen = nuevo_resumen_de_carga()
            resumen['fotos_pendientes'] = 0   # en el estado se guarda la cuenta, no la lista
            resumen['productos_en_el_origen'] = len(catalogo['productos']) + sum(
                len(conversion[clave]) for clave in ('sin_precio', 'sin_nombre', 'precio_no_representable',
                                                     'clave_repetida'))
            for clave in LISTAS_DEL_RESUMEN:
                resumen[clave] = [str(x)[:60] for x in conversion[clave][:MAXIMO_POR_LISTA]]
            resumen['fotos_sin_archivo'] = len(conversion['fotos_sin_archivo'])
            nuevo['resumen'] = resumen
        return nuevo

    @api.model
    def _cron_cargar(self):
        """Si hay un paquete con un pedido sin terminar, arranca el hilo que lo carga (uno solo). Vuelve enseguida."""
        if not self._pendiente():
            return
        if modules.module.current_test:
            return   # en las pruebas no hay hilos: se llama a ``_cargar_pendiente`` a mano
        base = self.env.cr.dbname
        with _HILOS_CANDADO:
            hilo = _HILOS.get(base)
            if hilo and hilo.is_alive():
                return
            # «daemon» a propósito: Odoo no le aplica el límite de tiempo de las peticiones y, al apagarse, no lo
            # espera (el trozo a medias no se confirma y la carga sigue después donde quedó).
            hilo = threading.Thread(target=_trabajar, args=(base,), name=f'dcasa.catalogo.carga.{base}', daemon=True)
            _HILOS[base] = hilo
            hilo.start()

    @api.model
    def _pendiente(self):
        """``(carpeta, paquete, pedido)`` si hay un paquete completo en el disco con un pedido sin terminar."""
        carpeta = carpeta_del_origen()
        paquete, pedido = _leer(carpeta, 'PAQUETE'), _leer(carpeta, 'PEDIDO')
        if not paquete or not pedido:
            return None   # sin paquete completo en el disco no hay nada que cargar
        estado = self._estado()
        if estado.get('pedido') == pedido and estado.get('estado') in ('completo', 'error'):
            return None   # este pedido ya terminó (bien o mal): otro pedido lo reintenta
        return carpeta, paquete, pedido

    @api.model
    def _cargar_pendiente(self, confirmar=True, vueltas=None):
        """Carga lo pendiente por trozos hasta terminar (o ``vueltas`` trozos). ``confirmar``: commit tras cada trozo.

        Un trozo que falla se deshace solo (savepoint), se anota y se reintenta; al tercer fallo seguido el pedido queda
        en «error» con su motivo y se detiene (otro pedido lo reintenta). Devuelve el estado final."""
        while (pendiente := self._pendiente()) and (vueltas is None or vueltas > 0):
            carpeta, paquete, pedido = pendiente
            estado = self._estado()
            try:
                with self.env.cr.savepoint():
                    catalogo, conversion = self._convertido(carpeta, paquete)
                    if estado.get('pedido') != pedido or not isinstance(estado.get('resumen'), dict):
                        estado = self._estado_inicial(estado, paquete, pedido, catalogo, conversion)
                    self._una_vuelta(carpeta, catalogo, estado)
                fallo = False
            except Exception as error:   # noqa: BLE001 (se anota y se reintenta; al tercer fallo seguido, se detiene)
                _logger.exception('Catálogo de origen: la carga falló en el producto %s.', estado.get('siguiente'))
                estado = dict(self._estado(), paquete=paquete, pedido=pedido)
                estado['intentos'] = estado.get('intentos', 0) + 1
                estado['estado'] = 'error' if estado['intentos'] >= INTENTOS_MAXIMOS else 'en_curso'
                estado['detalle'] = f'{type(error).__name__}: {error}'[:300]
                self._guardar(estado)
                fallo = True
            if confirmar:
                self.env.cr.commit()
            if estado.get('estado') == 'completo':
                _CONVERTIDO.clear()
                shutil.rmtree(carpeta, ignore_errors=True)   # ya confirmado: fuera el paquete del disco
                _logger.info('Catálogo de origen: carga completa (%s productos del catálogo).', estado.get('total'))
            elif fallo and confirmar:
                time.sleep(PAUSA_TRAS_FALLO_S)
            if vueltas is not None:
                vueltas -= 1
        return self._estado()

    @api.model
    def _una_vuelta(self, carpeta, catalogo, estado):
        """Carga un trozo y guarda el avance (sin confirmar)."""
        total = len(catalogo['productos'])
        publicar = os.environ.get('DCASA_CATALOGO_PUBLICAR', '1') != '0'
        resumen = dict(estado['resumen'], fotos_pendientes=[])
        hechos = cargar_parte(self.env, catalogo, carpeta, resumen, estado['siguiente'], PRODUCTOS_POR_VUELTA,
                              publicar=publicar)
        resumen['fotos_pendientes'] = estado['resumen']['fotos_pendientes'] + len(resumen['fotos_pendientes'])
        estado.update(siguiente=estado['siguiente'] + hechos, resumen=resumen, intentos=0)
        estado.pop('detalle', None)
        if estado['siguiente'] >= total:
            # Fin: existencias de prueba (solo staging; en producción el parámetro vale 0).
            estado['existencias_de_prueba'] = aplicar_stock_prueba(self.env)
            estado['estado'] = 'completo'
        self._guardar(estado)


def _trabajar(base):
    """El hilo de trabajo: su propio cursor, un candado de PostgreSQL para ser el único y a cargar hasta terminar."""
    try:
        with Registry(base).cursor() as cr:
            cr.execute('SELECT pg_try_advisory_lock(%s)', (CANDADO,))
            if not cr.fetchone()[0]:
                return   # otro proceso ya está cargando
            try:
                env = api.Environment(cr, SUPERUSER_ID, {})
                env['dcasa.catalogo.carga.origen']._cargar_pendiente()
            finally:
                cr.rollback()
                cr.execute('SELECT pg_advisory_unlock(%s)', (CANDADO,))
                cr.commit()
    except Exception:   # noqa: BLE001 (un hilo que muere en silencio no se entera nadie: queda en el registro)
        _logger.exception('Catálogo de origen: el hilo de la carga terminó con error.')
