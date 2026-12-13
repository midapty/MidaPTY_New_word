{
    'name': "Socios (puntos y referidos)",
    'summary': "Programa de puntos y referidos de la tienda dentro de Odoo: puntos automáticos al pagarse "
               "la factura, referidos, premios, canjes, cumpleaños y app del socio con celular + PIN",
    'description': """
Socios
=============

Reglas del programa diseñado por Abrinay (repositorio DCasa-Referidos), llevadas
a Odoo para que haya un solo sistema:

* Economía en ``data/puntos.json`` (versionada en git). En esta copia todas sus cifras
  están en ``null`` (PENDIENTE) hasta que el dueño decida las suyas: sin ellas no se
  acredita ni se canjea nada y las ventas funcionan igual.
* Libro mayor inmutable (``dcasa.movimiento``): el saldo es la suma de asientos;
  las correcciones son asientos contrarios con motivo.
* La factura de Odoo pagada suma puntos sola; una nota de crédito o una
  cancelación los devuelve (y deshace el referido que disparó).
* Referidos con la PRIMERA compra que da puntos, nunca al registrarse; con topes de
  invitados y de puntos al mes.
* Premios y canjes con código que vence; los puntos se reservan al pedir.
* Regalo de cumpleaños automático (una vez al año, con compra previa).
* App del socio en /socios: se entra con celular + PIN (candado 5→15 min,
  10→24 h). Link para invitar: /r/<código> o ?ref=<código> en cualquier página.
* Socios en la web: catálogo público de premios en /socios/premios, puntos en el
  carrito de la tienda (parámetro dcasa_socios.puntos_en_carrito: 'premios' | 'todo')
  con reverso automático si el pedido se cancela, y cuenta unificada: el usuario de la
  tienda ve sus puntos en /my y /socios reconoce su sesión (misma ficha, llave celular).
* Misiones (puntos.json, sección «misiones»): registrarse, completar los datos (correo verificado y cumpleaños)
  y dejar una reseña publicada; una vez por socio, sin retroactivo, y sus puntos se usan después de la primera
  compra que dé puntos (models/misiones.py).
* Socios › Atender a un socio: la vendedora escribe el celular del cliente y lo afilia, le da acceso (un enlace
  de un solo uso a su WhatsApp o a su correo verificado con el que el cliente elige su PIN; nadie del equipo lo ve),
  lo desbloquea o le reenvía la verificación del correo; todo queda anotado en la ficha (models/atencion.py).
  «¿Olvidaste tu PIN?» en la web: el socio lo elige de nuevo con un enlace a su correo verificado (models/acceso.py).
* Socios › Reportes › Socios por puntos (solo Gerencia): los socios de mayor a menor puntos,
  con lo ganado, lo usado en premios, sus compras y la vendedora de la última. Solo lectura:
  todo sale del libro y de las compras al abrir la pantalla.
""",
    'version': '19.0.1.4.0',
    'category': 'Sales/Sales',
    'author': 'Equipo de la tienda',
    'license': 'LGPL-3',
    'depends': ['dcasa_base', 'dcasa_invoice', 'sale_management', 'account', 'website_sale'],
    'data': [
        'security/ir.model.access.csv',
        'security/dcasa_reglas_socios.xml',
        'data/product_data.xml',
        'data/premios_data.xml',
        'data/ir_cron_data.xml',
        'wizard/wizard_views.xml',
        'views/atender_views.xml',
        'wizard/premio_wizard_views.xml',
        'views/res_partner_views.xml',
        'views/dcasa_compra_views.xml',
        'views/dcasa_movimiento_views.xml',
        'views/premios_views.xml',
        'views/dcasa_canje_views.xml',
        'views/sale_order_views.xml',
        'views/report_invoice.xml',
        'views/socios_templates.xml',
        'views/correo_templates.xml',
        'views/website_sale_templates.xml',
        'views/portal_templates.xml',
        'views/res_config_settings_views.xml',
        'views/dcasa_socio_ranking_views.xml',
        'views/menus.xml',
        'views/vendedores_views.xml',
        'views/vendedores_templates.xml',
        'views/vendedores_ajustes_views.xml',
    ],
    'assets': {
        'website_dcasa.assets_internas': [
            'dcasa_socios/static/src/scss/socios.scss',
            'dcasa_socios/static/src/scss/premios.scss',
        ],
        'web.assets_frontend': [
        ],
        'web.assets_backend': [
            'dcasa_socios/static/src/scss/vendedores_ajustes.scss',
            'dcasa_socios/static/src/scss/atender.scss',
            'dcasa_socios/static/src/js/atender.js',
            'dcasa_socios/static/src/xml/atender.xml',
            'dcasa_socios/static/src/scss/premios_tablero.scss',
        ],
    },
    'installable': True,
    'application': True,
}
