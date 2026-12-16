#!/opt/venv/bin/python3
"""Lleva el catálogo de origen (JSON + fotos) a la base de la nube sin meterlo en la imagen. docs/CATALOGO.md.

Dos usos:

``cargar_catalogo_nube.py empaquetar <carpeta del catálogo> <salida.tar.gz>``
    En la computadora o en GitHub Actions. Arma el paquete: el JSON reducido a lo que la carga lee (sin correos,
    enlaces ni datos del proveedor que no hacen falta) y las fotos que ese JSON nombra. Escribe también
    ``<salida>.sha256`` (la huella del paquete). Solo imprime conteos.

``cargar_catalogo_nube.py`` (sin argumentos; en la imagen: ``dcasa-cargar-catalogo``)
    DENTRO del contenedor. Lo lanza el borde con ``exec`` (``POST /__edge/catalogo`` con el token de respaldos):
    baja el paquete del almacén privado (R2, prefijo ``catalogo-origen/``) a ``<data_dir>/catalogo_origen``, comprueba
    su huella, despierta la acción planificada de Odoo que carga por partes (addons/dcasa_catalogo/models/
    carga_origen.py) y espera mirando el avance. Última línea: ``CATALOGO <estado> <resumen en JSON>``.
    Sale con 0 = carga completa · 3 = sigue en curso (volver a llamar) · 1 = error.

Nunca imprime precios ni credenciales: solo conteos y referencias. Repetirlo no duplica nada (la carga no toca lo que
ya existe) y, con el mismo paquete ya cargado, no vuelve a bajar nada.

Variables (dentro del contenedor): ``R2_ENDPOINT``, ``R2_BUCKET``, ``R2_ACCESS_KEY_ID``, ``R2_SECRET_ACCESS_KEY`` (las
mismas de los respaldos) y, opcionales, ``ODOO_RC`` (por defecto ``/var/lib/odoo/odoo.conf``),
``DCASA_CATALOGO_ESPERA_S`` (cuánto espera antes de devolver «sigue», 600) y ``DCASA_CATALOGO_PAQUETE_LOCAL`` (una
carpeta con ``paquete.tar.gz`` y ``paquete.tar.gz.sha256`` en lugar de R2: pruebas y simulacros).
"""
import configparser
import gzip
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import time
import uuid
from pathlib import Path

PREFIJO_R2 = 'catalogo-origen/'
NOMBRE_PAQUETE = 'paquete.tar.gz'
NOMBRE_JSON = 'CATALOGO_COMPLETO.json'
PARAM_ESTADO = 'dcasa_catalogo.carga_origen'
ESPACIO_MINIMO = 700 * 1024 * 1024   # el paquete (≈180 MB) se baja y se desempaqueta: hace falta el doble y holgura
SALIDA_COMPLETO, SALIDA_ERROR, SALIDA_SIGUE = 0, 1, 3

# Lo único del JSON de origen que lee la carga (addons/dcasa_catalogo/origen.py). Lo demás no viaja.
CAMPOS_PRODUCTO = ('producto_id', 'sku', 'nombre', 'tipo', 'descripcion_html', 'categoria', 'precio_sugerido',
                   'costo_proveedor', 'costo_min', 'costo_max')
CAMPOS_VARIANTE = ('variante_id', 'sku_variante', 'sku', 'nombre', 'precio_sugerido', 'costo_proveedor', 'atributos',
                   'imagen')
CAMPOS_IMAGEN = ('archivo', 'rol', 'orden', 'estado')


class Aviso(RuntimeError):
    """Un fallo con un texto escrito aquí (sin datos ni secretos): es lo único que sale hacia fuera con su motivo."""


def decir(texto):
    print(texto, flush=True)


# --------------------------------------------------------------------------- empaquetar

