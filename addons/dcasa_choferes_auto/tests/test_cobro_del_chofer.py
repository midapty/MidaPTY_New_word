"""El cobro con Yappy o tarjeta del chofer: la entrega queda hecha sola, sale en su cuenta y el QR se cierra."""

from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.addons.dcasa_cobro_entrega.tests.common import HttpCobro, Pasarelas
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestCobroDelChofer(HttpCobro, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_cobro()

    def setUp(self):
        super().setUp()
        self.encender()
        self.orden = self.asignar()
        self.como(self.uno)
        # El enlace «uno» es el de un chofer de /choferes (un solo motorizado, no dos mundos).
        self.chofer = (
            self.env['dcasa.chofer']
            .sudo()
            .create({'name': 'Moto Inventado', 'celular': '6000-7001', 'transportista_id': self.uno.id})
        )
        self.salida_ = self.salida(self.orden)
        self.salida_._seguir_al_transportista()
        self.fila = self.env['dcasa.chofer.entrega'].sudo().search([('picking_id', '=', self.salida_.id)])

    def pagar_con_yappy(self):
        with Pasarelas():
            cobro = self.abrir_cobro(self.orden, 'yappy')
            self.aviso_yappy(cobro.transaction_id, 'E')
        self.env.invalidate_all()
        return cobro

    def test_el_pedido_del_enlace_ya_es_entrega_del_chofer(self):
        self.assertEqual((self.fila.estado, self.fila.chofer_id), ('tomada', self.chofer))

    def test_pagar_con_el_boton_deja_la_entrega_hecha_y_atribuida_al_chofer(self):
        cobro = self.pagar_con_yappy()
        self.assertEqual(cobro.estado, 'pagado')
        self.assertEqual((self.fila.estado, self.fila.chofer_id), ('entregada', self.chofer))
        libro = self.fila.evento_ids.sorted('id')[-1]
        self.assertEqual((libro.a_estado, libro.origen), ('entregada', 'chofer'))
        self.assertEqual(self.salida_.state, 'assigned', 'Bodega sigue validando la salida: no se toca el inventario')
        # Sale en su cuenta como «esperando a Bodega», con el pedido y sin decirle lo que se le debe.
        esperando = self.chofer._cuenta_pendiente()['esperando']
        self.assertEqual(esperando.order_id, self.orden)

    def test_pagar_dos_veces_el_aviso_no_repite_nada(self):
        cobro = self.pagar_con_yappy()
        lineas = len(self.fila.evento_ids)
        cobro._dar_por_entregada_del_chofer()
        self.env.invalidate_all()
        self.assertEqual(len(self.fila.evento_ids), lineas)

    def test_un_enlace_sin_chofer_no_cambia(self):
        orden = self.asignar(self.dos)
        with Pasarelas():
            self.como(self.dos)
            cobro = self.abrir_cobro(orden, 'yappy')
            self.aviso_yappy(cobro.transaction_id, 'E')
        self.env.invalidate_all()
        self.assertEqual(cobro.estado, 'pagado')
        self.assertFalse(self.env['dcasa.chofer.entrega'].sudo().search([('order_id', '=', orden.id)]))

    def test_el_qr_se_cierra_cuando_se_entrega_y_se_pago_todo(self):
        enlace = self.entrega_de(self.orden)
        self.assertTrue(enlace._abierta())
        self.pagar_con_yappy()
        self.assertTrue(enlace._abierta(), 'un rato después de pagar la pantalla sigue abierta')
        self.fila.sudo().cerrada_el = fields.Datetime.now() - timedelta(hours=3)
        self.assertFalse(enlace._abierta(), 'pasado el rato, el papel ya no muestra la casa del cliente')

    def test_el_qr_no_se_cierra_si_falta_cobrar(self):
        self.fila._transicion(
            'entregada', 'tomada', tipo='entrega', origen='chofer', chofer_de=self.chofer, chofer_a=self.chofer,
            nota='ok'
        )
        self.fila.sudo().cerrada_el = fields.Datetime.now() - timedelta(hours=3)
        self.assertTrue(self.entrega_de(self.orden)._abierta(), 'entregó pero falta cobrar: sigue abierta')

    def test_con_un_abono_el_mensaje_dice_la_verdad(self):
        with patch.object(type(self.orden), '_dcasa_ya_cobrado', return_value=50.0):
            motivo = self.orden._dcasa_cobro_motivo(self.uno)
        self.assertIn('abono', motivo)
        self.assertNotIn('Ya hay un cobro', motivo)
