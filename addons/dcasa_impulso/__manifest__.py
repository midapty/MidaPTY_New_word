{
    'name': "Tommalo — Tienda de impulso",
    'summary': "Tienda de compra por impulso y urgencia (anuncios, ofertas con reloj real, combos, upsells), "
               "apagada de fábrica y con cada número sacado de datos reales",
    'description': """
La tienda de impulso de la marca (estilo Shein / Temu / Amazon): una portada llena de ofertas, tarjetas con el ahorro,
cuentas regresivas, combos, «Completa tu pedido» y una barra de compra fija en el celular.

**Reglas éticas (están escritas como pruebas, no solo como promesa)**

* Todo número sale del sistema: el precio de lista y el de oferta de la tarifa, la fecha de fin REAL de la campaña, las
  existencias de ``dcasa_base/disponibilidad.py`` y las opiniones ya publicadas. Nada se escribe a mano en una plantilla.
* Cuenta regresiva solo si hay una fecha de fin guardada; marca la hora del servidor (no la del celular), nunca se
  reinicia y al llegar a cero desaparece. Sin fecha, no existe.
* Sin existencias, ventas ni testimonios inventados. Sin «precio anterior» que nunca existió: el tachado es el precio de
  lista contra el precio que cobra la tarifa; el «precio de comparación» de Odoo NO se usa.
* Todo está APAGADO de fábrica: interruptor general y uno por componente (Sitio web › Configuración › Tienda de impulso).

**Componentes**: barra de anuncios, portada (banners, chips de categorías, ofertas relámpago, lo más vendido, nuevos,
combos), tarjetas con ahorro y estrellas reales, ficha (te ahorras, precios por volumen, compra rápida, «Completa tu
pedido», barra de envío gratis), carrito (cross-sell, ahorro total), combos de Odoo y barra inferior móvil.

Ver ``docs/IMPULSO.md``.
""",
    'version': '19.0.1.0.0',
    'category': 'Website/Website',
    'author': "Tommalo",
    'website': 'https://tommalo.example',
    'license': 'LGPL-3',
    'depends': ['website_sale', 'website_dcasa', 'dcasa_base', 'dcasa_catalogo', 'dcasa_mi_cuenta'],
    'data': [
        'security/ir.model.access.csv',
        'data/impulso_data.xml',
        'views/impulso_views.xml',
        'views/anuncios_templates.xml',
        'views/tarjeta_templates.xml',
        'views/portada_templates.xml',
        'views/ficha_templates.xml',
        'views/carrito_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'dcasa_impulso/static/src/scss/impulso.scss',
            'dcasa_impulso/static/src/js/impulso.js',
        ],
    },
    'installable': True,
}