def reducir_origen(origen):
    """El JSON de origen con solo lo que la carga lee."""
    productos = []
    for item in origen.get('productos') or []:
        producto = {campo: item.get(campo) for campo in CAMPOS_PRODUCTO}
        producto['imagenes'] = [
            {campo: imagen.get(campo) for campo in CAMPOS_IMAGEN} if isinstance(imagen, dict) else imagen
            for imagen in item.get('imagenes') or []]
        producto['variantes'] = [{campo: variante.get(campo) for campo in CAMPOS_VARIANTE if campo in variante}
                                 for variante in item.get('variantes') or []]
        productos.append(producto)
    return {'productos': productos}


def fotos_nombradas(origen):
    """Rutas relativas de los archivos de imagen que el JSON nombra (sin repetir, sin direcciones web)."""
    rutas = []
    for item in origen.get('productos') or []:
        candidatas = [(imagen.get('archivo') if isinstance(imagen, dict) else imagen)
                      for imagen in item.get('imagenes') or []]
        candidatas += [variante.get('imagen') for variante in item.get('variantes') or []]
        for candidata in candidatas:
            ruta = str(candidata or '').strip()
            if ruta and '://' not in ruta and ruta not in rutas:
                rutas.append(ruta)
    return rutas


def huella_de(ruta):
    suma = hashlib.sha256()
    with open(ruta, 'rb') as archivo:
        for trozo in iter(lambda: archivo.read(1024 * 1024), b''):
            suma.update(trozo)
    return suma.hexdigest()


