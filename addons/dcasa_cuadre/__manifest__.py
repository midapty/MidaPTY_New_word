{
    'name': "Tommalo — Cuadre contable",
    'summary': 'Revisa que las ventas (sin envío), la caja, lo que deben los clientes, el envío por pagar y el efectivo '
               'de los choferes cuadren entre sí; se ve en el cierre de mes',
    'description': """
Auditoría contable (2026-12-12). Pantalla Facturación › Reportes contables › Cuadre contable y un paso en el cierre de
mes: ventas del Inicio = facturas sin envío = Contabilidad; el envío por pagar = lo que dice el balance; la caja =
los pagos; por rendir = lo que tienen los choferes; clientes = facturas menos pagos; el ITBMS; el inventario y que
el debe sea igual al haber. Solo lee: nunca corrige nada. Todo lo que dependa de la contadora queda como pendiente.
""",
    'version': '19.0.1.0.0',
    'category': 'Accounting/Accounting',
    'author': "Tommalo",
    'website': 'https://tommalo.example',
    'license': 'LGPL-3',
    'depends': ['dcasa_invoice', 'dcasa_interfaz', 'dcasa_contabilidad', 'dcasa_envios', 'dcasa_cobro_entrega',
                'dcasa_pedidos', 'dcasa_choferes_cuentas', 'dcasa_socios', 'dcasa_camila', 'dcasa_nomina',
                'dcasa_abonos', 'website_dcasa'],
    'data': [
        'security/ir.model.access.csv',
        'views/cuadre_views.xml',
    ],
    'installable': True,
}
