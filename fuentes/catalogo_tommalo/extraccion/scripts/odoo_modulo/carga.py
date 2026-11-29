"""Carga el catálogo de TOMMALO (data/catalogo.json) en productos de Odoo 19.

Mismo camino que ``dcasa_catalogo``: producto inventariable, ``list_price`` sin ITBMS con el
impuesto que se suma, variantes por atributos, foto principal y galería, y ajuste de inventario
con motivo. Aquí no se escribe ni se calcula ningún dato: se copia lo que trae el JSON.

Idempotente: cada producto queda con el identificador externo ``__import__.tommalo_producto_<id>``;
si ya existe, no se toca (lo que se cambie en Odoo no se pisa). Al estar en ``__import__``,
desinstalar el módulo no borra los productos.

Opciones en ``data/config.json`` (ver LEEME.md).
"""
import base64
import json
import logging

from odoo.addons.dcasa_base import itbms_de_venta
from odoo.tools.misc import file_open

_logger = logging.getLogger(__name__)

MODULO = 'dcasa_catalogo_tommalo'
ESPACIO = '__import__'
RAIZ_CATEGORIA = 'Tommalo'
MOTIVO_AJUSTE = 'Carga del catálogo de Tommalo'


def _leer_json(nombre):
    with file_open(f'{MODULO}/data/{nombre}', 'rb') as archivo:
        return json.load(archivo)


def leer_catalogo():
    return _leer_json('catalogo.json')


def leer_config():
    return _leer_json('config.json')


def _foto_bytes(nombre):
    with file_open(f'{MODULO}/data/fotos/{nombre}', 'rb') as archivo:
        return archivo.read()


def _foto_b64(nombre):
    return base64.b64encode(_foto_bytes(nombre))


def _ref(env, nombre):
    return env.ref(f'{ESPACIO}.{nombre}', raise_if_not_found=False)


def _marcar(env, nombre, registro):
    env['ir.model.data'].create({
        'module': ESPACIO, 'name': nombre, 'model': registro._name,
        'res_id': registro.id, 'noupdate': True,
    })


def _categoria_interna(env, nombre):
    Categoria = env['product.category']
    raiz = Categoria.search([('name', '=', RAIZ_CATEGORIA), ('parent_id', '=', False)], limit=1)
    raiz = raiz or Categoria.create({'name': RAIZ_CATEGORIA})
    if not nombre:
        return raiz
    hija = Categoria.search([('name', '=', nombre), ('parent_id', '=', raiz.id)], limit=1)
    return hija or Categoria.create({'name': nombre, 'parent_id': raiz.id})


def _categoria_web(env, nombre):
    Categoria = env['product.public.category']
    return Categoria.search([('name', '=ilike', nombre)], limit=1) or Categoria.create({'name': nombre})


def _atributo(env, nombre, nombres_de_valor):
    """Atributo que crea variantes y sus valores, reutilizando los que ya existan: (atributo, {nombre: valor})."""
    Atributo = env['product.attribute']
    atributo = Atributo.search([('name', '=', nombre), ('create_variant', '=', 'always')], limit=1)
    atributo = atributo or Atributo.create({'name': nombre, 'create_variant': 'always', 'display_type': 'radio'})
    valores = {}
    for orden, nombre_valor in enumerate(nombres_de_valor, start=1):
        valor = atributo.value_ids.filtered(lambda v, n=nombre_valor: v.name.lower() == n.lower())[:1]
        valores[nombre_valor] = valor or env['product.attribute.value'].create({
            'name': nombre_valor, 'attribute_id': atributo.id, 'sequence': orden,
        })
    return atributo, valores


def _descripcion(env, producto, item):
    """La descripción para la tienda; las imágenes que trae dentro quedan como adjuntos públicos."""
    html = item['descripcion_html']
    for nombre in item['imagenes_descripcion']:
        marca = f'imagen_{nombre.replace(".", "_")}'
        adjunto = _ref(env, f'tommalo_{marca}')
        if not adjunto:
            adjunto = env['ir.attachment'].create({
                'name': nombre, 'raw': _foto_bytes(nombre), 'public': True,
                'res_model': 'product.template', 'res_id': producto.id,
            })
            _marcar(env, f'tommalo_{marca}', adjunto)
        html = html.replace(f'tommalo-foto:{nombre}', f'/web/image/{adjunto.id}')
    return html


