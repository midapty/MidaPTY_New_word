# ruff: noqa: F821  (`env` lo inyecta `odoo-bin shell`)
"""Datos de PRUEBA para ver la tienda de impulso (dcasa_impulso) en una base local. NUNCA en producción.

Crea productos «de prueba» con fotos dibujadas, existencias, una campaña con fecha de fin real, precios por par, un
combo de Odoo, accesorios, ventas confirmadas (para «Lo más vendido»), opiniones publicadas de prueba y enciende todos
los componentes. Ningún precio ni opinión de aquí existe en la vida real.

Uso:  odoo-bin shell -d <base> --addons-path=... < scripts/cargar_demo_impulso.py
Requiere los módulos website_dcasa, dcasa_catalogo y dcasa_impulso instalados.
"""
import io
import os
import random
from datetime import timedelta

from PIL import Image, ImageDraw

from odoo import fields
from odoo.addons.dcasa_catalogo.catalogo import cargar_catalogo

if os.environ.get('DCASA_ENTORNO') == 'produccion':
    raise SystemExit('✖ Datos de prueba: no se cargan en producción.')

PRODUCTOS = [
    # clave, nombre, categoría, precio, existencias, color
    ('audifonos', 'Audífonos inalámbricos (de prueba)', 'salud', 34.90, 40, '#1B2F5C'),
    ('lampara', 'Lámpara LED de escritorio (de prueba)', 'hogar', 24.50, 25, '#C9A227'),
    ('serum', 'Sérum de vitamina C (de prueba)', 'belleza', 19.99, 3, '#E2C25A'),
    ('crema', 'Crema hidratante (de prueba)', 'belleza', 12.99, 50, '#F3E3A6'),
    ('organizador', 'Organizador de cocina (de prueba)', 'hogar', 15.00, 30, '#7A8CB5'),
    ('masajeador', 'Masajeador de cuello (de prueba)', 'salud', 39.90, 12, '#0F1E3D'),
    ('termo', 'Termo de acero 1 L (de prueba)', 'hogar', 18.75, 60, '#4A6FA5'),
    ('mascarilla', 'Mascarilla facial pack x5 (de prueba)', 'belleza', 9.99, 80, '#D9B94A'),
    ('vitaminas', 'Vitaminas multivitamínico (de prueba)', 'salud', 22.00, 4, '#2D4A87'),
    ('cepillo', 'Cepillo eléctrico (de prueba)', 'salud', 29.99, 18, '#9DB0D6'),
    ('manta', 'Manta suave (de prueba)', 'hogar', 27.50, 22, '#B38B13'),
    ('difusor', 'Difusor de aroma (de prueba)', 'hogar', 21.90, 35, '#5C73A8'),
    ('plancha', 'Plancha alisadora (de prueba)', 'belleza', 44.90, 9, '#13264F'),
    ('balanza', 'Balanza digital (de prueba)', 'salud', 16.50, 45, '#3E5C9A'),
    ('set_cuidado', 'Set de cuidado personal (de prueba)', 'belleza', 31.00, 15, '#C9A227'),
    ('bolsa', 'Bolsa organizadora (de prueba)', 'otro', 8.50, 100, '#8FA3CC'),
    ('regalo', 'Caja de regalo (de prueba)', 'otro', 11.90, 70, '#E8D07A'),
    ('espejo', 'Espejo con luz (de prueba)', 'belleza', 26.40, 20, '#2A3F70'),
]


def foto(color, indice):
    """Una imagen dibujada (no es una foto de nadie): fondo claro y una forma del color del producto."""
    rnd = random.Random(indice)
    img = Image.new('RGB', (900, 900), '#F7F5EE')
    d = ImageDraw.Draw(img)
    for _ in range(3):
        x, y, r = rnd.randint(100, 800), rnd.randint(100, 800), rnd.randint(60, 160)
        d.ellipse((x - r, y - r, x + r, y + r), fill='#EFEAD8')
    forma = indice % 3
    if forma == 0:
        d.rounded_rectangle((250, 200, 650, 700), radius=70, fill=color)
        d.rounded_rectangle((300, 250, 600, 330), radius=30, fill='#FFFFFF')
    elif forma == 1:
        d.ellipse((220, 220, 680, 680), fill=color)
        d.ellipse((330, 330, 570, 570), fill='#F3E3A6')
    else:
        d.polygon([(450, 160), (700, 700), (200, 700)], fill=color)
        d.ellipse((380, 450, 520, 590), fill='#FFFFFF')
    out = io.BytesIO()
    img.save(out, 'PNG')
    return out.getvalue()


if env['product.template'].search_count([('name', '=', 'Combo de belleza (de prueba)')]):
    raise SystemExit('✖ El demo ya está cargado en esta base.')

