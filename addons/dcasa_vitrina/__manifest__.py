{
    'name': "Vitrina",
    'summary': "La cara de la tienda: portada por categorías, una sola tarjeta de producto, ficha de venta y textos "
               "del catálogo ordenados, con las medidas y la marca de la tienda",
    'description': """
La vitrina de la tienda (docs/VITRINA.md), encima de ``website_dcasa`` y de la tienda de impulso, para que esos dos
sigan siendo espejo de la tienda de referencia y lo propio de esta tienda viva aquí:

* Portada: hero azul marino con un mosaico de 4 fotos reales y su precio; categorías en burbujas con la foto de un
  producto real y cuántos hay; beneficios reales (entrega, formas de pago habilitadas, WhatsApp si hay número);
  la campaña y las ofertas de la tienda de impulso si están encendidas; Novedades; y una sección por categoría
  (Belleza, Hogar, Salud, Otros), primero lo que tiene existencias.
* Una sola tarjeta de producto en toda la vitrina, con insignias solo de datos reales (oferta, nuevo, más vendido,
  quedan pocas, agotado) y «Agregar» a lo ancho. La tarjeta de /shop toma las mismas medidas.
* Ficha: categoría e insignias arriba, puntos clave junto al botón (las viñetas de la propia descripción), la
  descripción completa y ordenada debajo con sus datos, y «También te puede gustar».
* Lo que lee el cliente, ordenado al pintar (nada cambia en lo guardado): el nombre sin la referencia del proveedor y
  la descripción sin párrafos vacíos, sin títulos en MAYÚSCULAS de varios tamaños y sin líneas del proveedor
  (existencias de su bodega, enlaces a carpetas).

Nada inventa: ni precios, ni descuentos, ni cifras, ni promesas.
""",
    'version': '19.0.1.0.0',
    'category': 'Website/Website',
    'author': 'Equipo de la tienda',
    'license': 'LGPL-3',
    'depends': ['website_dcasa', 'dcasa_impulso', 'dcasa_catalogo', 'dcasa_meta_eventos'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/producto_views.xml',
        'views/tarjeta_templates.xml',
        'views/portada_templates.xml',
        'views/ficha_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'dcasa_vitrina/static/src/scss/vitrina.scss',
            'dcasa_vitrina/static/src/js/vitrina.js',
        ],
    },
    'installable': True,
}
