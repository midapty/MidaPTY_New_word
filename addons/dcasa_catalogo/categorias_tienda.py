"""La categoría de la TIENDA de cada producto (``product.public.category``), más precisa que la del proveedor.

El proveedor clasifica con cuatro palabras y mete en «Belleza» la ropa, la joyería y hasta unos audífonos: quien pedía
«algo para la piel» veía brasieres. ``data/categorias_tienda.json`` dice, producto por producto (por su id del
proveedor), a qué categoría va. Es una lista escrita a mano, no reglas por palabras: un producto que no está en ella se
queda en la del proveedor.

Solo cambia dónde sale en la tienda y cómo lo encuentran los asistentes. No toca la categoría interna (inventario y
contabilidad), ni precios, ni existencias, ni qué está publicado.
"""
import json
import logging
import re
import unicodedata
from functools import cache

from odoo import Command
from odoo.tools.misc import file_open

from .catalogo import CATEGORIA_WEB, categoria_web, xmlid_de

_logger = logging.getLogger(__name__)

# Cómo estaba la tienda antes de ordenar: {id del producto: [ids de sus categorías]}. ``devolver`` lo lee.
PARAMETRO_ANTES = 'dcasa_catalogo.categorias_tienda_antes'
DEL_PROVEEDOR = ('belleza', 'hogar', 'salud', 'otro')
# Dónde se eligen categorías a mano (modelo, campo): si una regla valía para «Belleza», sigue valiendo para lo que salió
# de Belleza. Los módulos que no estén instalados se saltan.
REGLAS_POR_CATEGORIA = (
    ('dcasa.guia.talla', 'categoria_ids'),
    ('dcasa.impulso.promo', 'categoria_ids'),
    ('website', 'dcasa_transporte_categ_excluidas_ids'),
    ('product.feed', 'product_category_ids'),
)


@cache
def _lista():
    with file_open('dcasa_catalogo/data/categorias_tienda.json', 'rb') as archivo:
        return json.load(archivo)['categorias']


def _normal(nombre):
    base = unicodedata.normalize('NFKD', str(nombre or '').lower())
    return ' '.join(re.findall(r'[a-z0-9]+', ''.join(c for c in base if not unicodedata.combining(c))))


def categoria_de_tienda(referencia):
    """Clave de ``CATEGORIA_WEB`` del producto con ese id del proveedor, o ``None`` si no está en la lista."""
    return next((clave for clave, productos in _lista().items() if str(referencia) in productos), None)


def _plantilla(env, referencia, nombre, por_nombre):
    """El producto de esa línea: por la carga (xmlid) y, si se creó a mano, por su nombre (solo si hay uno)."""
    plantilla = env.ref(f'dcasa_catalogo.{xmlid_de("midapty-" + referencia)}', raise_if_not_found=False)
    if plantilla:
        return plantilla
    iguales = por_nombre.get(_normal(nombre), [])
    return iguales[0] if len(iguales) == 1 else None


def ordenar(env):
    """Pone cada producto de la lista en su categoría de la tienda. Devuelve cuántos cambiaron.

    Antes guarda cómo estaba cada uno (``PARAMETRO_ANTES``). El que alguien ya puso a mano en otra categoría, o en
    varias, no se toca."""
    categorias = {clave: categoria_web(env, clave) for clave in CATEGORIA_WEB}
    del_proveedor = [categorias[clave] for clave in DEL_PROVEEDOR]
    todas = env['product.template'].with_context(active_test=False).search([])
    por_nombre = {}
    for plantilla in todas:
        por_nombre.setdefault(_normal(plantilla.name), []).append(plantilla)
    antes, salidas, faltan = {}, {}, []
    for clave, productos in _lista().items():
        nueva = categorias[clave]
        mover = env['product.template']
        for referencia, nombre in productos.items():
            plantilla = _plantilla(env, referencia, nombre, por_nombre)
            if not plantilla:
                faltan.append(referencia)
                continue
            vieja = plantilla.public_categ_ids
            if vieja == nueva or (vieja and vieja not in del_proveedor):
                continue
            antes[plantilla.id] = vieja.ids
            mover |= plantilla
            if vieja and vieja not in nueva.parents_and_self:
                salidas.setdefault(vieja, env['product.public.category'])
                salidas[vieja] |= nueva
        mover.write({'public_categ_ids': [Command.set(nueva.ids)]})
    if antes:
        parametros = env['ir.config_parameter'].sudo()
        # Una segunda pasada no borra lo que guardó la primera.
        guardado = json.loads(parametros.get_param(PARAMETRO_ANTES) or '{}')
        parametros.set_param(PARAMETRO_ANTES, json.dumps({**{str(k): v for k, v in antes.items()}, **guardado}))
    _ampliar_reglas(env, salidas)
    _logger.info('Categorías de la tienda: %s productos ordenados; %s de la lista no están en esta base%s.',
                 len(antes), len(faltan), f' ({", ".join(faltan[:20])})' if faltan else '')
    return len(antes)


def _ampliar_reglas(env, salidas):
    """Una guía de tallas, promoción o regla de envío puesta en «Belleza» sigue cubriendo lo que salió de Belleza."""
    for modelo, campo in REGLAS_POR_CATEGORIA:
        if modelo not in env or campo not in env[modelo]._fields:
            continue
        for registro in env[modelo].with_context(active_test=False).search([(campo, '!=', False)]):
            nuevas = env['product.public.category'].union(
                *(destinos for vieja, destinos in salidas.items() if vieja in registro[campo])) - registro[campo]
            if nuevas:
                registro.write({campo: [Command.link(categoria.id) for categoria in nuevas]})


def devolver(env):
    """Deshace ``ordenar``: cada producto vuelve a las categorías que tenía. El que se movió a mano después se queda
    donde está. Las categorías nuevas no se borran (vacías no las ve el visitante). Devuelve cuántos volvieron."""
    parametros = env['ir.config_parameter'].sudo()
    antes = json.loads(parametros.get_param(PARAMETRO_ANTES) or '{}')
    puestas = {categoria_web(env, clave) for clave in _lista()}
    devueltos = 0
    for plantilla in env['product.template'].with_context(active_test=False).browse(map(int, antes)).exists():
        if plantilla.public_categ_ids in puestas:
            viejas = env['product.public.category'].browse(antes[str(plantilla.id)]).exists()
            plantilla.write({'public_categ_ids': [Command.set(viejas.ids)]})
            devueltos += 1
    parametros.set_param(PARAMETRO_ANTES, False)
    return devueltos
