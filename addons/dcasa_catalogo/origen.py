"""Cargador del catálogo de la tienda desde el JSON de origen (el del proveedor), sin tocar el formato interno.

El JSON de origen trae ``productos[]`` con: ``producto_id, sku, nombre, tipo (SIMPLE|VARIABLE), descripcion_html,
categoria, precio_sugerido, costo_proveedor, stock_total, imagenes, variantes``. Forma REAL (confirmada):

* ``imagenes`` es una lista de objetos; la ruta está en ``archivo`` (relativa a la carpeta del catálogo), con ``rol``
  (``principal``, ``galeria`` o ``icono_descripcion``), ``orden`` y ``estado``.
* ``variantes[]`` (solo en los VARIABLE) trae ``variante_id``, ``sku_variante``, ``precio_sugerido``,
  ``costo_proveedor`` y ``atributos`` como lista ``[{"nombre": "COLOR", "valor": "ROJO"}]`` (una o dos opciones).
* Los productos sin ``sku`` (34 de 183) y las variantes de esos productos (``sku_variante`` = «-0», «-1»…) reciben una
  referencia propia estable: ``DRP-<producto_id>`` y ``DRP-<producto_id>-<variante_id>``.

Reglas de la tienda para esta carga (la persona dueña las dijo; no se cambian a ojo):

* Los productos entran **sin publicar**, salvo que se pida ``publicar``: entonces se publica el que tiene precio de
  venta y recibe su foto principal.
* **Sin existencias**: ``stock_total`` y el stock de cada variante se ignoran; el inventario se cuenta en Odoo.
* Tres precios por variante (decisión de la persona dueña, 2026-11-29):
  - **Costo** (``standard_price``, lo que cuesta cada unidad puesta en Panamá): **queda vacío**; lo llena Gerencia.
  - **Precio para revendedores** (``dcasa_precio_revendedor``): sale del ``costo_proveedor`` del origen (el precio de
    Dropi a revendedores, NO el costo de la tienda), por variante o del producto; con solo ``costo_min`` y ``costo_max``
    distintos no se adivina (queda vacío y se anota en el resumen).
  - **Precio de venta** (el público): sale de ``precio_sugerido`` (PENDIENTE: la persona confirma que es el público).
  Sin precio de venta el producto no se crea (el precio no se inventa) y queda en el resumen.
* A las descripciones se les quitan los correos (y los enlaces ``mailto:``) y el HTML se limpia.
* Categorías: Belleza, Hogar, Salud y Otro. Sin categoría o con una desconocida queda en Otro y se anota en el resumen.
  En la tienda, el producto que está en ``data/categorias_tienda.json`` va a la suya (Fajas, Cuidado de la piel…).
* Las fotos se leen de una carpeta local (``archivo``). Los iconos de la descripción no son fotos; una imagen sin
  archivo o una dirección web no se descarga: se anota como pendiente.
* Dos opciones por variante (color y talla) son dos atributos; la combinación que el origen no trae se crea y se
  **archiva**, así no se puede vender. Si dos opciones repiten lo mismo (una por variante) se juntan en una.

Es idempotente: se apoya en ``catalogo.cargar_catalogo`` (lo que ya existe no se toca).
"""
import base64
import logging
import math
import os
import re
import unicodedata

from odoo.tools import html_sanitize

from .catalogo import CATEGORIA_INTERNA, cargar_catalogo, xmlid_de
from .categorias_tienda import categoria_de_tienda
from .depuracion import depurar_descripciones

_logger = logging.getLogger(__name__)

PREFIJO_CLAVE = 'midapty-'
ATRIBUTO_POR_DEFECTO = 'Opción'
_CORREO = re.compile(r'[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}')
_ENLACE_CORREO = re.compile(r'<a\b[^>]*href\s*=\s*["\']mailto:[^"\']*["\'][^>]*>.*?</a>', re.I | re.S)


