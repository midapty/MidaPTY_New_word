{
    'name': 'Envío por provincia (web)',
    'summary': 'El precio del envío por provincia, con reparto propio y una empresa de mensajería, y el más económico '
               'marcado al pagar',
    'description': """
El envío de la tienda web por provincia (docs/ENVIO_POR_PROVINCIA.md). Apagado de fábrica.

* Tarifas por provincia (y, si hace falta, por distrito) de dos servicios: reparto propio y mensajería.
* Lo que el precio de cada producto ya trae para el envío se descuenta, para no cobrarlo dos veces.
* «Envío incluido o aparte»: saca esa parte de los precios y la devuelve, sin restar ni sumar dos veces.
* Una diferencia pequeña la pone la tienda, si a la compra le queda el margen mínimo.
* En el paso de entrega sale el precio de cada opción y se marca la más económica.
* Sin ninguna cifra de fábrica: las tarifas y lo que se descuenta los escribe Gerencia.
""",
    'version': '19.0.1.0.0',
    'category': 'Inventory/Delivery',
    'author': 'Equipo de la tienda',
    'license': 'LGPL-3',
    'depends': ['dcasa_ubicacion', 'dcasa_envios', 'website_dcasa', 'website_sale'],
    'data': [
        'security/ir.model.access.csv',
        'views/tarifa_views.xml',
        'views/parte_views.xml',
        'views/agencia_views.xml',
        'views/responsable_views.xml',
        'views/ajustes_views.xml',
        'views/checkout_templates.xml',
    ],
    'assets': {
        'website_dcasa.assets_internas': [
            'dcasa_envio_zonas/static/src/scss/zonas.scss',
        ],
    },
    'installable': True,
}
