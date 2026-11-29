"""Cargador del catálogo de Tommalo desde el JSON de origen (el del proveedor), sin tocar el formato interno.

El JSON de origen trae ``productos[]`` con: ``producto_id, sku, nombre, tipo (SIMPLE|VARIABLE), descripcion_html,
categoria, precio_sugerido, stock_total, imagenes, variantes``. Cada variante puede traer ``sku`` (o ``variante_id``),
``precio_sugerido``, ``imagen`` y su opción como ``atributos`` (``{"Color": "Rojo"}``) o como ``nombre``.
(Las variantes no estaban descritas en el encargo: esa forma es la que se supone y se confirma con el archivo real.)

Reglas de Tommalo para esta carga (la persona dueña las dijo; no se cambian a ojo):

* Los productos entran **sin publicar** (se publican desde Odoo cuando alguien los revise).
* **Sin existencias**: ``stock_total`` y el stock de cada variante se ignoran; el inventario se cuenta en Odoo.
* Tres precios por variante (decisión de la persona dueña, 2026-11-29):
  - **Costo** (``standard_price``, lo que cuesta cada unidad puesta en Panamá): **queda vacío**; lo llena Gerencia.
  - **Precio para revendedores** (``dcasa_precio_revendedor``): sale del ``costo_proveedor`` del origen (el precio de
    Dropi a revendedores, NO el costo de Tommalo), por variante o del producto; con solo ``costo_min`` y ``costo_max``
    distintos no se adivina (queda vacío y se anota en el resumen).
  - **Precio de venta** (el público): sale de ``precio_sugerido`` (PENDIENTE: la persona confirma que es el público).
  Sin precio de venta el producto no se crea (el precio no se inventa) y queda en el resumen.
* A las descripciones se les quitan los correos (y los enlaces ``mailto:``) y el HTML se limpia.
* Categorías: Belleza, Hogar, Salud y Otro. Sin categoría o con una desconocida queda en Otro y se anota en el resumen.
* Las fotos se leen de una carpeta local (``imagenes`` son nombres de archivo). Una dirección web no se descarga: se
  anota como pendiente.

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

_logger = logging.getLogger(__name__)

PREFIJO_CLAVE = 'tommalo-'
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


def _opcion(variante):
    """``(atributo, valor)`` de una variante: ``atributos`` (uno o varios, juntos en «Opción») o ``nombre``."""
    atributos = variante.get('atributos')
    if isinstance(atributos, dict) and atributos:
        if len(atributos) == 1:
            nombre, valor = next(iter(atributos.items()))
            return str(nombre).strip(), str(valor).strip()
        return ATRIBUTO_POR_DEFECTO, ' / '.join(str(v).strip() for v in atributos.values())
    return ATRIBUTO_POR_DEFECTO, str(variante.get('nombre') or '').strip()


def _variantes_de(item, referencia, variable, resumen):
    """Variantes del producto en el formato interno (sin existencias ni costo); sin código se anotan."""
    sku = str(item.get('sku') or '').strip()
    crudas = item.get('variantes') or []
    variantes = []
    if variable:
        for n, v in enumerate(crudas, start=1):
            atributo, valor = _opcion(v)
            codigo = str(v.get('sku') or v.get('variante_id') or '').strip()
            if not codigo:
                resumen['sin_codigo'].append(f'{referencia}#{n}')
                continue
            variantes.append({
                'valor': valor or codigo, 'codigo': codigo, 'atributo': atributo,
                'precio': _precio(v.get('precio_sugerido')) or _precio(item.get('precio_sugerido')),
                'precio_revendedor': _revendedor(v, item, resumen, f'{referencia}#{n}'),
                'foto_origen': (v.get('imagen') or None),
            })
        return variantes
    unica = crudas[0] if crudas else {}
    codigo = sku or str(unica.get('sku') or unica.get('variante_id') or '').strip()
    if not codigo:
        resumen['sin_codigo'].append(referencia)
        return variantes
    variantes.append({
        'codigo': codigo,
        'precio': _precio(unica.get('precio_sugerido')) or _precio(item.get('precio_sugerido')),
        'precio_revendedor': _revendedor(unica, item, resumen, referencia),
        'foto_origen': (unica.get('imagen') or None),
    })
    return variantes


def convertir_origen(origen):
    """JSON de origen → ``(catalogo interno, resumen)``. Sin tocar la base: solo traduce y cuenta lo que no entra."""
    resumen = {'sin_precio': [], 'sin_categoria': [], 'sin_codigo': [], 'correos_quitados': 0,
               'revendedor_sin_valor_unico': [], 'clave_repetida': []}
    atributos = {}
    productos = []
    vistos = {}   # xmlid -> referencia del primer producto que lo usó
    for orden, item in enumerate(origen.get('productos') or [], start=1):
        referencia = str(item.get('producto_id') or item.get('sku') or orden)
        nombre = (item.get('nombre') or '').strip()
        crudas = item.get('variantes') or []
        variable = str(item.get('tipo') or '').upper() == 'VARIABLE' and len(crudas) > 1
        variantes = _variantes_de(item, referencia, variable, resumen)
        if not nombre or not variantes:
            continue
        if any(v['precio'] is None for v in variantes):
            resumen['sin_precio'].append(referencia)
            continue
        xmlid = xmlid_de(PREFIJO_CLAVE + referencia)
        if xmlid in vistos:
            # Dos productos distintos darían la misma ficha en Odoo: el segundo no se carga, y se dice cuál.
            resumen['clave_repetida'].append(f'{referencia} (igual que {vistos[xmlid]})')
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
            'descripcion_html': descripcion or None, 'fotos_origen': list(item.get('imagenes') or []),
            'variantes': [],
        }
        if variable:
            nombre_atributo = variantes[0]['atributo']
            valores = [v['valor'] for v in variantes]
            if len({v['atributo'] for v in variantes}) != 1 or len(set(valores)) != len(valores):
                raise ValueError(f'producto «{referencia}»: variantes con un solo atributo y valores distintos')
            atributos.setdefault(nombre_atributo, [])
            atributos[nombre_atributo] += [v for v in valores if v not in atributos[nombre_atributo]]
            producto['atributo'] = nombre_atributo
        for v in variantes:
            dato = {'codigo': v['codigo'], 'precio': v['precio'], 'precio_revendedor': v['precio_revendedor'],
                    'foto_origen': v['foto_origen']}
            if variable:
                dato['valor'] = v['valor']
            producto['variantes'].append(dato)  # sin «existencias» y sin costo, a propósito
        productos.append(producto)
    catalogo = {'fuente': 'catálogo del proveedor de Tommalo (carga sin existencias)', 'atributos': atributos,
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


def poner_fotos_origen(env, catalogo, carpeta, resumen):
    """Las fotos de la carpeta en los productos que no tienen (la primera es la principal). NO se publica nada."""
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
                resumen.setdefault('fotos_pendientes', []).append(f'{item["clave"]}: {nombre}')
        if fotos and not plantilla.image_1920:
            plantilla.image_1920 = fotos[0][1]
            resumen['fotos_puestas'] = resumen.get('fotos_puestas', 0) + 1
        if len(fotos) > 1 and not plantilla.product_template_image_ids:
            env['product.image'].create([
                {'name': f'{plantilla.name} {orden}', 'product_tmpl_id': plantilla.id, 'sequence': orden,
                 'image_1920': datos} for orden, (_n, datos) in enumerate(fotos[1:], start=1)])
        variantes = plantilla.with_context(active_test=False).product_variant_ids
        for dato in item['variantes']:
            datos = _bytes_de_foto(carpeta, dato.get('foto_origen'))
            variante = variantes.filtered(lambda v, c=dato['codigo']: v.default_code == c)[:1]
            if datos and variante and not variante.image_variant_1920:
                variante.image_variant_1920 = datos


def cargar_origen(env, origen, carpeta_fotos=None):
    """Carga el JSON de origen: productos nuevos, sin publicar, sin existencias y sin costo. Devuelve el resumen."""
    catalogo, resumen = convertir_origen(origen)
    resumen['creados'] = cargar_catalogo(env, catalogo)
    poner_fotos_origen(env, catalogo, carpeta_fotos, resumen)
    _logger.info('Catálogo de origen: %s', resumen)
    return resumen


__all__ = ['CATEGORIA_INTERNA', 'cargar_origen', 'convertir_origen', 'limpiar_descripcion', 'clave_de_categoria']
