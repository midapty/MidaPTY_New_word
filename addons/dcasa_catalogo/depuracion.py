"""Quita de lo que ve el cliente los textos que son del PROVEEDOR (no de la tienda) en las descripciones del catálogo.

El archivo del proveedor trae, dentro de la descripción de cada producto: menciones de DROPI y de venta «al mayor»
(«Somos mayoristas fabricantes, la cantidad pautada en DROPI…»), correos y teléfonos que no son de la tienda y las
políticas de garantía, cambios y devoluciones del proveedor (que la dueña no aprobó), además de imágenes con ruta
relativa que en la tienda salen rotas. Aquí se limpia, con estas reglas (sin inventar ningún texto nuevo):

* Se quita el BLOQUE (párrafo, título o renglón de lista) que menciona DROPI, mayoristas / «al mayor» / bultos, un
  correo, un teléfono o dirección del proveedor, o una política de garantía, cambios o devolución. Desde un título de
  política («POLITICAS DE GARANTIA…», «Cambios») se quita también lo que sigue (es la sección de política).
* Una imagen con ruta relativa (``IMAGENES_CATALOGO_DROPI_PANAMA/…``) se **resuelve** si el archivo existe en la
  carpeta de fuentes (se guarda como imagen pública de la tienda y la descripción apunta a ella); si no existe, **se
  quita** (nunca se publica una imagen rota).
* Si la descripción se queda sin texto, el producto se **marca** («Falta escribir la descripción») para que la dueña la
  escriba: no se inventa ninguna.
* Todo cambio queda **registrado y es reversible**: ``dcasa.catalogo.limpieza`` guarda el HTML de antes, el de después y
  lo que se quitó; «Deshacer» lo devuelve si nadie lo cambió después.

Es idempotente: una descripción ya limpia no se vuelve a tocar.
"""
import base64
import logging
import os
import re
import unicodedata

from lxml import html as lhtml

_logger = logging.getLogger(__name__)

# Lo que identifica al proveedor (se compara sin tildes y en minúsculas).
PROVEEDOR = re.compile(
    r'dropi|mayorist|al mayor\b|\bbultos?\b|somos fabricantes|tommalo|@|mailto|\b6797|67978894|zona libre|'
    r'santa isabel|stock completo|inventario (en|de) bodega', re.I)
# Políticas de garantía, cambios y devoluciones.
POLITICA = re.compile(
    r'garantia|devoluci|devolver|reembols|reintegro|politicas?\b|mal despacho|guia de recogida|'
    r'cambios? (o|y|ni) devoluci|cambios? solo|solo (se )?(aceptan|realizar\w*|damos|atendemos) cambios|'
    r'no (tiene|tienen|aplica|aplican|aceptamos|se aceptan|se realizan)\w* (cambios?|devoluci)|aplica\w* (para '
    r')?cambios?',
    re.I)
TITULO_DE_POLITICA = re.compile(r'^\W*(politicas?\b|garantias?\b|cambios\b|devoluciones?\b|reembolsos?\b)', re.I)
ABSOLUTA = re.compile(r'^(?:[a-z][a-z0-9+.\-]*:|//|/)', re.I)    # http:, data:, //, /ruta: no es relativa
MAX_TITULO = 70


def _sin_tildes(texto):
    return ''.join(c for c in unicodedata.normalize('NFD', texto or '') if unicodedata.category(c) != 'Mn')


def _texto(elemento):
    return ' '.join(elemento.text_content().replace('\xa0', ' ').split())


def _es_del_proveedor(texto):
    normal = _sin_tildes(texto)
    return bool(PROVEEDOR.search(normal) or POLITICA.search(normal))


def _sin_texto(raiz):
    return not _texto(raiz) and not raiz.xpath('.//img')


def srcs_relativos(html):
    """Las rutas de imagen relativas de un HTML (las que en la tienda salen rotas)."""
    if not html or not str(html).strip():
        return []
    raiz = lhtml.fragment_fromstring(str(html), create_parent='div')
    return [i.get('src') for i in raiz.iter('img') if i.get('src') and not ABSOLUTA.match(i.get('src').strip())]


