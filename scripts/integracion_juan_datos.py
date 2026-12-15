# ruff: noqa: F821  (`env` lo inyecta `odoo-bin shell`)
"""Datos de la prueba de integración de Juan (scripts/integracion_juan.sh). Se ejecuta con `odoo-bin shell`.

Solo para la base temporal de esa prueba, que se borra al terminar. Crea:

* algunos productos PUBLICADOS con precio, existencias y foto (y uno sin publicar, que el asistente no debe ver), y
* una vendedora (usuario interno del equipo de ventas) y la clave del administrador, que llegan por variables
  de entorno generadas al momento (nunca están en el repositorio);
* `web.base.url` = https://midapty.example, como en producción (el entrypoint la congela): de ahí salen las URL
  de los adjuntos y de las fotos, y el puente de WhatsApp solo acepta ese dominio.
"""
import os

from odoo import Command

CLAVE_ADMIN = os.environ['INTEGRACION_CLAVE_ADMIN']
CLAVE_VENDEDORA = os.environ['INTEGRACION_CLAVE_VENDEDORA']
# Un PNG de 1×1 píxel: la foto de los productos de prueba.
PNG = b'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='

parametros = env['ir.config_parameter'].sudo()
parametros.set_param('web.base.url', 'https://midapty.example')
parametros.set_param('web.base.url.freeze', 'True')

# Los datos de contacto de la empresa (los que lee horario_y_tienda): un correo de ejemplo, igual que el dominio.
env.company.sudo().write({'email': 'contacto@midapty.example'})

env.ref('base.user_admin').write({'login': 'admin', 'password': CLAVE_ADMIN})
vendedora = env['res.users'].search([('login', '=', 'vendedora_integra')])
if vendedora:   # la base se reutilizó: solo cambia la clave de esta corrida
    vendedora.write({'password': CLAVE_VENDEDORA})
else:
    vendedora = env['res.users'].with_context(no_reset_password=True).create({
        'name': 'Vendedora Integración', 'login': 'vendedora_integra', 'password': CLAVE_VENDEDORA,
        'group_ids': [Command.set([env.ref('base.group_user').id, env.ref('sales_team.group_sale_salesman').id])],
    })

# El catálogo de Tommalo nace vacío (dcasa_catalogo no trae productos): la prueba usa solo los productos que crea más
# abajo. Si una base reutilizada trae un producto de catálogo sin publicar, no se toca.

if env['product.template'].search_count([('default_code', '=', 'INT-LAMP')]):
    env.cr.commit()
    print('Los productos de la prueba ya existían (base reutilizada).')
    raise SystemExit(0)

itbms = env['brian.herramientas']._b_itbms_venta()
categoria = env['product.public.category'].create({'name': 'Iluminación Integración'})
almacen = env['stock.warehouse'].search([], limit=1)
base = {'type': 'consu', 'is_storable': True, 'sale_ok': True, 'is_published': True,
        'taxes_id': [Command.set(itbms.ids)], 'public_categ_ids': [Command.set(categoria.ids)]}
Plantilla = env['product.template']
productos = {
    'INT-LAMP': Plantilla.create({**base, 'name': 'Lámpara Roble de Prueba Integración', 'default_code': 'INT-LAMP',
                                    'list_price': 349.99, 'dcasa_medidas': 'Ancho × Largo: 160 × 200 cm',
                                    'description_sale': 'Lámpara de roble de prueba.', 'image_1920': PNG}),
    'INT-LAMP-M': Plantilla.create({**base, 'name': 'Lámpara Mediana de Prueba Integración',
                                    'default_code': 'INT-LAMP-M', 'list_price': 249.99, 'image_1920': PNG}),
    'INT-LAMP-PIE': Plantilla.create({**base, 'name': 'Lámpara de Pie de Prueba Integración',
                                      'default_code': 'INT-LAMP-PIE', 'list_price': 800.0, 'image_1920': PNG}),
    'INT-SECRETO': Plantilla.create({**base, 'name': 'Borrador Interno Integración', 'default_code': 'INT-SECRETO',
                                     'list_price': 10.0, 'is_published': False}),
}
for codigo, cantidad in (('INT-LAMP', 25), ('INT-LAMP-M', 3), ('INT-SECRETO', 9)):   # la de pie queda en 0: «agotado»
    env['stock.quant']._update_available_quantity(
        productos[codigo].product_variant_id, almacen.lot_stock_id, cantidad)

# «Crema de Prueba Plus»: un producto con tres tallas (L, XL y XXL), las tres a $55.00 y con 6, 2 y 9 unidades
# («disponible», «pocas» y «disponible»): lo que lee la sección 2a de la prueba.
talla = env['product.attribute'].create({
    'name': 'Talla Integración', 'create_variant': 'always',
    'value_ids': [Command.create({'name': nombre, 'sequence': orden})
                  for orden, nombre in enumerate(('L', 'XL', 'XXL'))],
})
cuidado = env['product.public.category'].create({'name': 'Cuidado Integración'})
crema = Plantilla.create({
    **base, 'public_categ_ids': [Command.set(cuidado.ids)],
    'name': 'Crema de Prueba Plus', 'default_code': 'INT-CREMA', 'list_price': 55.0, 'image_1920': PNG,
    'attribute_line_ids': [Command.create({'attribute_id': talla.id, 'value_ids': [Command.set(talla.value_ids.ids)]})],
})
tallas = crema.product_variant_ids.sorted(
    lambda v: v.product_template_variant_value_ids.product_attribute_value_id.sequence)
for variante, cantidad in zip(tallas, (6, 2, 9), strict=True):
    env['stock.quant']._update_available_quantity(variante, almacen.lot_stock_id, cantidad)

env.cr.commit()
print(f'Datos de la prueba de integración listos (vendedora id {vendedora.id}, {len(productos) + 1} productos).')
