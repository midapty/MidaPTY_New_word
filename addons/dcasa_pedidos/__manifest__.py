{
    'name': "Pedidos: estado simple, campos y filtros",
    'summary': "Un estado en español sencillo para cada pedido (Por pagar, Abono recibido, Por enviar, En camino, "
               "Entregado…), vistas guardadas y una búsqueda única. Solo lee: no mueve dinero ni existencias.",
    'description': """
Pedidos: la base de la pantalla «Pedido» (paquete A)
====================================================

Los campos y las vistas guardadas son de solo lectura; los botones seguros mueven dinero y existencias solo por los
caminos de Odoo y con los permisos de Caja y Gerencia.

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
        'data/filtros.xml',
    ],
    'installable': True,
    'application': False,
}