def depurar_html(html, resolver_imagen=None):  # noqa: PLR0912  # limpieza por reglas; no se parte
    """``(html limpio o False, quitado, resueltas)``. ``quitado`` es lo que se quitó (texto o «imagen rota: ruta») y
    ``resueltas`` las rutas de imagen que se arreglaron.

    ``resolver_imagen(ruta)`` devuelve la dirección nueva de una imagen relativa, o ``None`` si no se puede (se quita).
    Sin cambios devuelve el HTML tal cual."""
    if not html or not str(html).strip():
        return html, [], []
    raiz = lhtml.fragment_fromstring(str(html), create_parent='div')
    quitado, resueltas = [], []
    for img in list(raiz.iter('img')):
        src = (img.get('src') or '').strip()
        if src and not ABSOLUTA.match(src):
            nueva = resolver_imagen(src) if resolver_imagen else None
            if nueva:
                img.set('src', nueva)
                resueltas.append(src)
            else:
                quitado.append(f'imagen rota: {src}')
                _quitar(img)
    en_politica = False
    for bloque in list(raiz):
        texto = _texto(bloque)
        if not texto:
            continue
        normal = _sin_tildes(texto)
        if not en_politica and len(texto) <= MAX_TITULO and ':' not in texto and TITULO_DE_POLITICA.search(normal):
            en_politica = True
        if en_politica:
            quitado.append(texto)
            _quitar(bloque)
        elif bloque.tag in ('ul', 'ol'):
            for renglon in list(bloque.iter('li')):
                if _es_del_proveedor(_texto(renglon)):
                    quitado.append(_texto(renglon))
                    _quitar(renglon)
            if not list(bloque.iter('li')):
                _quitar(bloque)
        elif _es_del_proveedor(texto):
            quitado.append(texto)
            _quitar(bloque)
    if not quitado and not resueltas:
        return html, [], []
    # Los bloques que quedaron vacíos (solo espacios) se van; el resto del HTML se conserva.
    for vacio in list(raiz):
        if vacio.tag in ('p', 'div', 'ul', 'ol') and not _texto(vacio) and not vacio.xpath('.//img'):
            _quitar(vacio)
    interior = (raiz.text or '') + ''.join(lhtml.tostring(h, encoding='unicode') for h in raiz)
    return (interior if not _sin_texto(raiz) else False), quitado, resueltas


def _quitar(elemento):
    padre = elemento.getparent()
    if padre is None:
        return
    cola = elemento.tail
    if cola:
        anterior = elemento.getprevious()
        if anterior is not None:
            anterior.tail = (anterior.tail or '') + cola
        else:
            padre.text = (padre.text or '') + cola
    padre.remove(elemento)


# ---------------------------------------------------------------------------
# Con la base de datos
# ---------------------------------------------------------------------------

def _resolvedor(env, plantilla, carpeta, hechas):
    """Función que guarda como imagen pública la imagen relativa que SÍ existe en la carpeta de fuentes."""
    def resolver(ruta):
        if not carpeta:
            return None
        base = os.path.realpath(carpeta)
        archivo = os.path.realpath(os.path.join(base, ruta))
        try:
            if os.path.commonpath([base, archivo]) != base or not os.path.isfile(archivo):
                return None
            with open(archivo, 'rb') as f:
                contenido = f.read()
        except (ValueError, OSError):
            return None
        if archivo in hechas:
            return hechas[archivo]
        adjunto = env['ir.attachment'].sudo().create({
            'name': os.path.basename(archivo), 'datas': base64.b64encode(contenido), 'public': True,
            'res_model': 'product.template', 'res_id': plantilla.id, 'mimetype': _mimetype(archivo)})
        hechas[archivo] = f'/web/image/{adjunto.id}'
        return hechas[archivo]
    return resolver


def _mimetype(archivo):
    return {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp',
            '.gif': 'image/gif'}.get(os.path.splitext(archivo)[1].lower(), 'application/octet-stream')


def depurar_descripciones(env, carpeta=None, productos=None):
    """Limpia las descripciones de la tienda (``description_ecommerce``). Devuelve un resumen con conteos.

    ``carpeta``: dónde buscar las imágenes de ruta relativa (la carpeta de fuentes del catálogo). ``productos``:
    plantillas a revisar (por defecto todas las que tienen descripción)."""
    Plantilla = env['product.template'].with_context(active_test=False)
    productos = productos if productos is not None else Plantilla.search([('description_ecommerce', '!=', False)])
    resumen = {'revisados': 0, 'limpiados': 0, 'imagenes_resueltas': 0, 'imagenes_quitadas': 0, 'vacias': [],
               'textos_quitados': 0}
    hechas = {}
    for plantilla in productos:
        original = plantilla.description_ecommerce
        if not original:
            continue
        resumen['revisados'] += 1
        resolver = _resolvedor(env, plantilla, carpeta, hechas)
        nuevo, quitado, resueltas = depurar_html(original, resolver)
        if not quitado and not resueltas:
            continue
        resumen['limpiados'] += 1
        resumen['imagenes_quitadas'] += sum(1 for q in quitado if q.startswith('imagen rota:'))
        resumen['imagenes_resueltas'] += len(resueltas)
        resumen['textos_quitados'] += sum(1 for q in quitado if not q.startswith('imagen rota:'))
        vacia = not nuevo
        env['dcasa.catalogo.limpieza'].sudo().create({
            'plantilla_id': plantilla.id, 'antes': original, 'despues': nuevo or '',
            'quitado': '\n'.join(quitado), 'vacia': vacia})
        with env.cr.savepoint():
            plantilla.sudo().write({
                'description_ecommerce': nuevo or False,
                'dcasa_descripcion_pendiente': vacia or plantilla.dcasa_descripcion_pendiente})
            if quitado or vacia:
                plantilla.sudo().message_post(
                    body=env._('Se quitaron de la descripción textos del proveedor (%(n)s). Se puede deshacer en '
                               'Productos › Textos del proveedor quitados.%(vacia)s',
                               n=len(quitado),
                               vacia=env._(' Quedó sin descripción: falta escribirla.') if vacia else ''),
                    message_type='notification')
        if vacia:
            resumen['vacias'].append(plantilla.display_name)
    _logger.info('Catálogo: textos del proveedor quitados: %s', {k: (v if not isinstance(v, list) else len(v))
                                                                 for k, v in resumen.items()})
    return resumen