def _valores_producto(env, item, config, impuesto):
    vals = {
        'name': item['nombre'],
        'type': 'consu',
        'is_storable': True,
        # Sin existencias cargadas la web deja pedir igual (como el catálogo de D'CASA).
        'allow_out_of_stock_order': not config['cargar_existencias'],
        'list_price': item['precio_base'],
        'categ_id': _categoria_interna(env, item['categoria']).id,
        'description': item['nota_interna_html'],
        # Con errores pendientes del proveedor, entran sin publicar salvo que la configuración diga otra cosa.
        'is_published': bool(config['publicar'] and item['foto'] and not item['revisar']),
    }
    if config['impuesto'] == 'itbms_se_suma':
        vals['taxes_id'] = [(6, 0, impuesto.ids)]
    elif config['impuesto'] == 'ninguno':
        vals['taxes_id'] = [(5, 0, 0)]
    else:
        raise ValueError(f"config.json: impuesto desconocido «{config['impuesto']}»")
    if item['categoria']:
        vals['public_categ_ids'] = [(6, 0, _categoria_web(env, item['categoria']).ids)]
    if item['foto']:
        vals['image_1920'] = _foto_b64(item['foto'])
    if item['galeria']:
        vals['product_template_image_ids'] = [
            (0, 0, {'name': f"{item['nombre']} ({i})", 'image_1920': _foto_b64(foto)})
            for i, foto in enumerate(item['galeria'], start=2)
        ]
    return vals


def _poner_stock(env, variante, ubicacion, cantidad):
    if cantidad <= 0:
        return
    env['stock.quant'].with_context(inventory_mode=True, inventory_name=MOTIVO_AJUSTE).create({
        'product_id': variante.id, 'location_id': ubicacion.id, 'inventory_quantity': cantidad,
    })._apply_inventory()


def _crear_producto(env, item, config, impuesto, ubicacion):
    vals = _valores_producto(env, item, config, impuesto)
    atributos = {}
    for linea in item['atributos']:
        atributo, valores = _atributo(env, linea['nombre'], linea['valores'])
        atributos[linea['nombre']] = (atributo, valores, linea)
        vals.setdefault('attribute_line_ids', []).append((0, 0, {
            'attribute_id': atributo.id,
            'value_ids': [(6, 0, [valores[v].id for v in linea['valores']])],
        }))
    producto = env['product.template'].create(vals)
    producto.write({'description_ecommerce': _descripcion(env, producto, item)})

    # Precio por variante: precio base + extra del atributo que lo cambia.
    for atributo, valores, linea in atributos.values():
        extras = {valores[nombre].id: extra for nombre, extra in linea['extras'].items() if extra}
        if not extras:
            continue
        for ptav in producto.attribute_line_ids.product_template_value_ids:
            if ptav.attribute_id.id == atributo.id and ptav.product_attribute_value_id.id in extras:
                ptav.price_extra = extras[ptav.product_attribute_value_id.id]

    if not item['atributos']:
        pares = [(producto.product_variant_ids[:1], item)]
    else:
        por_combinacion = {}
        for dato in item['variantes']:
            llave = frozenset(atributos[a][1][v].id for a, v in dato['combinacion'].items())
            por_combinacion[llave] = dato
        pares = []
        for variante in producto.product_variant_ids:
            llave = frozenset(p.product_attribute_value_id.id
                              for p in variante.product_template_attribute_value_ids)
            dato = por_combinacion.pop(llave, None)
            if dato is None:  # combinación que Odoo crea y que no existe en el origen: no se vende
                variante.active = False
                continue
            pares.append((variante, dato))
        if por_combinacion:
            raise ValueError(f"Producto {item['id']}: no se crearon {len(por_combinacion)} variantes.")

    for variante, dato in pares:
        cambios = {}
        if dato['codigo']:
            cambios['default_code'] = dato['codigo']
        if config['cargar_costo'] and dato['costo'] is not None:
            cambios['standard_price'] = dato['costo']
        if cambios:
            variante.write(cambios)
        if item['atributos']:
            _marcar(env, f"tommalo_variante_{dato['id']}", variante)
        if config['cargar_existencias']:
            _poner_stock(env, variante, ubicacion, dato['existencias'])
    _marcar(env, f"tommalo_producto_{item['id']}", producto)
    return producto


def cargar_catalogo(env, solo=None):
    """Crea los productos que falten. ``solo`` limita a una lista de IDs de Dropi (para probar)."""
    company = env.ref('base.main_company')
    env = env(context=dict(env.context, allowed_company_ids=company.ids, lang='es_419'))
    config = leer_config()
    impuesto = itbms_de_venta(env, company)
    if config['impuesto'] == 'itbms_se_suma' and not impuesto:
        raise ValueError('No hay impuesto de venta por defecto: instala el plan contable de Panamá primero.')
    almacen = env['stock.warehouse'].search([('company_id', '=', company.id)], limit=1)
    creados = 0
    for item in leer_catalogo():
        if solo and item['id'] not in solo:
            continue
        if _ref(env, f"tommalo_producto_{item['id']}"):
            continue
        _crear_producto(env, item, config, impuesto, almacen.lot_stock_id)
        creados += 1
        if creados % 20 == 0:
            _logger.info('Catálogo Tommalo: %s productos creados…', creados)
    _logger.info("Catálogo Tommalo: %s productos nuevos.", creados)
    return creados
