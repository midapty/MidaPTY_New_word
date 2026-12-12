{
    'name': "Cobrar contra entrega con Yappy o tarjeta (el chofer, desde el QR de la factura)",
    'summary': 'El chofer cobra un pedido contra entrega con Yappy (solicitud al celular del cliente) o con tarjeta '
               '(QR o enlace para que el cliente pague en su celular) desde la página del QR. Nace APAGADO.',
    'description': """
Cobrar contra entrega con Yappy o tarjeta
=========================================

El enlace del QR de la factura (``/entrega/<secreto>``, de ``dcasa_ubicacion``) solo deja VER: el papel lo puede
tener el
cliente. Este módulo le agrega, **solo** para un pedido contra entrega que todavía no está pagado y **solo** para quien
trae la cookie firmada del repartidor (se pone al abrir ``/repartidor/<secreto>``, ``SameSite=Lax``), dos botones:

* **Cobrar con Yappy**: el chofer escribe (o confirma) el celular de Yappy del cliente y toca el botón de Yappy; el
  cliente aprueba en su app. Reutiliza ``_dcasa_yappy_iniciar`` (dcasa_pago_yappy), que ya estaba revisado.
* **Cobrar con tarjeta**: se muestra un QR (y un enlace para copiar) de la página de pago de Tilopay para que el cliente
  pague en SU celular. «Abrir aquí» (que el cliente teclee la tarjeta en el celular del chofer) queda como respaldo y
  APAGADO por defecto.

Reglas duras: el monto lo calcula SIEMPRE el servidor (nunca el navegador); un solo cobro abierto por pedido (índice
único); límites por IP, por pedido y por repartidor; CSRF y ``Sec-Fetch-Site`` en cada POST; nada de otros pedidos; CSP
propia; **el pago lo confirma SOLO la pasarela** (el aviso firmado de Yappy, la consulta a Tilopay o Caja con su botón),
nunca el chofer ni el navegador; idempotente y con candado de fila; si el efectivo ya estaba anotado, o si entra dinero
doble, el cobro pasa a «revisión» y Gerencia recibe una alerta. Cada intento queda en ``dcasa.cobro.entrega`` (quién,
cuándo, método, monto, estado), un libro que no se edita ni se borra. El libro del efectivo no se toca: lo cobrado por
Yappy o tarjeta no entra en «pendiente de rendir».

Se enciende en Ajustes › Sitio web › «Cobrar contra entrega con Yappy o tarjeta». Ver ``docs/COBRO_ENTREGA.md``.
""",
    'version': '19.0.1.0.0',
    'category': 'Inventory/Delivery',
    'author': "Tommalo",
    'website': 'https://tommalo.example',
    'license': 'LGPL-3',
    'depends': ['dcasa_base', 'dcasa_ubicacion', 'dcasa_pago_yappy', 'dcasa_pago_tilopay', 'website_dcasa',
                'account_payment', 'mail'],
    'data': [
        'security/ir.model.access.csv',
        'data/ir_cron.xml',
        'views/entrega_templates.xml',
        'views/cobro_templates.xml',
        'views/cobro_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
}
