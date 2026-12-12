# ruff: noqa: E501
{
    'name': "Venta guiada: Nueva venta y Cobrar en un paso",
    'summary': "Una pantalla «Nueva venta» (cliente, productos, entrega, cobro, con el total por partes) y un solo botón "
               "«Cobrar» desde el pedido y desde la factura, con avisos claros de qué falta.",
    'description': """
Cotización → pedido → factura → pago, sin dar vueltas
=====================================================

* **Nueva venta** (``dcasa.venta.nueva``): cliente (o cliente nuevo con su celular), productos con su variante, entrega
  (retira o a domicilio, con el precio de la calculadora de envíos) y cobro. A la derecha, la vista previa: productos,
  envío e ITBMS por separado. Un aviso dice qué falta y los botones dicen lo que hacen: «Crear cotización», «Enviar por
  WhatsApp», «Confirmar y crear factura» y «Cobrar» (solo Caja y Gerencia). «Más datos» guarda lo que casi nadie toca.
* **Cobrar** (``dcasa.cobro.rapido``): un solo paso desde el pedido y desde la factura. Elige cómo pagó el cliente y
  cuánto; el resto se llena solo. No deja cobrar de más, sin cliente ni dos veces lo mismo.
* **Qué sigue**: en el pedido y en la factura, una frase con el próximo paso.

Reutiliza ``dcasa_pedidos`` (candados y notas), ``dcasa_abono_precio`` (tabla de abonos, solo se muestra) y
``dcasa_interfaz`` (el estilo del panel). No cambia la contabilidad: el dinero lo registra el asistente de Odoo.
""",
    'version': '19.0.1.0.0',
    'category': 'Sales/Sales',
    'author': "Equipo de la tienda",
    'license': 'LGPL-3',
    'depends': ['sale', 'account', 'dcasa_base', 'dcasa_invoice', 'dcasa_pedidos', 'dcasa_abono_precio',
                'dcasa_envios', 'dcasa_catalogo', 'dcasa_socios', 'dcasa_interfaz'],
    'data': [
        'security/ir.model.access.csv',
        'views/cobro_rapido_views.xml',
        'views/venta_nueva_views.xml',
        'views/documentos_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dcasa_venta_guiada/static/src/scss/venta_guiada.scss',
            'dcasa_venta_guiada/static/src/js/atajos.js',
            'dcasa_venta_guiada/static/src/xml/inicio.xml',
        ],
    },
    'installable': True,
    'application': False,
}