def _sin_acentos(texto):
    return ''.join(c for c in unicodedata.normalize('NFD', texto or '') if unicodedata.category(c) != 'Mn')


def clave_de_categoria(texto):
    """«Belleza», «hogar y cocina»… → ``belleza``, ``hogar``, ``salud`` u ``otro`` (sin categoría: otro)."""
    base = _sin_acentos(str(texto or '')).strip().lower()
    for clave in ('belleza', 'hogar', 'salud'):
        if re.match(rf'{clave}(?:[\s/,]|$)', base):
            return clave
    return 'otro'


def limpiar_descripcion(html):
    """HTML de la descripción sin correos ni enlaces ``mailto:``, y sanitizado. Vacío → ``False``."""
    if not html or not str(html).strip():
        return False
    limpio = _CORREO.sub('', _ENLACE_CORREO.sub('', str(html)))
    limpio = html_sanitize(limpio)
    return limpio if re.sub(r'<[^>]*>|\s|&nbsp;', '', limpio) else False


def _precio(valor):
    try:
        precio = float(valor)
    except (TypeError, ValueError):
        return None
    return precio if math.isfinite(precio) and precio > 0 else None   # «inf» y «nan» no son un precio


def _revendedor(variante, item, resumen, referencia):
    """Precio para revendedores de una variante: el suyo, el del producto o ``costo_min == costo_max``; si no, vacío."""
    for fuente in (variante, item):
        precio = _precio(fuente.get('costo_proveedor'))
        if precio:
            return precio
    minimo, maximo = _precio(item.get('costo_min')), _precio(item.get('costo_max'))
    if minimo and minimo == maximo:
        return minimo
    if minimo or maximo:
        resumen['revendedor_sin_valor_unico'].append(referencia)
    return None


# Nombre del atributo en el origen (sin acentos, en mayúsculas) → nombre único en la tienda.
# «TALLA Y COLOR» trae colores.
# «Tamaño» se evita a propósito: ese atributo ya lo usan los combos con sus valores fijos (reglas.TAMANOS).
ALIAS_ATRIBUTO = {
    'COLOR': 'Color', 'COLORES': 'Color', 'TALLA Y COLOR': 'Color',
    'TALLA': 'Talla', 'TALLAS': 'Talla', 'SIZE': 'Talla',
    'MEDIDA': 'Medida', 'MEDIDAS': 'Medida', 'TAMANO': 'Medida',
}


def _texto(valor):
    return re.sub(r'\s+', ' ', str(valor if valor is not None else '')).strip()


def nombre_de_atributo(texto):
    """``TALLAS`` → ``Talla``, ``color`` → ``Color``; lo que no tiene alias queda en minúscula con inicial grande."""
    limpio = _texto(texto)
    return ALIAS_ATRIBUTO.get(_sin_acentos(limpio).upper()) or limpio.capitalize() or ATRIBUTO_POR_DEFECTO


def _pares_de(variante):
    """Opciones de una variante como lista de ``(nombre crudo, valor)``.

    En el archivo real ``atributos`` es una lista ``[{"nombre": "COLOR", "valor": "ROJO"}]``; también se acepta un
    diccionario ``{"Color": "Rojo"}`` y, sin ninguno de los dos, ``nombre``.
    """
    atributos = variante.get('atributos')
    if isinstance(atributos, list):
        pares = [(a.get('nombre'), a.get('valor')) for a in atributos if isinstance(a, dict)]
    elif isinstance(atributos, dict):
        pares = list(atributos.items())
    else:
        pares = []
    pares = [(nombre, _texto(valor)) for nombre, valor in pares if _texto(valor)]
    return pares or [(ATRIBUTO_POR_DEFECTO, _texto(variante.get('nombre')))]


