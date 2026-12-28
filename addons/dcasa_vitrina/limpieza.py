"""Lo que el cliente lee en la vitrina, ordenado: el nombre sin el código del proveedor y la descripción sin el desorden
del texto copiado (párrafos vacíos, títulos en MAYÚSCULAS de varios tamaños, «disponible en bodega 500 unidades»).

Son funciones puras (sin Odoo): las prueba ``tests/test_limpieza.py``. Nada se inventa: solo se QUITA o se ordena lo que
ya está escrito. Lo guardado en el producto no cambia; esto pasa al pintar la página.
"""
import re

from lxml import etree, html
from markupsafe import Markup

# «REF52408», «Ref JE-8761», «REF.0159-60», «ref: A-111».
_REF = re.compile(r'\s*\bREF\b\.?\s*[:#]?\s*[A-Z0-9][A-Z0-9\-./]*', re.IGNORECASE)
_REF_PEGADO = re.compile(r'\s*\bREF[0-9][A-Z0-9\-./]*', re.IGNORECASE)
# Un código suelto al final del nombre: 4 cifras o más y sin unidad («LSD0049-014-50», «0211-19», «52081»).
_CODIGO_FINAL = re.compile(r'^[A-Z]{0,10}[0-9][0-9A-Z\-./]*$', re.IGNORECASE)
_UNIDAD = re.compile(r'(ML|CM|MM|KG|GR|G|M|L|OZ|FL|W|V|MAH|PULG|IN)$', re.IGNORECASE)


def _es_codigo_final(token):
    return bool(_CODIGO_FINAL.match(token)) and sum(c.isdigit() for c in token) >= 4 and not _UNIDAD.search(token)


def nombre_sin_codigo(nombre):
    """«Set Pijama Short 2 Piezas REF52408» → «Set Pijama Short 2 Piezas». Si no queda nada, vuelve el original."""
    if not isinstance(nombre, str) or not nombre:
        return nombre
    limpio = _REF_PEGADO.sub('', _REF.sub('', nombre))
    tokens = limpio.split()
    while len(tokens) > 2 and _es_codigo_final(tokens[-1].strip('()[]-–,')):
        tokens.pop()
    limpio = ' '.join(tokens).strip(' -–,')
    return limpio or nombre


# ------------------------------------------------------------------------------------------------ descripción
_BLOQUES = ('p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li', 'div', 'blockquote')
_TITULOS_GRANDES = {'h1': 'h3', 'h2': 'h3', 'h3': 'h3', 'h4': 'h4', 'h5': 'h4', 'h6': 'h4'}
# Lo que es del proveedor y no del cliente: existencias de su bodega y avisos de venta al por mayor.
_DEL_PROVEEDOR = re.compile(
    r'(disponibles?\b.{0,40}\b(bodega|unidades)|\bal (por )?mayor\b|\bmayoristas?\b|\bdropi\b|\bstock\b'
    r'|https?://|www\.|\bacceso a las im[aá]genes\b|\bver m[aá]s im[aá]genes\b|\bvideos? del producto\b)',
    re.IGNORECASE)


def _texto(elemento):
    return ' '.join((elemento.text_content() or '').replace('\xa0', ' ').split())


def _comparable(texto):
    return re.sub(r'[^a-z0-9]', '', nombre_sin_codigo(texto or '').lower())


def _casi_todo_mayusculas(texto):
    letras = [c for c in texto if c.isalpha()]
    return len(letras) >= 8 and sum(c.isupper() for c in letras) / len(letras) >= .7


def _a_frase(elemento):
    """«SUERO DE VITAMINA C» → «Suero de vitamina c»: se baja todo y se sube la primera letra del bloque."""
    primera = [True]

    def bajar(texto):
        if not texto:
            return texto
        texto = texto.lower()
        if primera[0] and texto.strip():
            primera[0] = False
            i = len(texto) - len(texto.lstrip())
            if texto[i:i + 1].isalpha():
                texto = texto[:i] + texto[i].upper() + texto[i + 1:]
        return texto

    for nodo in elemento.iter():
        nodo.text = bajar(nodo.text)
        if nodo is not elemento:
            nodo.tail = bajar(nodo.tail)


def _armar_raiz(contenido):
    """El HTML guardado dentro de un ``<div>``; el texto suelto, en párrafos. ``None`` si no se puede leer."""
    try:
        partes = html.fragments_fromstring(str(contenido))
    except (etree.ParserError, ValueError):
        return None
    raiz = html.Element('div')
    for parte in partes:
        if isinstance(parte, str):
            if parte.strip():
                p = html.Element('p')
                p.text = parte
                raiz.append(p)
        else:
            raiz.append(parte)
    return raiz


def _quitar_estilos(raiz):
    for elemento in list(raiz.iter()):
        if not isinstance(elemento.tag, str):
            continue
        for atributo in ('style', 'class', 'id', 'align', 'color', 'face', 'size', 'width', 'height', 'dir'):
            if atributo in elemento.attrib and not (elemento.tag == 'img' and atributo in ('width', 'height')):
                del elemento.attrib[atributo]
        if elemento.tag in ('font', 'span'):
            elemento.drop_tag()