catalogo = {
    'fuente': 'DEMO de prueba de dcasa_impulso: productos y precios inventados',
    'atributos': {},
    'productos': [{'clave': f'impulso-{c}', 'nombre': n, 'categoria': cat, 'orden': i, 'descripcion': None,
                   'variantes': [{'codigo': f'EJ-IMP-{i:02d}', 'precio': p, 'existencias': e,
                                  'texto': 'Producto de prueba'}]}
                  for i, (c, n, cat, p, e, _col) in enumerate(PRODUCTOS, start=1)],
}
print('Creados:', cargar_catalogo(env, catalogo))

import base64  # noqa: E402

Plantilla = env['product.template']
por_clave = {}
for i, (clave, _nombre, _cat, _precio, _e, color) in enumerate(PRODUCTOS, start=1):
    p = Plantilla.search([('default_code', '=', f'EJ-IMP-{i:02d}')], limit=1)
    p.write({'image_1920': base64.b64encode(foto(color, i)), 'website_published': True, 'is_published': True})
    por_clave[clave] = p

# La tarifa de la base debe estar disponible en el sitio para que se apliquen los precios de campaña
tarifa = env['product.pricelist'].search([], limit=1)
if tarifa and not tarifa.website_id:
    tarifa.write({'website_id': env['website'].search([], limit=1).id, 'selectable': True})

# Campaña real: empezó ayer y termina en 3 días (hora de Panamá)
hoy = fields.Date.today()
campana = env['dcasa.campana'].search([], limit=1) or env['dcasa.campana'].create({})
campana.write({'name': 'Black Friday', 'frase': 'Precios de oferta por pocos días',
               'fecha_inicio': hoy - timedelta(days=1),
               'fecha_fin': hoy + timedelta(days=3)})
ofertas = {'audifonos': 27.90, 'lampara': 18.90, 'serum': 14.99, 'masajeador': 29.90, 'plancha': 34.90, 'termo': 14.50,
           'vitaminas': 17.50, 'cepillo': 23.90}
for orden, (clave, precio) in enumerate(ofertas.items(), start=1):
    por_clave[clave].write({'dcasa_black_weekend': True, 'dcasa_bw_orden': orden, 'dcasa_campana_precio': precio})

# Precio por par (promoción «2 por…»)
por_clave['crema'].product_variant_id.dcasa_precio_par = 22.00
por_clave['mascarilla'].product_variant_id.dcasa_precio_par = 16.00

# Combo de Odoo: un set de dos grupos
Combo = env['product.combo']
grupo1 = Combo.create({
    'name': 'Cuidado',
    'combo_item_ids': [(0, 0, {'product_id': por_clave['crema'].product_variant_id.id}),
                       (0, 0, {'product_id': por_clave['mascarilla'].product_variant_id.id})]})
grupo2 = Combo.create({
    'name': 'Extra', 'combo_item_ids': [(0, 0, {'product_id': por_clave['serum'].product_variant_id.id})]})
combo = Plantilla.create({'name': 'Combo de belleza (de prueba)', 'type': 'combo', 'list_price': 28.00, 'sale_ok': True,
                          'website_published': True, 'is_published': True, 'combo_ids': [(6, 0, (grupo1 | grupo2).ids)],
                          'image_1920': base64.b64encode(foto('#0F1E3D', 40)),
                          'public_categ_ids': [(6, 0, por_clave['crema'].public_categ_ids.ids)]})

# Accesorios («Completa tu pedido»)
por_clave['audifonos'].accessory_product_ids = [(6, 0, [
    por_clave['bolsa'].product_variant_id.id, por_clave['regalo'].product_variant_id.id,
    por_clave['balanza'].product_variant_id.id])]
por_clave['crema'].accessory_product_ids = [(6, 0, [
    por_clave['mascarilla'].product_variant_id.id, por_clave['serum'].product_variant_id.id,
    por_clave['espejo'].product_variant_id.id])]
por_clave['termo'].accessory_product_ids = [(6, 0, [
    por_clave['bolsa'].product_variant_id.id, por_clave['organizador'].product_variant_id.id])]

# Ventas confirmadas reales del sistema de prueba (para «Lo más vendido» y el «% vendido»)
cliente = env['res.partner'].create({'name': 'Cliente de prueba impulso', 'email': 'prueba.impulso@example.com'})
pesos = {'audifonos': 9, 'termo': 7, 'serum': 2, 'lampara': 5, 'crema': 6, 'masajeador': 3, 'mascarilla': 4,
         'organizador': 3, 'vitaminas': 2, 'espejo': 2}
for clave, veces in pesos.items():
    for _ in range(veces):
        orden = env['sale.order'].create({
            'partner_id': cliente.id, 'website_id': env['website'].search([], limit=1).id,
            'order_line': [(0, 0, {'product_id': por_clave[clave].product_variant_id.id, 'product_uom_qty': 1})]})
        orden.action_confirm()