def _opciones_del_producto(crudas, referencia, resumen):
    """Opciones de cada variante del producto: ``(nombres, [{nombre: valor}, …])``.

    Los nombres se unifican (``nombre_de_atributo``). Si dos opciones de una variante acaban con el mismo nombre se
    dejan con el suyo. Si cada opción trae un valor distinto en cada variante (una opción repite a la otra, p. ej.
    «Tono» y «Tone»), se juntan en una sola («A / B»): si no, saldrían combinaciones que no existen.
    """
    pares = [_pares_de(v) for v in crudas]
    normalizados = [[(nombre_de_atributo(n), valor) for n, valor in fila] for fila in pares]
    if any(len({n for n, _ in fila}) != len(fila) for fila in normalizados):
        normalizados = [[(_texto(n).capitalize() or ATRIBUTO_POR_DEFECTO, valor) for n, valor in fila]
                        for fila in pares]
    nombres = [n for n, _ in normalizados[0]]
    filas = []
    for fila in normalizados:
        if sorted(n for n, _ in fila) != sorted(nombres):
            raise ValueError(f'producto «{referencia}»: las variantes no traen las mismas opciones')
        filas.append(dict(fila))
    if len(nombres) > 1 and all(len({f[n].lower() for f in filas}) == len(filas) for n in nombres):
        filas = [{nombres[0]: ' / '.join(f[n] for n in nombres)} for f in filas]
        resumen['opciones_unidas'].append(referencia)
        nombres = nombres[:1]
    return nombres, filas


def _rutas_de_fotos(item, resumen, referencia):
    """Rutas de las fotos del producto, la principal primero, sin repetir.

    ``imagenes`` es una lista de objetos con la ruta en ``archivo`` (también se acepta un texto suelto). Los iconos
    incrustados en la descripción (``rol`` = ``icono_descripcion``, de 32 a 65 píxeles) no son fotos del producto. Una
    imagen sin archivo (``estado`` distinto de ``OK``) se anota.
    """
    fotos = []
    for n, imagen in enumerate(item.get('imagenes') or [], start=1):
        if isinstance(imagen, str):
            fotos.append((1, n, imagen))
            continue
        if not isinstance(imagen, dict):
            continue
        if imagen.get('rol') == 'icono_descripcion':
            resumen['iconos_omitidos'] += 1
            continue
        ruta = str(imagen.get('archivo') or '').strip()   # sin tocar los espacios de adentro: son del nombre
        if not ruta or str(imagen.get('estado') or 'OK').upper() != 'OK':
            resumen['fotos_sin_archivo'].append(referencia)
            continue
        fotos.append((0 if imagen.get('rol') == 'principal' else 1, imagen.get('orden') or n, ruta))
    rutas = []
    for _, _, ruta in sorted(fotos, key=lambda f: f[:2]):
        if ruta in rutas:
            resumen['fotos_repetidas'] += 1
        else:
            rutas.append(ruta)
    return rutas


def _a_perdida(precio, costo):
    """Precio de venta menor o igual al costo del proveedor: casi seguro un error del origen (no se inventa otro)."""
    return bool(precio and costo and precio <= costo)


def _codigo(candidato, usados, propio, resumen, referencia):
    """El código de una variante: el del origen si sirve y no está repetido; si no, la referencia propia ``DRP-…``."""
    candidato = _texto(candidato)
    if candidato and not candidato.startswith('-') and candidato not in usados:
        usados.add(candidato)
        return candidato
    if candidato and not candidato.startswith('-'):
        resumen['codigo_repetido'].append(f'{referencia}: {candidato}')
    usados.add(propio)
    return propio


