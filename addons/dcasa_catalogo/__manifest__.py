{
    'name': "Catálogo",
    'summary': "Productos del catálogo de la tienda (belleza, hogar y salud) en inventario y tienda web",
    'description': """
Carga el catálogo del negocio en Odoo: el mismo producto para el inventario, las ventas y la tienda web.

* data/catalogo.json se escribe a mano con la lista del dueño (hoy vacío a propósito, PENDIENTE): un producto por
  línea de producto, con un atributo y sus valores en los datos y, en cada variante, su código, su precio exacto, sus
  existencias y el texto del dueño (campo «Presentación»). Ver docs/CATALOGO.md.
* Precios del archivo tal cual, como precio de lista, con el ITBMS de venta de la empresa que se suma (la misma regla
  que tenía la carga anterior); un precio que falta no se inventa (el producto no se crea).
* Existencias de la lista: entran como ajuste de inventario (con su motivo) solo al crear el producto.
* Sin fotos: el dueño las sube a mano en Odoo; lo que no tiene foto queda en inventario sin publicar en la web.
* Categorías (Belleza, Hogar, Salud, Otros), internas y de la tienda; en la tienda, cada producto en la suya (Fajas,
  Cuidado de la piel, Joyería…) según data/categorias_tienda.json (categorias_tienda.py).
* En Odoo: buscar por varias palabras, lista de productos con foto y cotización por WhatsApp en un clic.
* Disponibilidad en la ficha de la tienda («Disponible», «Quedan pocas» o «Agotado», nunca el número): la regla de
  dcasa_base/disponibilidad.py con las unidades libres de la variante elegida, la misma que dice Juan
  (``product.template._dcasa_disponibilidad``). Comprar o no comprar no cambia.
* Black Weekend: marca por código los productos de catalogo.BLACK_WEEKEND (hoy vacía). La ventana de la campaña vive
  en website_dcasa.
* Existencias de prueba solo en staging (dcasa_catalogo.stock_prueba; producción siempre 0).
* Inventario de un sistema anterior (data/inventario_anterior.csv, hoy solo el encabezado): existencias y precio por
  código; los códigos nuevos entran como productos sin publicar.
* Stock ordenable en Productos (campo dcasa_stock, guardado en cada producto): la lista de Productos ordena, filtra
  y suma por stock, precio y categoría para elegir qué empujar en una campaña; Productos abre en lista.
* Existencias por variante (dcasa_existencias_variantes): lo que hay de cada medida o color, lo mismo que suma el
  Stock, para el interruptor «Existencias: Por variante» de la lista de Productos (dcasa_interfaz). Se lee para toda
  la página de una vez y solo lo lee el personal.
* Código público (MP-K7M4PX) a la vista en la ficha del producto, columna opcional en la lista y buscable en
  Productos y en las cotizaciones (el campo y el sorteo viven en dcasa_base).
* Combos que se arman en la venta (una pieza base + una pieza que la acompaña): botón «Armar combo» en la
  cotización; cada pieza puede tener su «Precio en combo» por medida, que pone Gerencia en Ventas › Productos ›
  Precios en combo. Reglas en el servidor (models/combo_armable.py). Ver docs/OPERACION.md.
* Promoción por pares («2 por $35.00»): «Precio por par» de cada
  variante (solo Gerencia; también puede venir en data/catalogo.json). Cada par va a ese precio y una suelta a su
  precio normal, igual en la web, el chat, Juan y el panel (models/precio_par.py). Ver docs/CATALOGO.md.
* El combo de la campaña en la tienda: el carrito cobra la pieza de la oferta + una pieza de su lista al total del
  combo (nunca el combo de siempre, nunca más caro que las piezas sueltas); la ficha lo ofrece con «Te ahorras» y
  «Agregar el combo al carrito», con un selector «Solo la pieza» / «Pieza + acompañante» y las agotadas fuera de la
  lista (models/combo_web.py, controllers/combo.py). Las piezas y los precios los pone la dueña.
* Idempotente: volver a correr la carga solo crea lo que falta; no pisa lo que se cambió en Odoo (precios, fotos,
  textos, existencias).
""",
    'version': '19.0.2.7.0',
    'category': 'Sales',
    'author': 'Equipo de la tienda',
    'license': 'LGPL-3',
    'depends': ['dcasa_base', 'website_dcasa', 'website_sale_stock'],
    'data': [
        'data/product_category_data.xml',
        'data/ir_cron_data.xml',
        'views/backend_views.xml',
        'views/codigo_publico_views.xml',
        'views/copiar_views.xml',
        'views/product_templates.xml',
        'views/combos_views.xml',
        'views/precios_de_hoy_views.xml',
        'views/report_combos.xml',
        'security/ir.model.access.csv',
        'views/productos_limpios_views.xml',
        'views/kits_views.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'dcasa_catalogo/static/src/scss/catalogo.scss',
            'dcasa_catalogo/static/src/js/disponibilidad.js',
            'dcasa_catalogo/static/src/xml/disponibilidad.xml',
            'dcasa_catalogo/static/src/js/combo_web.js',
        ],
        'web.assets_backend': [
            'dcasa_catalogo/static/src/combo/armar_combo.js',
            'dcasa_catalogo/static/src/combo/armar_combo.xml',
            'dcasa_catalogo/static/src/combo/armar_combo.scss',
        ],
    },
    'post_init_hook': '_dcasa_catalogo_post_init',
    'installable': True,
}