# Opiniones PUBLICADAS de prueba (la tabla es de solo lectura para las pantallas; aquí se escribe directo)
OPINIONES = (('audifonos', 5), ('audifonos', 4), ('serum', 5), ('crema', 5), ('crema', 4), ('termo', 5),
             ('lampara', 4))
for n, (clave, estrellas) in enumerate(OPINIONES):
    autor = env['res.partner'].create({'name': f'Cliente de prueba {n}', 'email': f'prueba.{n}@example.com'})
    env['dcasa.resena'].sudo().create({
        'partner_id': autor.id, 'product_tmpl_id': por_clave[clave].id, 'estrellas': estrellas,
        'texto': 'Opinión de prueba', 'estado': 'aprobada'})

# La tienda de impulso, encendida completa
sitio = env['website'].search([], limit=1)
impulso = (env['dcasa.impulso'].search([('website_id', '=', sitio.id)], limit=1)
           or env['dcasa.impulso'].create({'website_id': sitio.id}))
impulso.anuncio_ids.unlink()
impulso.banner_ids.unlink()
impulso.write({
    'activo': True, 'usar_anuncios': True, 'usar_portada': True, 'usar_banners': True, 'usar_chips': True,
    'usar_relampago': True, 'mostrar_progreso': True, 'usar_mas_vendidos': True, 'usar_nuevos': True,
    'usar_combos': True, 'usar_tarjetas': True, 'usar_ficha': True, 'usar_volumen': True, 'usar_compra_rapida': True,
    'usar_upsell_ficha': True, 'usar_stock_bajo': True,
    'usar_barra_movil': True, 'usar_upsell_carrito': True, 'usar_resumen_carrito': True, 'usar_envio_gratis': True,
    'inventario_confiable': True,  # SOLO de prueba: los números de este script son inventados
    'usar_oferta_diaria': True, 'oferta_diaria_pct': 10, 'oferta_diaria_cuantas': 2, 'usar_insignias': True,
    'usar_vende_rapido': True, 'usar_promos': True, 'usar_popup_salida': True, 'usar_recordatorio': True,
    'recordatorio_minutos': 1, 'usar_postcompra': True, 'usar_mi_cuenta': True,
    'envio_gratis_desde': 60.0, 'sello_texto': 'Entrega a domicilio', 'minimo_tambien': 2,
    'anuncio_ids': [
        (0, 0, {'tipo': 'campana', 'sequence': 1}),
        (0, 0, {'tipo': 'envio', 'sequence': 2}),
        (0, 0, {'tipo': 'texto', 'sequence': 3, 'texto': 'Pide hoy y recibe en tu casa', 'enlace': '/shop',
                'con_reloj': False}),
    ],
    'banner_ids': [
        (0, 0, {'titulo': 'Combos que sí ahorran', 'subtitulo': 'Llévalos juntos y paga menos', 'boton': 'Ver combos',
                'enlace': '/shop', 'estilo': 'dorado', 'sequence': 2}),
        (0, 0, {'titulo': 'Lo más pedido', 'subtitulo': 'Los favoritos de la semana', 'boton': 'Comprar',
                'enlace': '/shop', 'estilo': 'claro', 'sequence': 3}),
        (0, 0, {'titulo': 'Envío gratis', 'subtitulo': 'En compras de más de $60', 'boton': 'Aprovechar',
                'enlace': '/shop', 'estilo': 'marino', 'sequence': 4}),
        (0, 0, {'titulo': 'Nuevos productos', 'subtitulo': 'Recién llegados', 'boton': 'Descubrir',
                'enlace': '/shop', 'estilo': 'dorado', 'sequence': 5}),
    ],
})
# Promos «Lleva más, paga menos» de PRUEBA (reglas de ejemplo, no son de la tienda real)
impulso.promo_ids.unlink()
impulso.write({'promo_ids': [
    (0, 0, {'lleva': 2, 'paga': 1, 'alcance': 'productos', 'titulo': '2x1 de prueba',
            'producto_ids': [(6, 0, [por_clave['crema'].id, por_clave['mascarilla'].id])]}),
    (0, 0, {'lleva': 3, 'paga': 2, 'alcance': 'productos', 'titulo': 'Lleva 3, paga 2 (de prueba)',
            'producto_ids': [(6, 0, [por_clave['termo'].id, por_clave['organizador'].id, por_clave['bolsa'].id])],
            'hasta': fields.Date.today() + timedelta(days=5)}),
]})
impulso.write({'oferta_diaria_producto_ids': [
    (6, 0, [por_clave[k].id for k in ('lampara', 'cepillo', 'manta', 'difusor')])]})
env.cr.commit()
print('Listo: tienda de impulso de prueba encendida.')
