{
    'name': 'Catálogo Tommalo (desde Dropi Panamá)',
    'summary': 'Productos de TOMMALO-PANAMA con tallas, colores, fotos, descripciones y precios',
    'description': """
Carga en Odoo 19 el catálogo exportado de Dropi Panamá (proveedor TOMMALO-PANAMA).

* data/catalogo.json y data/fotos/ los genera scripts/05_modulo_odoo.py desde la exportación.
* data/config.json: publicar, existencias, impuesto, costo, códigos propios, contacto.
* Idempotente: volver a correr la carga solo crea lo que falta.
""",
    'version': '19.0.1.0.0',
    'category': 'Sales',
    'author': "D'CASA Panamá",
    'license': 'LGPL-3',
    'depends': ['dcasa_catalogo', 'stock'],
    'data': [],
    'post_init_hook': '_tommalo_post_init',
    'installable': True,
}
