{
    'name': 'Píxel de TikTok',
    'summary': 'Mide visitas, productos vistos y carrito para los anuncios de TikTok, solo con las cookies aceptadas',
    'description': """
El negocio pega el ID del píxel en Sitio web › Configuración › Píxel de TikTok y lo enciende (docs/TIKTOK.md). Nace
apagado y vacío. Nada se descarga de TikTok sin que la persona acepte las cookies, ni en las páginas con sus datos.
""",
    'version': '19.0.1.0.0',
    'category': 'Website/Website',
    'author': 'Equipo de la tienda',
    'license': 'LGPL-3',
    'depends': ['website_dcasa', 'website_sale'],
    'data': ['views/ajustes_views.xml', 'views/templates.xml'],
    'assets': {'web.assets_frontend': ['dcasa_tiktok/static/src/js/tiktok.js']},
    'installable': True,
}
