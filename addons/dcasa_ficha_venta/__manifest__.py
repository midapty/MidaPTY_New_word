{
    'name': 'Ficha que vende (web)',
    'summary': 'Paquetes de 2 y 3, fecha estimada, «Paga al recibir», guía de tallas, «Quedan 3» y opiniones con foto',
    'description': """
Seis piezas de la tienda de impulso para la página del producto (docs/FICHA_QUE_VENDE.md). Nacen apagadas y sin cifras,
y se encienden en Sitio web › Configuración › Tienda de impulso.

* Paquetes: un descuento por llevar 2 o 3 del mismo producto, que el carrito cobra de verdad.
* Fecha estimada de entrega, calculada con los días hábiles que escribe el negocio.
* «Paga al recibir» junto al botón, solo si ese pago de verdad se ofrece para ese producto.
* Guía de tallas por producto o por categoría.
* «Quedan 3» de la talla elegida, con el inventario real.
* Foto del cliente en su opinión, que se publica solo si Gerencia la aprueba.
""",
    'version': '19.0.1.0.0',
    'category': 'Website/Website',
    'author': 'Equipo de la tienda',
    'license': 'LGPL-3',
    'depends': ['dcasa_impulso', 'dcasa_cierre_venta', 'dcasa_abono_precio', 'dcasa_catalogo', 'dcasa_mi_cuenta',
                'website_dcasa', 'website_sale_stock'],
    'data': [
        'security/ir.model.access.csv',
        'views/guia_tallas_views.xml',
        'views/impulso_views.xml',
        'views/resena_views.xml',
        'views/ficha_templates.xml',
        'views/carrito_templates.xml',
        'views/opiniones_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'dcasa_ficha_venta/static/src/scss/ficha_venta.scss',
            'dcasa_ficha_venta/static/src/js/ficha_venta.js',
        ],
    },
    'installable': True,
}
