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
* Los pedidos de la ciudad se juntan para un viaje; si no se juntan a tiempo, Gerencia los pasa a la mensajería.
* Con abono, el saldo se paga al recibir con el reparto propio y antes de que salga con la mensajería.
* Lo que se le debe a cada motorizado por paquete, con sus montos como ajustes.
* En el paso de entrega sale el precio de cada opción y se marca la más económica.
* Nadie paga sin un envío con precio (o gratis), con ninguna forma de pago («No cobrar sin envío»).
* A dónde no vamos: provincias, lugares o todas las islas sin entrega, con cualquiera que reparta.
* Retiro en agencia: el cliente escoge cuál y marca que lo retira él.
* Juan y su enlace de pago usan estas mismas tarifas.
* Brian: ver cómo está, cargar una lista de tarifas y encenderlo con sus ajustes en un solo paso.
* Sin ninguna cifra de fábrica: las tarifas y lo que se descuenta los escribe Gerencia.
""",
    'version': '19.0.1.4.0',
    'category': 'Inventory/Delivery',
    'author': 'Equipo de la tienda',
    'license': 'LGPL-3',
    'depends': ['dcasa_brian', 'dcasa_ubicacion', 'dcasa_envios', 'dcasa_choferes', 'dcasa_abono_precio',
                'dcasa_cierre_venta', 'website_dcasa', 'website_sale'],
    'data': [
        'security/ir.model.access.csv',
        'security/motorizado_security.xml',
        'views/tarifa_views.xml',
        'views/no_vamos_views.xml',
        'views/parte_views.xml',
        'views/agencia_views.xml',
        'views/responsable_views.xml',
        'views/viaje_views.xml',
        'views/motorizado_views.xml',
        'views/ajustes_views.xml',
        'views/checkout_templates.xml',
        'views/pedido_views.xml',
    ],
    'assets': {
        'website_dcasa.assets_internas': [
            'dcasa_envio_zonas/static/src/scss/zonas.scss',
        ],
        'web.assets_frontend': [
            'dcasa_envio_zonas/static/src/interactions/zona_agencia.js',
        ],
    },
    'installable': True,
}
