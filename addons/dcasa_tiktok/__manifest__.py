{
    'name': 'Píxel de TikTok',
    'summary': 'Mide visitas, carrito y ventas pagadas para los anuncios de TikTok, solo con las cookies aceptadas',
    'description': """
El negocio pega el ID del píxel en Sitio web › Configuración › Píxel de TikTok y lo enciende (docs/TIKTOK.md). Nace
apagado y vacío. Nada se descarga de TikTok sin que la persona acepte las cookies, ni en las páginas con sus datos.
Las ventas pagadas las avisa el servidor, con su propio interruptor y su clave.
""",
    'version': '19.0.1.1.0',
    'category': 'Website/Website',
    'author': 'Equipo de la tienda',
    'license': 'LGPL-3',
    'depends': ['website_dcasa', 'website_sale', 'dcasa_meta_eventos'],
    'data': [
        'security/ir.model.access.csv',
        'data/ir_cron.xml',
        'views/ajustes_views.xml',
        'views/templates.xml',
        'views/venta_views.xml',
    ],
    'assets': {'web.assets_frontend': ['dcasa_tiktok/static/src/js/tiktok.js']},
    'installable': True,
}
