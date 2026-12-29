{
    'name': 'Choferes en automático: alta simple, asignación, enlace, liquidación y alertas',
    'summary': 'La persona solo registra a cada chofer (nombre, celular, zona, tarifa y forma de pago); el enlace, el '
    'contacto para pagarle, la asignación sugerida, el estado de cuenta con «Liquidar», el resumen y las '
    'alertas en la campana salen solos.',
    'description': """
Choferes en automático
======================

Une lo que ya existía (``dcasa_choferes``: la pantalla /choferes; ``dcasa_envios``: lo que se le debe por cada envío;
``dcasa_cobro_entrega``: cobrar con Yappy o tarjeta desde el enlace; ``dcasa_ubicacion`` y ``website_dcasa``: el enlace
/repartidor y el libro del efectivo) para que la persona SOLO tenga que registrar los datos de cada chofer.

* **Alta simple** (Envíos › Choferes › Nuevo): nombre, celular, zona, tarifa y forma de pago. Al guardar salen solos el
  enlace de repartidor (con su QR), el contacto para pagarle y un PIN temporal.
* **Asignación sugerida** (Envíos › Asignar entregas): reparte las entregas listas por zona y por carga; un clic.
* **Enlace del chofer** (sin instalar nada): sus entregas, «Ya entregué» y «Anoté el efectivo», y para Yappy o tarjeta
  el cobro de ``dcasa_cobro_entrega``.
* **Estado de cuenta y «Liquidar»**: efectivo que debe entregar, lo que se le debe por sus envíos y el saldo; al
  liquidar se anotan solos la entrega del efectivo, la factura y el pago del envío (reutiliza «Pagar al chofer»).
* **Resumen** diario o semanal por chofer y **alertas en la campana** (entrega sin cobrar, efectivo sin entregar,
  entregas atrasadas, falta la cuenta de envíos por pagar).

El envío NO es venta: este módulo no escribe ni ingresos ni gastos; solo usa la cuenta de «envíos por pagar» de
``dcasa_envios``.
""",
    'version': '19.0.1.2.0',
    'category': 'Inventory/Delivery',
    'author': 'MidaPTY',
    'website': 'https://midapty.com',
    'license': 'LGPL-3',
    'depends': ['dcasa_choferes_cuentas', 'dcasa_cobro_entrega', 'dcasa_barras', 'mail'],
    'data': [
        'security/ir.model.access.csv',
        'security/auto_security.xml',
        'data/auto_data.xml',
        'views/tarjetas.xml',
        'views/chofer_views.xml',
        'views/alta_views.xml',
        'views/sugerir_views.xml',
        'views/estado_cuenta_views.xml',
        'views/liquidacion_views.xml',
        'views/resumen_views.xml',
        'views/ajustes_views.xml',
        'views/repartidor_templates.xml',
        'views/mi_cuenta_templates.xml',
        'views/cobrar_templates.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dcasa_choferes_auto/static/src/css/choferes_auto.css',
            'dcasa_choferes_auto/static/src/js/asignar_sin_aviso.js',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'installable': True,
}
