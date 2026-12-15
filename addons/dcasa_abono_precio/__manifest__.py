{
    'name': "MidaPTY — Abono mínimo por precio",
    'summary': "Pago completo o reserva con abono: una tabla «precio → abono mínimo» que ajusta Gerencia (nace vacía), "
               "con "
               "versiones que solo rigen hacia adelante, monto congelado en el pedido y saldo al recibir",
    'description': """
Abono mínimo por precio
=======================

**TODO apagado de fábrica.** La tabla nace VACÍA: sin rangos (o apagada) solo hay pago completo. No trae ninguna cifra;
las decide la dueña y se escriben en Sitio web › Configuración › «Abono mínimo por precio» (Gerencia y administradores).

* **Versiones** (``dcasa.abono.reglas``, mismo patrón de ``dcasa.vend.reglas``): cada cambio es una fila nueva que NO se
  edita
  ni se borra y solo rige hacia adelante. «Volver a sin abono» es otra versión más. Guardar con «versión vista».
* **Validaciones** (el servidor las exige): sin traslape, «desde» incluido y «hasta» excluido (el último rango incluye
  su
  «hasta»), abono mayor que 0, con 2 decimales y MENOR que el precio inicial de su rango.
* **Cálculo por línea**: el precio unitario que paga el cliente (sin ITBMS y con la oferta ya aplicada) decide el rango;
  lo que no cae en ningún rango va completo; el envío y el ITBMS van en el saldo. Si nada cae en un rango, no hay abono.
* **El monto se congela en el pedido** al elegir «Reservar con abono» (monto, versión de la tabla, desglose, firma del
  carrito
  y la política aceptada). Si el carrito cambia se recalcula y se avisa; un cambio de la tabla no toca lo congelado.
* **Tilopay y Yappy** cobran el abono con UNA sola función de cifras (``sale.order._dcasa_monto_a_cobrar_ahora``); el
  monto de
  la transacción tiene que ser EXACTAMENTE el que dice el servidor.
* **Después del abono** el pedido queda «Abono recibido» y se marca como contra entrega: el saldo se cobra al entregar
  («Cobrar al entregar» = total − cobrado). El chofer lo puede tomar solo cuando una persona confirmó el pedido.
* **Sin política escrita no hay botón de abono**: las condiciones se escriben en Ajustes › Empresas (dcasa_abonos) y
  nacen
  PENDIENTES. El cliente las acepta con una casilla y el texto aceptado queda en el pedido.
* **«Tu pedido se despacha en N días hábiles»**: un solo ajuste (``dcasa_abono_precio.dias_de_despacho``); vacío = no se
  muestra. Es la MISMA fuente que el plazo de la entrega a domicilio de ``website_dcasa`` (el texto que escribe la dueña
  gana; sin texto, esta frase): una sola frase, sin duplicados y sin días inventados (``models/plazo.py``).
* Contabilidad: el camino de siempre (factura completa en el primer abono, pagos parciales). Queda marcado para la
  contadora el
  ITBMS del anticipo y la factura electrónica.
""",
    'version': '19.0.1.0.0',
    'category': 'Website/Website',
    'author': "MidaPTY",
    'license': 'LGPL-3',
    'depends': ['website_sale', 'website_dcasa', 'dcasa_base', 'dcasa_abonos', 'dcasa_choferes', 'dcasa_pago_tilopay',
                'dcasa_pago_yappy'],
    'data': [
        'security/ir.model.access.csv',
        'views/ajustes_views.xml',
        'views/tienda_templates.xml',
    ],
    'assets': {
        'website_dcasa.assets_internas': [
            'dcasa_abono_precio/static/src/scss/abono.scss',
        ],
        'web.assets_frontend': [
            'dcasa_abono_precio/static/src/js/abono.js',
        ],
    },
    'installable': True,
    'application': False,
}