def _variantes_de(item, referencia, variable, resumen, usados):
    """Variantes del producto en el formato interno (sin existencias ni costo).

    Sin código en el origen (o con uno repetido) reciben una referencia propia estable: ``DRP-<producto_id>`` para un
    producto simple y ``DRP-<producto_id>-<variante_id>`` para cada variante. Devuelve ``(variantes, atributos)``.
    """
    crudas = item.get('variantes') or []
    variantes = []
    if variable:
        nombres, filas = _opciones_del_producto(crudas, referencia, resumen)
        for n, (v, valores) in enumerate(zip(crudas, filas, strict=True), start=1):
            propio = f'DRP-{referencia}-{v.get("variante_id") or n}'
            codigo = _codigo(v.get('sku_variante') or v.get('sku'), usados, propio, resumen, referencia)
            if codigo == propio:
                resumen['referencia_propia'].append(codigo)
            precio = _precio(v.get('precio_sugerido')) or _precio(item.get('precio_sugerido'))
            variantes.append({
                'valores': valores, 'codigo': codigo, 'precio': precio,
                'precio_revendedor': _revendedor(v, item, resumen, f'{referencia}#{n}'),
                'foto_origen': (v.get('imagen') or None),
                'archivada': _a_perdida(precio, _precio(v.get('costo_proveedor'))),
            })
            if variantes[-1]['archivada']:
                resumen['revisar_precio'].append(codigo)
        return variantes, nombres
    unica = crudas[0] if crudas else {}
    propio = f'DRP-{referencia}'
    codigo = _codigo(item.get('sku') or unica.get('sku_variante') or unica.get('sku'), usados, propio, resumen,
                     referencia)
    if codigo == propio:
        resumen['referencia_propia'].append(codigo)
    precio = _precio(unica.get('precio_sugerido')) or _precio(item.get('precio_sugerido'))
    variantes.append({
        'codigo': codigo, 'precio': precio,
        'precio_revendedor': _revendedor(unica, item, resumen, referencia),
        'foto_origen': (unica.get('imagen') or None),
        'archivada': _a_perdida(precio, _precio(unica.get('costo_proveedor')) or _precio(item.get('costo_proveedor'))),
    })
    if variantes[-1]['archivada']:
        resumen['revisar_precio'].append(codigo)
    return variantes, []


def _combinaciones_faltantes(nombres, variantes):
    """Cuántas combinaciones de opciones no vienen en el origen (p. ej. Rojo en S, M y L, pero Azul solo en S y M)."""
    if len(nombres) < 2:
        return 0
    total = 1
    for nombre in nombres:
        total *= len({v['valores'][nombre].lower() for v in variantes})
    return total - len(variantes)


def _precio_por_opcion(nombres, variantes):
    """``{(opción, valor en minúscula): precio de más}`` si el precio solo depende de UNA opción; si no, ``None``.

    La tienda suma ``price_extra`` por valor: con varias opciones solo se puede igualar el precio exacto de cada
    variante cuando lo decide una sola opción (p. ej. la talla). El precio base es el más bajo."""
    vendibles = [v for v in variantes if not v['archivada']] or variantes   # la que vende a pérdida no cuenta
    base = min(v['precio'] for v in vendibles)
    for nombre in nombres:
        por_valor = {}
        if all(por_valor.setdefault(v['valores'][nombre].lower(), v['precio']) == v['precio'] for v in vendibles):
            return {(nombre, valor): precio - base for valor, precio in por_valor.items()}
    return None


def _registrar_opciones(producto, referencia, nombres, variantes, atributos, resumen):
    """Pone las opciones del producto variable en el catálogo interno y anota las combinaciones que faltan."""
    for nombre_atributo in nombres:
        valores = atributos.setdefault(nombre_atributo, [])
        for v in variantes:
            valor = v['valores'][nombre_atributo]
            if valor.lower() not in {x.lower() for x in valores}:
                valores.append(valor)
    combinaciones = [tuple(v['valores'][n].lower() for n in nombres) for v in variantes]
    if len(set(combinaciones)) != len(combinaciones):
        raise ValueError(f'producto «{referencia}»: dos variantes con las mismas opciones')
    if len(nombres) == 1:
        producto['atributo'] = nombres[0]
    else:
        producto['atributos_producto'] = nombres
    faltan = _combinaciones_faltantes(nombres, variantes)
    if faltan:
        resumen['combinacion_faltante'][referencia] = faltan