def _ordenar_bloque(bloque):
    """Quita el bloque vacío o del proveedor, baja los títulos y escribe como frase lo que viene en MAYÚSCULAS."""
    texto = _texto(bloque)
    if (not texto and not bloque.findall('.//img')) or (_DEL_PROVEEDOR.search(texto) and len(texto) < 160):
        bloque.drop_tree()
        return
    if bloque.tag in _TITULOS_GRANDES:
        # Un «título» que en verdad es una oración larga se lee mejor como párrafo.
        bloque.tag = 'p' if (len(texto) > 70 or texto.endswith('.')) else _TITULOS_GRANDES[bloque.tag]
        if bloque.tag != 'p' and not len(bloque):
            bloque.text = nombre_sin_codigo(texto)
    if _casi_todo_mayusculas(texto):
        _a_frase(bloque)
    elif bloque.tag in ('p', 'li') and bloque.text and bloque.text.lstrip()[:1].islower():
        sangria = len(bloque.text) - len(bloque.text.lstrip())
        bloque.text = bloque.text[:sangria] + bloque.text[sangria].upper() + bloque.text[sangria + 1:]


def _repite_el_nombre(bloque, nombre):
    propio, del_producto = _comparable(_texto(bloque)), _comparable(nombre)
    return bool(propio and del_producto) and (propio in del_producto or del_producto in propio)


def _puntos_clave(raiz):
    puntos = []
    primera_lista = next(iter(raiz.iter('ul')), None)
    for li in (primera_lista.findall('li') if primera_lista is not None else []):
        texto = _texto(li)
        if 3 <= len(texto) <= 140:
            puntos.append(texto)
        if len(puntos) == 4:
            break
    return puntos


def ordenar_descripcion(contenido, nombre=None):
    """La descripción lista para la vitrina: ``(Markup, puntos_clave)``.

    * Fuera: párrafos vacíos o de puro ``&nbsp;``, el primer título si repite el nombre del producto, las líneas del
      proveedor (existencias de su bodega, «al por mayor», enlaces a carpetas), estilos y clases pegados.
    * Los títulos bajan a dos tamaños (h3 y h4) y lo que viene en MAYÚSCULAS se escribe como frase.
    * ``puntos_clave``: hasta 4 viñetas de la primera lista (para mostrarlas junto al precio), tal como están escritas.
    """
    if not contenido or not str(contenido).strip():
        return Markup(''), []
    raiz = _armar_raiz(contenido)
    if raiz is None:
        return Markup(''), []
    _quitar_estilos(raiz)
    for bloque in list(raiz.iter(*_BLOQUES)):
        if bloque.getparent() is not None:
            _ordenar_bloque(bloque)
    # Las listas que quedaron sin viñetas.
    for lista in list(raiz.iter('ul', 'ol')):
        if lista.getparent() is not None and not lista.findall('li'):
            lista.drop_tree()
    # El primer bloque repite el nombre del producto: sobra (el nombre ya es el título de la página).
    hijos = [h for h in raiz if isinstance(h.tag, str)]
    if hijos and nombre and _repite_el_nombre(hijos[0], nombre):
        hijos[0].drop_tree()
    salida = ''.join(etree.tostring(h, encoding='unicode', method='html') for h in raiz)
    return Markup(salida.strip()), _puntos_clave(raiz)


_FIN_DE_FRASE = re.compile(r'(?<=[.!?])\s+')
_PALABRA = re.compile(r'[a-z0-9áéíóúñü]+')


def _casi_el_nombre(frase, nombre):
    """La frase dice casi solo el nombre del producto («Faja body de control fuerte»): 4 de cada 5 palabras suyas
    (de 3 letras o más) están en el nombre."""
    propias = [p for p in _PALABRA.findall(frase.lower()) if len(p) >= 3]
    del_nombre = set(_PALABRA.findall(nombre_sin_codigo(nombre).lower()))
    return bool(propias) and sum(p in del_nombre for p in propias) >= 0.8 * len(propias)


def frase_corta(descripcion, nombre=None, maximo=130):
    """La primera frase del primer párrafo de una descripción YA ordenada (``ordenar_descripcion``), tal como está
    escrita, para la tarjeta de un producto estrella. Si la frase es más larga que ``maximo``, no se corta a medias, y
    si solo repite el nombre del producto, no sirve: en los dos casos vuelve vacía (mejor nada que media frase)."""
    if not descripcion or not str(descripcion).strip():
        return ''
    raiz = _armar_raiz(str(descripcion))
    if raiz is None:
        return ''
    for parrafo in raiz.iter('p'):
        texto = _texto(parrafo)
        if texto:
            frase = _FIN_DE_FRASE.split(texto, maxsplit=1)[0].strip()
            if len(frase) > maximo or (nombre and _casi_el_nombre(frase, nombre)):
                return ''
            return frase
    return ''
