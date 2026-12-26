{
    'name': 'Cierre de venta (web)',
    'summary': 'Carrito al lado, producto extra al pagar, premio por pagar antes y envío gratis desde un monto',
    'description': """
Las piezas de la tienda de impulso para cerrar la venta (docs/CIERRE_DE_VENTA.md). Nacen apagadas y se encienden en
Sitio web › Configuración › Tienda de impulso.

* Carrito al lado: se abre sobre la página, sin sacar al cliente de donde está.
* Producto extra: uno más con un toque en la pantalla de pago.
* Premio por pagar por adelantado: un descuento para quien no paga contra entrega. El porcentaje lo escribe Gerencia.
* Envío gratis desde un monto: la entrega a domicilio sale en $0 de verdad al pasar el monto.
* Pago en una sola página: datos, entrega y pago en la misma pantalla.
* Envío a la vista desde el carrito, y opiniones y garantía junto al total.
""",
    'version': '19.0.1.1.0',
    'category': 'Website/Website',
    'author': 'Equipo de la tienda',
    'license': 'LGPL-3',
    'depends': ['dcasa_impulso', 'dcasa_ubicacion', 'dcasa_abono_precio', 'website_dcasa', 'website_sale'],
    'data': [
        'data/producto_data.xml',
        'views/impulso_views.xml',
        'views/carrito_lateral_templates.xml',
        'views/pago_templates.xml',
        'views/pagina_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'dcasa_cierre_venta/static/src/scss/carrito_lateral.scss',
            'dcasa_cierre_venta/static/src/js/carrito_lateral.js',
            'dcasa_cierre_venta/static/src/js/pago_pagina.js',
        ],
        'website_dcasa.assets_internas': [
            'dcasa_cierre_venta/static/src/scss/pago.scss',
            'dcasa_cierre_venta/static/src/scss/pagina.scss',
        ],
    },
    'installable': True,
}