def _dato_de(variante, nombres):
    """La variante en el formato interno: ``valor`` si hay una sola opción, ``valores`` si hay varias."""
    dato = {'codigo': variante['codigo'], 'precio': variante['precio'],
            'precio_revendedor': variante['precio_revendedor'], 'foto_origen': variante['foto_origen']}
    if variante.get('archivada'):
        dato['archivada'] = True   # vende a pérdida según el origen: se carga archivada, la dueña revisa el precio
    if len(nombres) == 1:
        dato['valor'] = variante['valores'][nombres[0]]
    elif nombres:
        dato['valores'] = variante['valores']
    return dato


def convertir_origen(origen):
    """JSON de origen → ``(catalogo interno, resumen)``. Sin tocar la base: solo traduce y cuenta lo que no entra."""
    resumen = {'sin_precio': [], 'sin_categoria': [], 'sin_codigo': [], 'sin_nombre': [], 'correos_quitados': 0,
               'revendedor_sin_valor_unico': [], 'clave_repetida': [], 'referencia_propia': [],
               'codigo_repetido': [], 'opciones_unidas': [], 'combinacion_faltante': {}, 'precio_no_representable': [],
               'revisar_precio': [],
               'iconos_omitidos': 0, 'fotos_repetidas': 0, 'fotos_sin_archivo': []}
    atributos = {}
    productos = []
    vistos = {}   # xmlid -> referencia del primer producto que lo usó
    usados = set()   # códigos ya asignados (no se repiten entre productos)
    for orden, item in enumerate(origen.get('productos') or [], start=1):
        referencia = str(item.get('producto_id') or item.get('sku') or orden)
        nombre = (item.get('nombre') or '').strip()
        crudas = item.get('variantes') or []
        variable = str(item.get('tipo') or '').upper() == 'VARIABLE' and len(crudas) > 1
        if not nombre:
            resumen['sin_nombre'].append(referencia)
            continue
        xmlid = xmlid_de(PREFIJO_CLAVE + referencia)
        if xmlid in vistos:
            # Dos productos distintos darían la misma ficha en Odoo: el segundo no se carga, y se dice cuál.
            resumen['clave_repetida'].append(f'{referencia} (igual que {vistos[xmlid]})')
            continue
        variantes, nombres = _variantes_de(item, referencia, variable, resumen, usados)
        if any(v['precio'] is None for v in variantes):
            resumen['sin_precio'].append(referencia)
            continue
        extras = _precio_por_opcion(nombres, variantes) if variable else {}
        if extras is None:
            resumen['precio_no_representable'].append(referencia)
            continue
        vistos[xmlid] = referencia
        texto_categoria = item.get('categoria')
        categoria = clave_de_categoria(texto_categoria)
        if categoria == 'otro' and _sin_acentos(str(texto_categoria or '')).strip().lower() not in ('otro', 'otros'):
            resumen['sin_categoria'].append(referencia)
        descripcion = limpiar_descripcion(item.get('descripcion_html'))
        resumen['correos_quitados'] += int(bool(_CORREO.search(str(item.get('descripcion_html') or ''))))
        producto = {
            'clave': PREFIJO_CLAVE + referencia, 'nombre': nombre, 'categoria': categoria, 'orden': orden,
            'descripcion_html': descripcion or None, 'fotos_origen': _rutas_de_fotos(item, resumen, referencia),
            'variantes': [],
        }
        if de_tienda := categoria_de_tienda(referencia):
            producto['categoria_tienda'] = de_tienda
        if variable:
            _registrar_opciones(producto, referencia, nombres, variantes, atributos, resumen)
        producto['variantes'] = [_dato_de(v, nombres) for v in variantes]   # sin «existencias» ni costo, a propósito
        productos.append(producto)
    catalogo = {'fuente': 'catálogo del proveedor de la tienda (carga sin existencias)', 'atributos': atributos,
                'productos': productos}
    return catalogo, resumen


