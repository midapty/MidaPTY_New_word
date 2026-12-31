"""Lo común de las pruebas de «Choferes en automático»: los choferes, los envíos por pagar y los pedidos contra entrega
(todo inventado). Se arma sobre ``CuentasComun`` (choferes + cuenta, diario y chofer de siempre de los envíos por
pagar)."""

import json
import os
from unittest.mock import patch

from odoo.addons.dcasa_choferes_cuentas.tests.common import FLETE, CuentasComun
from odoo.tests import new_test_user


class AutoComun(CuentasComun):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.startClassPatcher(patch.dict(os.environ, {'DCASA_PIN_PEPPER': 'pimienta-de-prueba'}))
        cls.cajera = new_test_user(
            cls.env,
            login='caja_auto',
            name='Caja Auto',
            groups='base.group_user,dcasa_base.group_caja,stock.group_stock_user',
        )
        cls.Estado = cls.env['dcasa.chofer.estado']
        cls.Liquidacion = cls.env['dcasa.chofer.liquidacion']
        cls.Movimiento = cls.env['dcasa.efectivo.movimiento']
        cls.diario_efectivo = cls.diario
        # Los choferes de ``ChoferesComun`` se crearon antes de que este módulo existiera en la clase: se preparan ya.
        (cls.luis | cls.mario)._preparar_cuentas()

    # -- pedidos contra entrega --------------------------------------------------------------------------------------

    def contra_entrega(self, chofer=None, facturar=True):
        """Un pedido contra entrega (con envío por pagar y su factura publicada), sin pagar. Con ``chofer``, su salida
        queda con el transportista de ese chofer (como si Caja se la diera). Devuelve ``(pedido, salida)``."""
        pedido, salida = self.venta(self.cliente_envio, [(self.lampara, 1), (self.flete, 1)], pago=0)
        pedido._dcasa_ce_escribir(dcasa_contra_entrega=True, dcasa_contra_entrega_por_confirmar=False)
        if facturar:
            factura = pedido._create_invoices()
            factura.action_post()
        if chofer:
            salida.dcasa_transportista_id = chofer.transportista_id
            self.env.flush_all()
        return pedido, salida

    def entrega_del(self, salida):
        return self.env['dcasa.chofer.entrega'].sudo().search([('picking_id', '=', salida.id)])

    def total_a_cobrar(self, pedido):
        return pedido._dcasa_debia_en_efectivo()

    def cobrar_efectivo_y_entregar(self, chofer, pedido, salida):
        """El chofer, desde su enlace: anota el efectivo y marca entregado. Devuelve el monto anotado."""
        monto = self.Movimiento.sudo()._anotar_del_chofer(salida, chofer)
        self.entrega_del(salida)._marcar(chofer, 'entregada', 'Entregado')
        return monto

    def entregado_sin_cobrar(self, salida, chofer):
        """Lo que hoy ya no se puede desde el celular (falta cobrar): queda así por una marca de antes o de Gerencia."""
        self.entrega_del(salida)._transicion(
            'entregada', 'tomada', tipo='entrega', origen='chofer', chofer_de=chofer, chofer_a=chofer, nota='ok'
        )

    def liquidar(self, chofer, usuario=None):
        usuario = usuario or self.ger
        return chofer.with_user(usuario)._liquidar()

    def abrir_enlace(self, chofer):
        return self.url_open(f'/repartidor/{chofer.sudo().transportista_id.token}')

    @staticmethod
    def json_de(respuesta):
        return json.loads(respuesta.text)


# El envío vale esto (la línea de flete del pedido de prueba).
ENVIO = FLETE
