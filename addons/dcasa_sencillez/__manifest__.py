# ruff: noqa: E501
{
    'name': "Sencillez: devolver o cambiar, anular o corregir y «¿Qué quiero hacer?»",
    'summary': "Lo difícil de Odoo en palabras de la tienda: «Devolver o cambiar», «Anular o corregir» y una pantalla "
               "«¿Qué quiero hacer?» con una tarjeta por cada situación del día.",
    'description': """
Para que nadie tenga que aprender contabilidad
==============================================

* **Devolver o cambiar** (``dcasa.devolver.cambiar``): desde un pedido o una factura se marca qué producto vuelve, por qué y
  si el cliente quiere su dinero o quiere otro producto. Por debajo hace la nota de crédito, devuelve el producto a la
  bodega y, si es un cambio, crea el pedido nuevo y le aplica lo que ya había pagado. El envío no se cuenta como venta.
* **Anular o corregir** (``dcasa.anular.corregir``): un solo botón para «me equivoqué» y «el cliente ya no lo quiere».
  Elige solo el camino correcto (cancelar, nota de crédito o devolución completa) y, si se quiere, deja lista una
  cotización nueva para rehacerla bien.
* **Reglas de devoluciones y cambios**: el plazo, los motivos y si se devuelve el envío los decide la dueña (con su
  abogada). De fábrica están vacíos o apagados; los motivos que vienen son una PROPUESTA y se cambian aquí mismo.
* **¿Qué quiero hacer?**: una pantalla con tarjetas por situación (vender, cobrar, entregar, corregir, mercancía,
  revisar), en el Inicio y en el menú.

No cambia la contabilidad: usa las notas de crédito, los pagos y las devoluciones de siempre (``dcasa_pedidos``).
""",
    'version': '19.0.1.0.0',
    'category': 'Sales/Sales',
    'author': "Equipo de la tienda",
    'license': 'LGPL-3',
    'depends': ['sale', 'sale_stock', 'account', 'stock', 'dcasa_base', 'dcasa_invoice', 'dcasa_pedidos',
                'dcasa_venta_guiada', 'dcasa_guia', 'dcasa_interfaz'],
    'data': [
        'security/ir.model.access.csv',
        'data/motivos.xml',
        'views/politica_views.xml',
        'views/devolver_cambiar_views.xml',
        'views/anular_corregir_views.xml',
        'views/documentos_views.xml',
        'views/centro_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dcasa_sencillez/static/src/scss/*.scss',
            'dcasa_sencillez/static/src/js/*.js',
            'dcasa_sencillez/static/src/xml/*.xml',
        ],
    },
    'installable': True,
    'application': False,
}