def _bytes_de_foto(carpeta, nombre):
    """Bytes (base64) del archivo ``nombre`` dentro de ``carpeta``; ``None`` si es una dirección web o no existe."""
    nombre = str(nombre or '').strip()
    if not nombre or re.match(r'^[a-z]+://', nombre, re.I) or not carpeta:
        return None
    try:
        base = os.path.realpath(carpeta)
        ruta = os.path.realpath(os.path.join(base, nombre))
        if os.path.commonpath([base, ruta]) != base or not os.path.isfile(ruta):
            return None
        with open(ruta, 'rb') as archivo:
            return base64.b64encode(archivo.read())
    except (ValueError, OSError):    # un nombre con carácter nulo o demasiado largo: queda pendiente, no falla la carga
        return None


def _crear_foto(env, plantilla, orden, nombre, datos):
    """Una foto de más de la galería del producto (queda como adjunto de producto). ``False`` si Odoo no la acepta."""
    try:
        with env.cr.savepoint():
            env['product.image'].create({
                'name': f'{plantilla.name} {orden}', 'product_tmpl_id': plantilla.id, 'sequence': orden,
                'image_1920': datos})
    except Exception:   # noqa: BLE001 (una imagen dañada no detiene la carga: queda pendiente)
        _logger.warning('Catálogo: la foto «%s» no se pudo guardar.', nombre)
        return False
    return True


def _poner_foto_principal(plantilla, datos, publicar, resumen):
    """La foto principal del producto (y, con ``publicar``, lo publica). ``False`` si Odoo no la acepta."""
    try:
        with plantilla.env.cr.savepoint():
            plantilla.image_1920 = datos
            plantilla.flush_recordset(['image_1920'])
    except Exception:   # noqa: BLE001 (una imagen dañada no detiene la carga: queda pendiente)
        return False
    resumen['fotos_puestas'] += 1
    if publicar and not plantilla.is_published and plantilla.product_variant_ids:
        plantilla.is_published = True
        resumen['publicados'] += 1
    return True


def poner_fotos_origen(env, catalogo, carpeta, resumen, publicar=False):
    """Las fotos de la carpeta en los productos que no tienen (la primera es la principal).

    Con ``publicar``, el producto que recibe su foto principal se publica (la regla de la tienda: sin foto no se
    publica). Sin ``publicar`` no se publica nada.
    """
    for campo in ('fotos_puestas', 'fotos_galeria', 'publicados'):
        resumen.setdefault(campo, 0)
    resumen.setdefault('fotos_pendientes', [])
    for item in catalogo['productos']:
        plantilla = env.ref(f'dcasa_catalogo.{xmlid_de(item["clave"])}', raise_if_not_found=False)
        if not plantilla:
            continue
        fotos = []
        for nombre in item['fotos_origen']:
            datos = _bytes_de_foto(carpeta, nombre)
            if datos:
                fotos.append((nombre, datos))
            else:
                resumen['fotos_pendientes'].append(f'{item["clave"]}: {nombre}')
        # Un producto que ya tenía su foto principal ya pasó por aquí (o la puso una persona): no se le agrega nada.
        # Sin esto, repetir la carga metía la foto principal otra vez, como galería, en los productos de una sola foto.
        tenia_principal = bool(plantilla.image_1920)
        while fotos and not plantilla.image_1920:
            nombre, datos = fotos.pop(0)
            if _poner_foto_principal(plantilla, datos, publicar, resumen):
                continue
            _logger.warning('Catálogo: la foto «%s» no se pudo guardar.', nombre)
            resumen['fotos_pendientes'].append(f'{item["clave"]}: {nombre}')
        if fotos and not tenia_principal and not plantilla.product_template_image_ids:
            for orden, (nombre, datos) in enumerate(fotos, start=1):
                if _crear_foto(env, plantilla, orden, nombre, datos):
                    resumen['fotos_galeria'] += 1
                else:
                    resumen['fotos_pendientes'].append(f'{item["clave"]}: {nombre}')
        _poner_fotos_de_variantes(plantilla, item, carpeta)


