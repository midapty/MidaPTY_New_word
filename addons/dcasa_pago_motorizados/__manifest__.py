{
    'name': 'Pago flexible a los motorizados',
    'summary': 'Contabilidad escoge cada cuánto se le paga a los motorizados: el mismo día, por semana, por quincena o '
               'por mes',
    'description': """
Cada cuánto se le paga a los motorizados (docs/PAGO_MOTORIZADOS.md).

* Contabilidad o Gerencia escoge: el mismo día, por semana, por quincena o por mes.
  Igual para todos o distinto para uno.
* Una fila por motorizado: lo que se le debe hasta el corte y lo que lleva después.
* Al marcarlo pagado queda un comprobante con los paquetes que cubre. Ningún paquete se paga dos veces.
* Cambiar la frecuencia no toca lo ya pagado.
* El motorizado ve en su celular lo que se le debe, cuándo es el corte y los pagos que recibió.
* No mueve dinero ni hace asientos, y no trae ninguna cifra.
""",
    'version': '19.0.1.0.0',
    'category': 'Inventory/Delivery',
    'author': 'Equipo de la tienda',
    'license': 'LGPL-3',
    'depends': ['dcasa_envio_zonas', 'dcasa_choferes_auto'],
    'data': [
        'security/ir.model.access.csv',
        'security/pago_security.xml',
        'data/actividad_data.xml',
        'views/pago_views.xml',
        'views/corte_views.xml',
        'views/frecuencia_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
}
