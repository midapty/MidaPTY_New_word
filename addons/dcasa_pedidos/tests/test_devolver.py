"""Devolver al stock: la mercancía que ya salió vuelve a la bodega (devolución de Odoo recibida); no mueve dinero y por eso
muestra siempre los dos lados."""
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged

from .comun_acciones import TOTAL, AccionesComun


@tagged('post_install', '-at_install')
class TestDevolver(AccionesComun, TransactionCase):

    def test_entrega_que_no_salio_se_niega_y_manda_a_cancelar(self):
        orden = self.mostrador()
        asistente = self.devolver(orden)
        self.assertIn('Cancelar pedido', asistente.bloqueo)
        with self.assertRaises(UserError):
            asistente.action_confirmar()

    def test_devuelve_todo_y_el_estado_pasa_a_devuelto_sin_mover_dinero(self):
        antes = self.existencias()
        orden, factura = self.facturada(pagada=True)
        self.entregada(orden)
        asistente = self.devolver(orden, motivo='Vino roto')
        self.assertEqual(asistente.bloqueo, '')
        self.assertIn('NO devuelve dinero', asistente.resumen)
        self.assertIn('Producto:', asistente.resumen)
        self.assertIn('Gerencia usa «Reembolsar»', asistente.resumen, 'avisa que falta el dinero')
        asistente.action_confirmar()
        retorno = orden.picking_ids.filtered(lambda p: p.picking_type_code == 'incoming')
        self.assertEqual((retorno.state, self.existencias(), orden.dcasa_estado_simple), ('done', antes, 'devuelto'))
        self.assertFalse(orden.dcasa_reembolso_ids, 'el dinero no se tocó')
        self.assertEqual(orden._dcasa_dinero()['cobrado'], TOTAL)
        self.assertIn('Vino roto', self.mensajes(orden))
        self.assertTrue(orden.activity_ids.filtered(lambda a: a.summary == 'Reembolso pendiente'),
                        'Gerencia sabe que falta devolver el dinero')

    def test_devolucion_parcial_dos_veces_y_nunca_mas_de_lo_que_salio(self):
        orden, factura = self.facturada(pagada=True)
        self.entregada(orden)
        primera = self.devolver(orden)
        primera.linea_ids.cantidad = 1.0
        primera.action_confirmar()
        self.assertEqual(self.existencias(), 9.0)
        segunda = self.devolver(orden)
        self.assertEqual(segunda.linea_ids.pendiente, 1.0)
        segunda.linea_ids.cantidad = 2.0
        with self.assertRaisesRegex(UserError, 'solo pueden volver'):
            segunda.action_confirmar()
        segunda.linea_ids.cantidad = 1.0
        segunda.action_confirmar()
        self.assertEqual(self.existencias(), 10.0)
        self.assertIn('ya volvió a la bodega', self.devolver(orden).bloqueo)

    def test_doble_clic_devuelve_una_sola_vez(self):
        orden, factura = self.facturada(pagada=True)
        self.entregada(orden)
        asistente = self.devolver(orden)
        asistente.action_confirmar()
        with self.assertRaisesRegex(UserError, 'ya se hizo'):
            asistente.action_confirmar()
        self.assertEqual(self.existencias(), 10.0)

    def test_dos_personas_a_la_vez_la_segunda_ve_que_ya_volvio(self):
        orden, factura = self.facturada(pagada=True)
        self.entregada(orden)
        una, otra = self.devolver(orden), self.devolver(orden, self.gerencia)
        una.action_confirmar()
        with self.assertRaises(UserError):
            otra.action_confirmar()
        self.assertEqual(self.existencias(), 10.0)

    def test_ubicacion_elegida_recibe_la_mercancia(self):
        orden, factura = self.facturada(pagada=True)
        self.entregada(orden)
        otra = self.env['stock.location'].create({'name': 'Revisión', 'usage': 'internal',
                                                  'location_id': self.ubicacion.location_id.id})
        self.devolver(orden, ubicacion_id=otra.id).action_confirmar()
        quants = self.env['stock.quant'].search([('product_id', '=', self.producto.id), ('location_id', '=', otra.id)])
        self.assertEqual(sum(quants.mapped('quantity')), 2.0)

    def test_con_lote_se_pide_hacerlo_desde_la_entrega(self):
        orden, factura = self.facturada(pagada=True)
        self.entregada(orden)
        self.producto.tracking = 'lot'
        self.assertIn('lote', self.devolver(orden).bloqueo)

    def test_reembolsar_tambien_abre_el_reembolso_solo_para_gerencia(self):
        orden, factura = self.facturada(pagada=True)
        self.entregada(orden)
        accion = self.devolver(orden, self.gerencia, reembolsar_tambien=True).action_confirmar()
        self.assertEqual(accion['res_model'], 'dcasa.pedido.reembolsar')
        asistente = self.env['dcasa.pedido.reembolsar'].with_user(self.gerencia).with_context(
            accion['context']).create({'order_id': orden.id, 'motivo': 'x'})
        self.assertEqual(asistente.total_nota, 214.0, 'lo devuelto: las 2 unidades con ITBMS (sin el envío)')
        self.assertFalse(asistente.hay_producto_afuera, 'el producto ya volvió: no se devuelve dos veces')

    def test_quien_no_tiene_inventario_no_devuelve(self):
        orden, factura = self.facturada(pagada=True)
        self.entregada(orden)
        usuario = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Sin inventario', 'login': 'pedc_sin_inventario',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id])]})
        with self.assertRaises(AccessError):
            orden.with_user(usuario).action_dcasa_devolver_stock()
