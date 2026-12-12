"""Base común de las pruebas con base de datos. TODAS las cifras son DATOS DE PRUEBA (la tabla real nace vacía)."""
from odoo import Command
from odoo.addons.website_dcasa.tests.test_contra_entrega import ContraEntregaComun

TABLA = [(25.0, 50.0, 10.0), (50.0, 150.0, 20.0), (150.0, 300.0, 45.0)]     # DATOS DE PRUEBA
POLITICA = 'TEXTO DE PRUEBA: condición uno.\nTEXTO DE PRUEBA: condición dos.'


class AbonoComun(ContraEntregaComun):
    """Producto de $100 + ITBMS 7% (abono de prueba $20 por unidad), envío a domicilio de $5, política escrita y tabla
    encendida. ``precio=`` cambia el precio unitario del pedido."""

    @classmethod
    def preparar_abono(cls, con_tabla=True, con_politica=True):
        cls.preparar()
        cls.Reglas = cls.env['dcasa.abono.reglas']
        if con_politica:
            cls.company.dcasa_abono_condiciones = POLITICA
        if con_tabla:
            cls.Reglas._guardar_desde_pantalla(True, TABLA, 'datos de prueba')
        for codigo, ref in (('tilopay', 'dcasa_pago_tilopay.payment_provider_tilopay'),
                            ('yappy', 'dcasa_pago_yappy.payment_provider_yappy')):
            proveedor = cls.env.ref(ref)
            proveedor.state = 'test'
            proveedor.is_published = True

    def pedido_abono(self, cantidad=1, precio=None, envio=5.0):
        return self.pedido(cantidad=cantidad, precio=precio, envio=envio)
