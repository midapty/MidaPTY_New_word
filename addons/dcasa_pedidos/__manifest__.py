{
    'name': "Pedidos: estado simple, pantalla Pedido y línea de tiempo",
    'summary': "Un estado en español sencillo para cada pedido, vistas guardadas, una búsqueda única, la pantalla "
               "Pedido (pago, factura y entrega juntos) y su línea de tiempo. Solo lee: no mueve dinero ni existencias.",
    'description': """
Pedidos: estado simple (paquete A), pantalla «Pedido» y línea de tiempo (paquete B)
====================================================================================

Los campos y las vistas guardadas son de solo lectura; los botones seguros mueven dinero y existencias solo por los
caminos de Odoo y con los permisos de Caja y Gerencia.

* Paquete B: menú «Pedidos» (todos, por pagar, por enviar…), lista con estado, cobrado, por cobrar y variantes; en el
  pedido, tres tarjetas (pago, factura, entrega) y la línea de tiempo (``sale.order._dcasa_linea_tiempo()``: el
  chatter, las facturas, los cobros, la pasarela y las entregas con chofer, en orden y con los permisos de quien mira);
  columna «Variante» en las líneas del pedido y de la factura. Los botones seguros (paquete C) van en el mismo
  encabezado, en su propio grupo: esta pantalla no los toca.

* ``sale.order.dcasa_estado_simple`` (calculado y guardado, para poder filtrar): Por pagar, Abono recibido, Pagado, Por
  enviar, En camino, Entrega parcial, Entregado, Devuelto, Reembolsado o Cancelado. Se lee de la factura, los pagos (de
  la factura y de la pasarela), la entrega, el abono y el cobro del chofer; nadie lo escribe a mano. Las reglas están en
  ``motor/estado.py`` y la tabla de verdad en ``tests/test_tabla_de_verdad.py``.
* Campos de apoyo: ``dcasa_origen_web``, ``dcasa_tiene_abono``, ``dcasa_cobrado``, ``dcasa_por_cobrar``,
  ``dcasa_pago_pasarela`` y ``dcasa_reembolso_pendiente`` (nota de crédito publicada con dinero por devolver).
* Ocho vistas guardadas compartidas (Pedidos › Favoritos): pagados por la web, por despachar, contra entrega por
  cobrar, con abono, pendientes de pago, por facturar, cancelados y reembolsados, y variantes con poco stock.
* **Botones seguros** (paquete C): Cancelar pedido, Devolver al stock, Reembolsar, Marcar como pagado, Duplicar y Crear
  factura. Un asistente por botón con resumen de montos, motivo obligatorio, candado del pedido y nota en la línea de
  tiempo; el reembolso nunca pasa de lo cobrado y un pedido cancelado con cobro queda con «Reembolso pendiente».
* Una búsqueda única «Todo»: número de pedido, factura, cliente, teléfono, referencia de pago y producto o variante.
  Se agrega por herencia a la búsqueda de Odoo (no la reemplaza).
""",
    'version': '19.0.1.0.0',
    'category': 'Sales/Sales',
    'author': "Equipo de la tienda",
    'license': 'LGPL-3',
    'depends': ['sale', 'sale_stock', 'account', 'stock', 'payment', 'website_dcasa', 'dcasa_base', 'dcasa_abonos',
                'dcasa_abono_precio', 'dcasa_cobro_entrega', 'dcasa_choferes', 'dcasa_pago_tilopay',
                'dcasa_pago_yappy', 'dcasa_fe_pa'],
    'data': [
        'security/ir.model.access.csv',
        'views/wizard_views.xml',
        'views/sale_order_botones.xml',
        'views/sale_order_search.xml',
        'views/sale_order_salida.xml',
        'data/filtros.xml',
        'views/variante_views.xml',
        'views/sale_order_pedido_form.xml',
        'views/pedidos_lista_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dcasa_pedidos/static/src/scss/*.scss',
            'dcasa_pedidos/static/src/js/*.js',
            'dcasa_pedidos/static/src/xml/*.xml',
        ],
        'web.assets_tests': [
            'dcasa_pedidos/static/tests/tours/*.js',
        ],
    },
    'installable': True,
    'application': False,
}
