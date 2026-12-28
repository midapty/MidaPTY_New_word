"""El abono en el pedido: se congela, no se manipula, y cada regla de "sin abono" (cifras de PRUEBA)."""
from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged

from .comun import POLITICA, TABLA, AbonoComun


@tagged('post_install', '-at_install')
class TestPedidoConAbono(AbonoComun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_abono()

    def test_cifras_reales_de_un_pedido(self):
        # $100 + ITBMS 7% = $107 + envío $5 = total; abono de prueba $20 por unidad.
        orden = self.pedido(cantidad=1)
        total = orden.amount_total
        propuesta = orden._dcasa_abono_propuesta()
        self.assertEqual(propuesta['abono'], 20.0)
        self.assertEqual(propuesta['saldo'], round(total - 20.0, 2))
        orden._dcasa_abono_elegir('abono', acepta=True)
        self.assertTrue(orden.dcasa_abono_elegido)
        self.assertEqual(orden.dcasa_abono_monto, 20.0)
        self.assertEqual(orden.dcasa_abono_saldo, round(total - 20.0, 2))
        self.assertEqual(orden._dcasa_monto_a_cobrar_ahora(), 20.0)
        self.assertEqual(orden._get_prepayment_required_amount(), 20.0)
        estado = orden._dcasa_abono_estado()
        self.assertEqual(estado['texto'], f'Hoy $20.00, al recibir ${total - 20.0:,.2f}')

    def test_dos_unidades_dos_abonos(self):
        orden = self.pedido(cantidad=2)
        self.assertEqual(orden._dcasa_abono_propuesta()['abono'], 40.0)

    def test_linea_sin_rango_va_completa(self):
        orden = self.pedido(cantidad=1, precio=10.0)     # $10 < $25: sin rango en ninguna línea
        self.assertIsNone(orden._dcasa_abono_propuesta())
        self.assertTrue(orden._dcasa_abono_motivo_no())

    def test_mixto_una_linea_con_rango_y_otra_completa(self):
        orden = self.pedido(cantidad=1)
        barato = self.env['product.product'].create({
            'name': 'Barato de prueba', 'type': 'consu', 'list_price': 10.0,
            'taxes_id': [Command.set(self.itbms.ids)]})
        orden.write({'order_line': [Command.create({'product_id': barato.id, 'product_uom_qty': 1})]})
        self.assertEqual(orden._dcasa_abono_propuesta()['abono'], 30.0, '$20 de la línea con rango + $10 completa')

    def test_el_monto_queda_congelado_aunque_la_tabla_cambie(self):
        orden = self.pedido(cantidad=1)
        orden._dcasa_abono_elegir('abono', acepta=True)
        self.Reglas._guardar_desde_pantalla(True, [(25, 50, 10), (50, 150, 40)], 'sube')
        self.assertEqual(orden._dcasa_abono_propuesta()['abono'], 40.0)
        self.assertEqual(orden.dcasa_abono_monto, 20.0)
        self.assertEqual(orden._dcasa_monto_a_cobrar_ahora(), 20.0)
        self.Reglas._guardar_desde_pantalla(True, TABLA, 'vuelve')

    def test_si_el_carrito_cambia_el_congelado_ya_no_vale_y_se_avisa(self):
        orden = self.pedido(cantidad=1)
        total_antes = orden.amount_total
        orden._dcasa_abono_elegir('abono', acepta=True)
        orden.order_line[:1].product_uom_qty = 2
        self.assertFalse(orden._dcasa_abono_vigente())
        self.assertEqual(orden._dcasa_monto_a_cobrar_ahora(), orden.amount_total, 'el abono viejo no cuadra: se pide '
                                                                                  'el total')
        self.assertGreater(orden.amount_total, total_antes)
        aviso = orden._dcasa_abono_refrescar()
        self.assertIn('hoy pagas $40.00 (antes $20.00)', aviso)
        self.assertEqual(orden.dcasa_abono_monto, 40.0)

    def test_sin_politica_no_hay_abono(self):
        self.company.dcasa_abono_condiciones = False
        orden = self.pedido()
        self.assertIn('política', orden._dcasa_abono_motivo_no())
        self.assertFalse(orden._dcasa_abono_estado()['ofrece'])
        with self.assertRaises(UserError):
            orden._dcasa_abono_elegir('abono', acepta=True)
        self.company.dcasa_abono_condiciones = POLITICA

    def test_sin_aceptar_no_se_congela(self):
        orden = self.pedido()
        with self.assertRaises(UserError):
            orden._dcasa_abono_elegir('abono', acepta=False)
        self.assertFalse(orden.dcasa_abono_elegido)

    def test_tabla_vacia_o_apagada_no_ofrece(self):
        self.Reglas._volver_a_sin_abono('prueba')
        orden = self.pedido()
        self.assertFalse(orden._dcasa_abono_estado()['ofrece'])
        self.assertEqual(orden._dcasa_monto_a_cobrar_ahora(), orden.amount_total)
        self.Reglas._guardar_desde_pantalla(True, TABLA, 'otra vez')

    def test_retiro_en_tienda_no_admite_abono(self):
        orden = self.pedido(carrier=self.retiro or False)
        if not self.retiro:
            self.skipTest('sin transportista de retiro en esta base')
        self.assertTrue(orden._dcasa_abono_motivo_no())

    def test_el_tope_se_mide_sobre_el_saldo(self):
        from odoo.addons.website_dcasa.models.contra_entrega import PARAMETRO_TOPE
        orden = self.pedido(cantidad=1)
        total = orden.amount_total
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_TOPE, str(total - 19))   # saldo = total-20 <= tope
        self.assertEqual(orden._dcasa_abono_motivo_no(), '')
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_TOPE, str(total - 21))   # saldo > tope
        self.assertTrue(orden._dcasa_abono_motivo_no())
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_TOPE, '0')

    def test_las_marcas_no_se_escriben_a_mano(self):
        orden = self.pedido()
        with self.assertRaises(UserError):
            orden.write({'dcasa_abono_monto': 1.0})
        with self.assertRaises(UserError):
            orden.write({'dcasa_abono_elegido': True})
        nuevo = self.env['sale.order'].create({
            'partner_id': self.cliente.id, 'dcasa_abono_elegido': True, 'dcasa_abono_monto': 1.0})
        self.assertFalse(nuevo.dcasa_abono_elegido)
        self.assertEqual(nuevo.dcasa_abono_monto, 0.0)

    def test_volver_a_pagar_todo_limpia_lo_congelado(self):
        orden = self.pedido()
        orden._dcasa_abono_elegir('abono', acepta=True)
        orden._dcasa_abono_elegir('completo')
        self.assertFalse(orden.dcasa_abono_elegido)
        self.assertEqual(orden._dcasa_monto_a_cobrar_ahora(), orden.amount_total)

    def test_cancelar_sin_pagar_limpia_y_con_abono_deja_nota(self):
        orden = self.pedido()
        orden._dcasa_abono_elegir('abono', acepta=True)
        orden._action_cancel()
        self.assertFalse(orden.dcasa_abono_elegido)

    # --- Por total de la compra ---------------------------------------------------------------------------------------

    def por_total(self):
        self.Reglas._guardar_desde_pantalla(True, TABLA, 'por total', modo='total', piso=34,
                                            tramos=[(40, 45), (80, 40), (0, 35)])

    def test_por_total_cuenta_el_envio_y_el_itbms(self):
        self.por_total()
        orden = self.pedido(cantidad=1)
        self.assertEqual(orden.amount_total, 112)          # 100 + 7 + 5
        orden._dcasa_abono_elegir('abono', acepta=True)
        self.assertEqual((orden.dcasa_abono_monto, orden.dcasa_abono_saldo), (40, 72), '39.20 sube a 40')
        self.assertEqual(orden._dcasa_monto_a_cobrar_ahora(), 40)
        self.Reglas._guardar_desde_pantalla(True, TABLA, 'vuelve a por precio')
        self.assertEqual(orden.dcasa_abono_monto, 40, 'lo congelado no cambia')
        self.assertEqual(self.pedido(cantidad=1)._dcasa_abono_propuesta()['abono'], 20)

    def test_pagar_al_recibir_solo_con_abono(self):
        orden = self.pedido(cantidad=1)
        self.assertEqual(orden._dcasa_contra_entrega_motivo(), '')
        self.env['ir.config_parameter'].sudo().set_param('dcasa_abono_precio.exigido', True)
        self.assertIn('abono', orden._dcasa_contra_entrega_motivo())
        self.assertNotIn(self.proveedor, self.ofrecidos(orden))
        with self.assertRaises(ValidationError):        # la petición a mano tampoco pasa
            self.elegir(orden)
        self.assertEqual(orden._dcasa_abono_motivo_no(), '', 'con abono, el saldo sí se paga al recibir')