def empaquetar(carpeta, salida):
    """Arma ``salida`` (tar.gz) y ``salida.sha256``. Devuelve ``{productos, fotos, fotos_que_faltan, bytes, huella}``.
    """
    carpeta, salida = Path(carpeta).resolve(), Path(salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    with open(carpeta / NOMBRE_JSON, encoding='utf-8') as archivo:
        origen = reducir_origen(json.load(archivo))
    datos = json.dumps(origen, ensure_ascii=False).encode('utf-8')
    fotos = faltan = 0
    # Sin fecha en la cabecera: el mismo catálogo da siempre el mismo paquete (misma huella) y el servidor sabe que
    # ya lo cargó.
    with open(salida, 'wb') as crudo, gzip.GzipFile('', 'wb', 1, crudo, mtime=0) as comprimido, \
            tarfile.open(fileobj=comprimido, mode='w') as paquete:
        info = tarfile.TarInfo(NOMBRE_JSON)
        info.size, info.mode = len(datos), 0o600
        paquete.addfile(info, io.BytesIO(datos))
        for ruta in fotos_nombradas(origen):
            completa = (carpeta / ruta).resolve()
            if carpeta not in completa.parents or not completa.is_file():
                faltan += 1
                continue
            info = tarfile.TarInfo(ruta)
            info.size, info.mode = completa.stat().st_size, 0o600
            with open(completa, 'rb') as foto:
                paquete.addfile(info, foto)
            fotos += 1
    huella = huella_de(salida)
    Path(f'{salida}.sha256').write_text(huella + '\n', encoding='utf-8')
    return {'productos': len(origen['productos']), 'fotos': fotos, 'fotos_que_faltan': faltan,
            'bytes': salida.stat().st_size, 'huella': huella}


# --------------------------------------------------------------------------- de dónde sale el paquete

class PaqueteLocal:
    """Una carpeta con el paquete y su huella (pruebas y simulacros)."""

    def __init__(self, carpeta):
        self.carpeta = Path(carpeta)

    def huella(self):
        ruta = self.carpeta / f'{NOMBRE_PAQUETE}.sha256'
        return ruta.read_text(encoding='utf-8').strip() if ruta.is_file() else ''

    def bajar(self, destino):
        shutil.copyfile(self.carpeta / NOMBRE_PAQUETE, destino)


class PaqueteR2:
    """El paquete en el almacén privado (R2), con las credenciales de los respaldos."""

    def __init__(self, entorno):
        faltan = [n for n in ('R2_ENDPOINT', 'R2_BUCKET', 'R2_ACCESS_KEY_ID', 'R2_SECRET_ACCESS_KEY')
                  if not entorno.get(n)]
        if faltan:
            raise Aviso(f'faltan variables del almacén: {", ".join(faltan)}')
        import boto3  # noqa: PLC0415 (solo dentro del contenedor)
        from botocore.config import Config  # noqa: PLC0415
        self.cubo = entorno['R2_BUCKET']
        self.cliente = boto3.client(
            's3', endpoint_url=entorno['R2_ENDPOINT'], aws_access_key_id=entorno['R2_ACCESS_KEY_ID'],
            aws_secret_access_key=entorno['R2_SECRET_ACCESS_KEY'], region_name=entorno.get('R2_REGION') or 'auto',
            verify=(entorno.get('R2_VERIFY_TLS') or 'y').lower() not in ('n', 'no', '0', 'false'),
            config=Config(retries={'max_attempts': 5, 'mode': 'standard'}, connect_timeout=10, read_timeout=120,
                          request_checksum_calculation='when_required',
                          response_checksum_validation='when_required'))

    def huella(self):
        try:
            objeto = self.cliente.get_object(Bucket=self.cubo, Key=f'{PREFIJO_R2}{NOMBRE_PAQUETE}.sha256')
        except self.cliente.exceptions.NoSuchKey:
            return ''
        return objeto['Body'].read(200).decode('ascii', 'replace').strip()

    def bajar(self, destino):
        self.cliente.download_file(self.cubo, f'{PREFIJO_R2}{NOMBRE_PAQUETE}', str(destino))


def fuente_del_paquete(entorno):
    local = entorno.get('DCASA_CATALOGO_PAQUETE_LOCAL')
    return PaqueteLocal(local) if local else PaqueteR2(entorno)


# --------------------------------------------------------------------------- dentro del contenedor

def leer_configuracion(ruta):
    """``(parámetros de conexión, data_dir)`` del archivo de configuración de Odoo."""
    lector = configparser.ConfigParser(interpolation=None)
    if not lector.read(ruta, encoding='utf-8'):
        raise Aviso(f'no puedo leer la configuración de Odoo ({ruta})')
    opciones = lector['options']
    conexion = {'dbname': opciones.get('db_name'), 'host': opciones.get('db_host') or None,
                'port': opciones.get('db_port') or None, 'user': opciones.get('db_user') or None,
                'password': opciones.get('db_password') or None, 'connect_timeout': 10}
    if not conexion['dbname'] or conexion['dbname'] == 'False':
        raise Aviso('la configuración de Odoo no dice el nombre de la base')
    return ({k: v for k, v in conexion.items() if v not in (None, 'False')},
            opciones.get('data_dir') or '/var/lib/odoo/data')


def leer_estado(cursor):
    cursor.execute('SELECT value FROM ir_config_parameter WHERE key = %s', (PARAM_ESTADO,))
    fila = cursor.fetchone()
    try:
        estado = json.loads(fila[0]) if fila and fila[0] else {}
    except ValueError:
        estado = {}
    return estado if isinstance(estado, dict) else {}


def despertar_carga(cursor):
    """Pide a Odoo que corra ya la acción planificada de la carga. ``False`` si esta versión no la trae."""
    cursor.execute(
        "SELECT c.id FROM ir_model_data d JOIN ir_cron c ON c.id = d.res_id "
        "WHERE d.module = 'dcasa_catalogo' AND d.name = 'cron_carga_origen' AND d.model = 'ir.cron' AND c.active")
    fila = cursor.fetchone()
    if not fila:
        return False
    # Odoo la toma en su próxima pasada de acciones planificadas (como mucho un minuto después).
    cursor.execute("INSERT INTO ir_cron_trigger (cron_id, call_at) VALUES (%s, now() AT TIME ZONE 'UTC')", (fila[0],))
    return True


def preparar_carpeta(fuente, huella, carpeta):
    """Deja el paquete ``huella`` desempaquetado en ``carpeta`` (si ya está el mismo, no baja nada)."""
    carpeta = Path(carpeta)
    marca = carpeta / 'PAQUETE'
    if marca.is_file() and marca.read_text(encoding='utf-8').strip() == huella and (carpeta / NOMBRE_JSON).is_file():
        decir('· el paquete ya está en el disco: no se baja otra vez')
        return
    shutil.rmtree(carpeta, ignore_errors=True)
    carpeta.parent.mkdir(parents=True, exist_ok=True)
    libre = shutil.disk_usage(carpeta.parent).free
    if libre < ESPACIO_MINIMO:
        raise Aviso(f'poco espacio en el disco ({libre // (1024 * 1024)} MB libres): no se baja el paquete')
    temporal = carpeta.with_name(carpeta.name + '.bajando')
    shutil.rmtree(temporal, ignore_errors=True)
    temporal.mkdir(mode=0o700)
    try:
        archivo = temporal / NOMBRE_PAQUETE
        inicio = time.monotonic()
        fuente.bajar(archivo)
        if huella_de(archivo) != huella:
            raise Aviso('el paquete bajado no coincide con su huella: no se usa')
        with tarfile.open(archivo, 'r:gz') as paquete:
            paquete.extractall(temporal, filter='data')   # sin rutas fuera de la carpeta, enlaces ni permisos raros
        tamano = archivo.stat().st_size
        archivo.unlink()
        if not (temporal / NOMBRE_JSON).is_file():
            raise Aviso(f'el paquete no trae {NOMBRE_JSON}')
        temporal.rename(carpeta)
        marca.write_text(huella + '\n', encoding='utf-8')   # lo último: sin esta marca Odoo no toca la carpeta
        decir(f'· paquete bajado y comprobado: {tamano // (1024 * 1024)} MB en {time.monotonic() - inicio:.0f} s')
    finally:
        shutil.rmtree(temporal, ignore_errors=True)


def escribir_entero(ruta, texto):
    """Escribe ``ruta`` de una vez (temporal + cambio de nombre): Odoo nunca lee el archivo a medio escribir."""
    temporal = ruta.with_name(ruta.name + '.nuevo')
    temporal.write_text(texto, encoding='utf-8')
    os.replace(temporal, ruta)


def linea_final(estado, motivo=''):
    """La última línea de la salida: el estado y SOLO conteos (las listas de referencias se quedan en Odoo, en el
    parámetro ``dcasa_catalogo.carga_origen``). Corta: el borde solo guarda los últimos 2000 caracteres de la salida."""
    resumen = {clave: (len(valor) if isinstance(valor, (list, dict)) else valor)
               for clave, valor in (estado.get('resumen') or {}).items()
               if isinstance(valor, (int, float, list, dict)) and not isinstance(valor, bool)}
    datos = {'estado': estado.get('estado') or 'sin_empezar', 'avance': f"{estado.get('siguiente', 0)}/"
             f"{estado.get('total', 0)}", 'resumen': resumen}
    if isinstance(estado.get('existencias_de_prueba'), int):
        datos['existencias_de_prueba'] = estado['existencias_de_prueba']
    if estado.get('detalle'):
        datos['detalle'] = str(estado['detalle'])[:80]
    if motivo:
        datos['motivo'] = motivo[:200]
    return f"CATALOGO {datos['estado']} {json.dumps(datos, ensure_ascii=False)}"


def esperar_carga(conexion, pedido, espera_s, pausa_s=5, quieto_s=120):
    """Mira el avance hasta que el pedido termine o pase ``espera_s``. Devuelve el último estado leído.

    Si el avance lleva ``quieto_s`` sin moverse (Odoo se reinició a media carga), vuelve a despertar la carga."""
    limite = time.monotonic() + espera_s
    anterior = None
    movido = time.monotonic()
    while True:
        with conexion.cursor() as cursor:
            estado = leer_estado(cursor)
            nuestro = estado.get('pedido') == pedido
            if nuestro and estado.get('siguiente') != anterior:
                anterior = estado.get('siguiente')
                movido = time.monotonic()
                decir(f"· {anterior}/{estado.get('total')} productos del catálogo recorridos")
            elif time.monotonic() - movido > quieto_s:
                movido = time.monotonic()
                despertar_carga(cursor)
        conexion.commit()
        if nuestro and estado.get('estado') in ('completo', 'error'):
            return estado
        if time.monotonic() >= limite:
            return estado if nuestro else {'estado': 'en_curso', 'detalle': 'Odoo todavía no tomó el pedido'}
        time.sleep(pausa_s)


def cargar_en_contenedor(entorno):
    parametros, data_dir = leer_configuracion(entorno.get('ODOO_RC') or '/var/lib/odoo/odoo.conf')
    carpeta = entorno.get('DCASA_CATALOGO_ORIGEN_DIR') or os.path.join(data_dir, 'catalogo_origen')
    fuente = fuente_del_paquete(entorno)
    huella = fuente.huella()
    if len(huella) != 64 or any(c not in '0123456789abcdef' for c in huella):
        decir(linea_final({'estado': 'error'}, 'no hay ningún paquete del catálogo en el almacén (súbelo primero)'))
        return SALIDA_ERROR
    import psycopg2  # noqa: PLC0415 (solo dentro del contenedor, y solo cuando ya hay paquete que cargar)
    conexion = psycopg2.connect(**parametros)
    try:
        with conexion.cursor() as cursor:
            estado = leer_estado(cursor)
        conexion.rollback()
        if estado.get('paquete') == huella and estado.get('estado') == 'completo':
            decir('· este mismo paquete ya se cargó completo: no se repite')
            decir(linea_final(estado))
            return SALIDA_COMPLETO
        preparar_carpeta(fuente, huella, carpeta)
        pedido = uuid.uuid4().hex
        escribir_entero(Path(carpeta, 'PEDIDO'), pedido + '\n')
        with conexion.cursor() as cursor:
            despierta = despertar_carga(cursor)
        conexion.commit()
        if not despierta:
            shutil.rmtree(carpeta, ignore_errors=True)
            decir(linea_final({'estado': 'error'}, 'esta versión del servidor no trae la carga del catálogo: '
                                                   'hay que desplegar primero la versión que la trae'))
            return SALIDA_ERROR
        estado = esperar_carga(conexion, pedido, int(entorno.get('DCASA_CATALOGO_ESPERA_S') or 600))
    finally:
        conexion.close()
    decir(linea_final(estado))
    if estado.get('estado') == 'completo':
        return SALIDA_COMPLETO
    return SALIDA_ERROR if estado.get('estado') == 'error' else SALIDA_SIGUE


def main(argumentos, entorno):
    if argumentos[:1] == ['empaquetar'] and len(argumentos) == 3:
        hecho = empaquetar(argumentos[1], argumentos[2])
        decir(f"Paquete del catálogo: {hecho['productos']} productos, {hecho['fotos']} fotos "
              f"({hecho['fotos_que_faltan']} nombradas que no están), {hecho['bytes'] // (1024 * 1024)} MB, "
              f"huella {hecho['huella'][:12]}…")
        return 0
    if argumentos:
        decir(__doc__)
        return 2
    try:
        return cargar_en_contenedor(entorno)
    except Aviso as aviso:
        decir(linea_final({'estado': 'error'}, str(aviso)))
        return SALIDA_ERROR
    except Exception as error:   # noqa: BLE001 (hacia fuera solo sale la clase del fallo: su texto podría traer datos)
        decir(linea_final({'estado': 'error'}, f'fallo inesperado ({type(error).__name__})'))
        return SALIDA_ERROR


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:], os.environ))