def _poner_fotos_de_variantes(plantilla, item, carpeta):
    """La foto propia de cada variante, si el origen la trae (el archivo real no trae ninguna)."""
    variantes = plantilla.with_context(active_test=False).product_variant_ids
    for dato in item['variantes']:
        datos = _bytes_de_foto(carpeta, dato.get('foto_origen'))
        variante = variantes.filtered(lambda v, c=dato['codigo']: v.default_code == c)[:1]
        if datos and variante and not variante.image_variant_1920:
            variante.image_variant_1920 = datos


def nuevo_resumen_de_carga():
    """Contadores de una carga por partes (``cargar_parte``); solo conteos y referencias, nunca precios."""
    return {'creados': 0, 'fotos_puestas': 0, 'fotos_galeria': 0, 'publicados': 0, 'fotos_pendientes': [],
            'textos_limpiados': 0}


def cargar_parte(env, catalogo, carpeta_fotos, resumen, desde, cuantos, publicar=False, depurar=True):
    """Carga ``cuantos`` productos del catálogo YA convertido (``convertir_origen``) a partir de ``desde``.

    Es la misma carga de ``cargar_origen`` hecha por trozos, para que quien llama pueda confirmar (``commit``) cada
    trozo: una carga larga que se corta sigue donde quedó y no empieza de cero. Cada producto queda completo en su
    trozo (ficha, variantes, fotos y descripción limpia). Repetir un trozo no duplica nada. Devuelve cuántos
    productos del catálogo recorrió (0 = ya no quedan)."""
    productos = catalogo['productos'][desde:desde + cuantos]
    if not productos:
        return 0
    parte = dict(catalogo, productos=productos)
    resumen['creados'] += cargar_catalogo(env, parte)
    poner_fotos_origen(env, parte, carpeta_fotos, resumen, publicar)
    if depurar:
        plantillas = env['product.template'].with_context(active_test=False)
        for item in productos:
            plantillas |= env.ref(f'dcasa_catalogo.{xmlid_de(item["clave"])}', raise_if_not_found=False) or plantillas
        if plantillas:
            resumen['textos_limpiados'] += depurar_descripciones(env, carpeta_fotos, plantillas)['limpiados']
    return len(productos)


def cargar_origen(env, origen, carpeta_fotos=None, publicar=False, depurar=True):
    """Carga el JSON de origen: productos nuevos, sin existencias y sin costo. Devuelve el resumen.

    Sin ``publicar`` (lo de siempre) entran sin publicar; con ``publicar``, los que reciben su foto principal.
    ``depurar`` (por defecto sí): quita de las descripciones los textos del proveedor (DROPI, «al mayor», correos,
    políticas) y arregla o quita las imágenes de ruta relativa; queda registrado y es reversible
    (``depuracion.py``). Así lo que sale en la tienda nunca trae lo del proveedor."""
    catalogo, resumen = convertir_origen(origen)
    resumen['creados'] = cargar_catalogo(env, catalogo)
    poner_fotos_origen(env, catalogo, carpeta_fotos, resumen, publicar)
    if depurar:
        resumen['depuracion'] = depurar_descripciones(env, carpeta_fotos)
    _logger.info('Catálogo de origen: %s', {k: (v if not isinstance(v, list) else len(v)) for k, v in resumen.items()})
    return resumen


__all__ = ['CATEGORIA_INTERNA', 'cargar_origen', 'cargar_parte', 'clave_de_categoria', 'convertir_origen',
           'limpiar_descripcion', 'nuevo_resumen_de_carga']
