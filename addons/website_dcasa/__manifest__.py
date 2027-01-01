{
    'name': "Sitio web",
    'summary': "Sitio web y tienda con la marca de la tienda, mantenido desde el código (sin constructor)",
    'description': """
Sitio web sobre el constructor de sitios y el eCommerce de Odoo (base de la tienda, copiada de la plantilla de origen y
dejada genérica):

* Marca provisional neutra: blanco, grises y un acento oscuro (PENDIENTE: colores de la tienda), cargados como paleta
del
  sitio (static/src/scss/primary_variables.scss): se pueden ajustar desde el editor sin tocar código.
* Portada simple: hero de texto (titular y subtítulo PENDIENTE, editables), carrusel de productos de la tienda con
  precio y «Agregar» en un clic, cobertura y contacto, y la banda final «Ver el catálogo».
* Ficha de producto con WhatsApp del producto y botón fijo en el celular; tienda a 4 columnas; datos estructurados.
* Pie de página sin datos inventados y botón flotante de WhatsApp, sin el crédito de Odoo.
* Animaciones de entrada (secciones y titulares) y opiniones de Google en una cinta en movimiento (data/resenas.json,
  hoy vacío: sin opiniones no sale).
* Fotos de producto en WebP (y JPEG de respaldo) al ancho justo: ``/dcasa/img/...``, generadas una vez y cacheadas un
  año en el borde (models/imagen.py).
* Enlaces al programa Socios (/socios): puntos, referidos y premios.
* Búsqueda: la lupa a la vista en el celular; la caja de la cabecera busca en el catálogo (/shop?search=…) y una
  tilde ya no da «no coincidió…»; sin resultados ofrece las categorías (Belleza, Hogar, Salud y Otros) y WhatsApp.
* Contacto, horario y opiniones de productos de quien los compró y pagó, publicadas solo si Gerencia las aprueba.
* Campaña del sitio (Black Weekend, Black Friday…): banda en la portada, página /promociones y etiqueta en las
  tarjetas de los productos marcados, solo dentro de la ventana de la campaña (models/black_weekend.py).
* Carrusel del hero con productos propios que Gerencia elige y ordena en Sitio web › Carrusel de la portada (vacío =
  las novedades, elegidas solas; apagado = hero de solo texto) (models/portada.py).
* Páginas legales (privacidad y términos): texto provisional que revisa la asesoría legal de la tienda.
* Pago contra entrega (models/contra_entrega.py): solo con entrega a domicilio y con la ubicación del cliente; el pedido
  aparta las existencias pero no se despacha hasta que el equipo lo confirma; «Cobrar al entregar» y «No se entregó».

* Plazo de entrega a domicilio (tanda 5, 2026-12-11): la frase de plazo que escribe el negocio (de fábrica no hay
ninguna: no
  se inventan días) en el paso de entrega, el pago, la confirmación, el correo de confirmación y Mi cuenta; solo con
  entrega a domicilio. Un ajuste del sitio, vacío = no se muestra (models/plazo_entrega.py).

* SEO técnico y medición (auditoría 2026-12-12, docs/SEO.md): título y descripción propios en cada página y al
  compartir, ``noindex`` del carrito y el pago, sitemap con fecha, datos estructurados (Organización, tienda, sitio,
  producto; la disponibilidad solo con su ajuste), ``/website/info`` solo para el personal, Search Console y los
  eventos de compra de Google Analytics 4 (``begin_checkout``, ``add_to_cart`` de un clic, ``purchase`` sin ITBMS),
  en Ajustes › Google Analytics.

Todo el contenido de las páginas es editable con el constructor de Odoo
(Sitio web > Editar), sin programador.
""",
    'version': '19.0.1.28.4',
    'category': 'Website/Website',
    'author': 'Equipo de la tienda',
    'license': 'LGPL-3',
    'depends': ['dcasa_base', 'dcasa_socios', 'dcasa_contactos', 'website_sale'],
    'data': [
        'security/dcasa_roles_website.xml',
        'security/ir.model.access.csv',
        'data/website_data.xml',
        'data/product_public_category_data.xml',
        'views/res_config_settings_views.xml',
        'views/apartados_views.xml',
        'views/contra_entrega_views.xml',
        'views/contra_entrega_reportes.xml',
        'views/transportista_views.xml',
        'views/pago_web_views.xml',
        'views/resenas_views.xml',
        'views/layout_templates.xml',
        'views/cabecera_templates.xml',
        'views/accesibilidad_templates.xml',
        'views/resenas_templates.xml',
        'views/black_weekend_templates.xml',
        'views/campana_views.xml',
        'views/portada_views.xml',
        'views/homepage_templates.xml',
        'views/paginas_marca_templates.xml',
        'views/paginas_templates.xml',
        'views/legal_templates.xml',
        'views/analitica_templates.xml',
        'views/analitica_ajustes_views.xml',
        'views/analitica_eventos_templates.xml',
        'views/seo_ajustes_views.xml',
        'views/seo_templates.xml',
        'data/website_menu_data.xml',
        'data/tienda_data.xml',
        'data/plazo_entrega_data.xml',
        'views/tienda_templates.xml',
        'views/plazo_entrega_templates.xml',
        'views/opiniones_templates.xml',
        'views/buscador_templates.xml',
        'views/nombres_cliente_templates.xml',
        'views/pago_templates.xml',
        'views/hora_corte_templates.xml',
        'data/seo_data.xml',
        'data/black_weekend_data.xml',
        'data/ir_cron_data.xml',
        'data/portada_data.xml',
        'data/titulos_es_data.xml',
        'views/errores_templates.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            'website_dcasa/static/src/scss/primary_variables.scss',
        ],
        'web.assets_frontend': [
            'website_dcasa/static/src/scss/tokens.scss',
            'website_dcasa/static/src/scss/fuentes.scss',
            'website_dcasa/static/src/scss/dcasa.scss',
            'website_dcasa/static/src/js/animaciones.js',
            'website_dcasa/static/src/js/carrito.js',
            'website_dcasa/static/src/js/carril.js',
            'website_dcasa/static/src/js/foto_grande.js',
            'website_dcasa/static/src/js/analitica.js',
            'website_dcasa/static/src/js/mapa.js',
            'website_dcasa/static/src/js/portada.js',
            'website_dcasa/static/src/js/pago_contra_entrega.js',
            'website_dcasa/static/src/js/filtros.js',
        ],
        # Estilos de las pantallas internas (carrito, pago, confirmación, cuenta, socios, cuarto, páginas de ubicación).
        # La
        # portada, la tienda, las categorías y las fichas NO los bajan (website.layout, layout_css_pantallas_internas):
        # velocidad en el celular. Los demás módulos agregan sus .scss a este paquete desde su propio manifiesto. El
        # orden
        # importa solo dentro de un módulo (plazo_entrega.scss usa las variables de pago.scss).
        'website_dcasa.assets_internas': [
            'website_dcasa/static/src/scss/tokens.scss',
            'website_dcasa/static/src/scss/pago.scss',
            'website_dcasa/static/src/scss/plazo_entrega.scss',
        ],
    },
    'installable': True,
}
