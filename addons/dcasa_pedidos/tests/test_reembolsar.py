"""Reembolsar: nota de crédito parcial o total, el tope (lo reembolsado nunca pasa de lo cobrado), nunca dos veces
lo mismo,
y los DOS lados (dinero y producto) a la vista. Contabilidad, entregas y existencias de verdad."""
from psycopg2 import IntegrityError

from odoo.addons.dcasa_pedidos.models.reembolso import CLAVE_ESCRIBIR, ESCRIBIR
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger

from .comun_acciones import TOTAL, AccionesComun


@tagged('post_install', '-at_install')
class TestReembolsar(AccionesComun, TransactionCase):

    def test_solo_gerencia_reembolsa(self):
        orden, factura = self.facturada(pagada=True)
        for usuario in (self.vendedora, self.caja):
            with self.assertRaises(AccessError):
                orden.with_user(usuario).action_dcasa_reembolsar()
            with self.assertRaises(AccessError):
                self.reembolsar(orden, usuario)
        self.assertTrue(orden.with_user(self.gerencia).action_dcasa_reembolsar())
        self.assertTrue(orden.with_user(self.admin).action_dcasa_reembolsar())

    def test_pedido_cobrado_sin_factura_pide_la_factura_primero(self):
        orden = self.pagado_por_la_web()
        asistente = self.reembolsar(orden)
        self.assertIn('ninguna factura publicada', asistente.bloqueo)
        with self.assertRaisesRegex(UserError, 'factura'):
            asistente.action_confirmar()

    def test_sin_factura_ni_cobro_no_hay_nada_que_reembolsar(self):
        orden = self.mostrador()
        self.assertIn('no hay nada que reembolsar', self.reembolsar(orden).bloqueo)

    def test_con_factura_en_borrador_no_se_reembolsa(self):
        orden = self.mostrador()
        orden.sudo()._create_invoices()
        self.assertIn('no tiene factura publicada', self.reembolsar(orden).bloqueo)

    def test_factura_publicada_sin_cobro_la_nota_solo_baja_lo_que_debia(self):
        orden, factura = self.facturada()
        asistente = self.reembolsar(orden, cantidades={self.producto: 1.0})
        self.assertEqual((asistente.total_nota, asistente.dinero), (107.0, 0.0))
        asistente.action_confirmar()
        fila = orden.dcasa_reembolso_ids
        self.assertEqual((fila.estado, fila.monto, fila.monto_dinero), ('sin_dinero', 107.0, 0.0))
        self.assertEqual(factura.amount_residual, TOTAL - 107.0, 'bajó lo que el cliente debía')
        self.assertEqual(orden.dcasa_reembolso_por_hacer, 0.0)

    def test_con_cobro_completo_dinero_pendiente_y_luego_devuelto_todo_cuadra(self):
        orden, factura = self.facturada(pagada=True)
        asistente = self.reembolsar(orden, cantidades={self.producto: 2.0, self.lineas_de(factura)[-1].product_id: 1.0},
                                    motivo='Producto defectuoso')
        self.assertEqual((asistente.total_nota, asistente.dinero), (TOTAL, TOTAL))
        self.assertIn('Dinero', asistente.resumen)
        asistente.action_confirmar()
        nota = self.notas(orden)
        fila = orden.dcasa_reembolso_ids
        self.assertEqual((nota.amount_total, nota.state, fila.estado, orden.dcasa_reembolso_por_hacer),
                         (TOTAL, 'posted', 'por_devolver', TOTAL))
        self.assertEqual(orden.dcasa_estado_simple, 'reembolsado')
        self.assertEqual(len(orden.activity_ids.filtered(lambda a: a.summary == 'Reembolso pendiente')) > 0, True)
        self.asistente('dcasa.pedido.devuelto', self.gerencia, orden, diario_id=self.efectivo.id,
                       referencia='R-1').action_confirmar()
        self.assertEqual((fila.estado, orden.dcasa_reembolso_por_hacer, nota.amount_residual), ('devuelto', 0.0, 0.0))
        self.assertEqual(self.por_cobrar_del_cliente(orden), 0.0)
        self.assertEqual(self.dinero_neto(), 0.0, 'entró lo cobrado y salió lo mismo')

    def test_reembolso_parcial_dos_veces_nunca_pasa_de_lo_cobrado(self):
        orden, factura = self.facturada(pagada=True)
        self.reembolsar(orden, cantidades={self.producto: 1.0}).action_confirmar()
        self.reembolsar(orden, cantidades={self.producto: 1.0}).action_confirmar()
        self.assertEqual(sum(orden.dcasa_reembolso_ids.mapped('monto_dinero')), 214.0)
        # La tercera vez no hay producto que reembolsar: solo queda el envío.
        tercero = self.reembolsar(orden)
        self.assertEqual([ln.producto_id for ln in tercero.linea_ids if ln.pendiente > 0], [
            self.lineas_de(factura)[-1].product_id])
        productos = tercero.linea_ids.filtered(lambda ln: ln.producto_id == self.producto)
        self.assertFalse(productos, 'las dos unidades ya se reembolsaron')
        tercero.linea_ids.write({'cantidad': 2.0})
        with self.assertRaisesRegex(UserError, 'pasa de lo que queda|solo se pueden reembolsar'):
            tercero.action_confirmar()
        tercero.linea_ids.write({'cantidad': 1.0})
        tercero.action_confirmar()
        self.assertEqual(sum(orden.dcasa_reembolso_ids.mapped('monto_dinero')), TOTAL)
        self.assertLessEqual(sum(orden.dcasa_reembolso_ids.mapped('monto_dinero')), orden._dcasa_dinero()['cobrado'])
        # Ya no queda nada: ni por el asistente ni por un asistente armado antes.
        self.assertIn('ya se reembolsó completa', self.reembolsar(orden).bloqueo)
        self.assertEqual(len(self.notas(orden)), 3)

    def test_doble_clic_y_dos_personas_no_reembolsan_dos_veces(self):
        orden, factura = self.facturada(pagada=True)
        una = self.reembolsar(orden, self.gerencia)
        otra = self.reembolsar(orden, self.admin)
        una.action_confirmar()
        with self.assertRaisesRegex(UserError, 'ya se hizo'):
            una.action_confirmar()
        with self.assertRaises(UserError):
            otra.action_confirmar()
        self.assertEqual(len(self.notas(orden)), 1)
        self.assertEqual(sum(orden.dcasa_reembolso_ids.mapped('monto_dinero')), TOTAL)

    def test_la_base_de_datos_no_deja_la_misma_nota_dos_veces_ni_pasar_del_cobro(self):
        orden, factura = self.facturada(pagada=True)
        self.reembolsar(orden).action_confirmar()
        fila = orden.dcasa_reembolso_ids
        Libro = self.env['dcasa.reembolso'].sudo().with_context(**{CLAVE_ESCRIBIR: ESCRIBIR})
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'), self.cr.savepoint():
            Libro.create({'order_id': orden.id, 'nota_id': fila.nota_id.id, 'monto': 1.0, 'monto_dinero': 1.0,
                          'motivo': 'otra vez'})
        with self.assertRaisesRegex(UserError, 'más de lo que se cobró'), self.cr.savepoint():
            Libro.create({'order_id': orden.id, 'monto': 5.0, 'monto_dinero': 5.0, 'motivo': 'de más'})
        # El libro no se edita ni se borra, ni con permisos de Gerencia.
        with self.assertRaises(UserError):
            fila.with_user(self.gerencia).write({'monto_dinero': 1.0})
        with self.assertRaises(UserError):
            fila.with_user(self.admin).unlink()
        with self.assertRaises(AccessError):
            self.env['dcasa.reembolso'].with_user(self.gerencia).create({
                'order_id': orden.id, 'monto': 1.0, 'monto_dinero': 1.0, 'motivo': 'a mano'})

    def test_pedido_entregado_muestra_los_dos_lados_y_no_deja_olvidar_el_producto(self):
        orden, factura = self.facturada(pagada=True)
        self.entregada(orden)
        asistente = self.reembolsar(orden)
        self.assertTrue(asistente.hay_producto_afuera)
        self.assertTrue(asistente.devolver_stock, 'por defecto el producto vuelve')
        self.assertIn('Dinero:', asistente.resumen)
        self.assertIn('Producto:', asistente.resumen)
        asistente.write({'devolver_stock': False})
        self.assertIn('NO vuelve a la bodega', asistente.resumen)
        with self.assertRaisesRegex(UserError, 'ya salió'):
            asistente.action_confirmar()
        self.assertFalse(self.notas(orden), 'no se hizo nada a medias')
        asistente.write({'sin_devolver_ok': True})
        asistente.action_confirmar()
        self.assertIn('NO volvió a la bodega', self.mensajes(orden))
        self.assertEqual(self.existencias(), 8.0, 'el producto se quedó con el cliente')

    def test_con_producto_entregado_el_reembolso_lo_devuelve_a_la_bodega_y_cuadra(self):
        antes = self.existencias()
        orden, factura = self.facturada(pagada=True)
        self.entregada(orden)
        self.assertEqual(self.existencias(), antes - 2)
        self.reembolsar(orden, cantidades={self.producto: 2.0, self.lineas_de(factura)[-1].product_id: 1.0}
                        ).action_confirmar()
        self.assertEqual(self.existencias(), antes, 'el producto volvió a la bodega')
        retorno = orden.picking_ids.filtered(lambda p: p.picking_type_code == 'incoming')
        self.assertEqual(retorno.state, 'done')
        self.assertEqual(orden.dcasa_estado_simple, 'reembolsado')
        self.assertIn('Producto devuelto a la bodega', self.mensajes(orden))
        self.asistente('dcasa.pedido.devuelto', self.gerencia, orden, diario_id=self.efectivo.id,
                       referencia='R-2').action_confirmar()
        self.assertEqual((self.por_cobrar_del_cliente(orden), self.dinero_neto()), (0.0, 0.0))
        # El valor del inventario también vuelve a lo de antes.
        if 'total_value' in self.producto._fields:
            self.assertEqual(round(self.producto.total_value, 2), round(antes * self.producto.standard_price, 2))

    def test_con_documento_electronico_vivo_la_nota_de_credito_es_el_camino(self):
        orden, factura = self.facturada(pagada=True)
        documento = self.fe_viva(factura)
        asistente = self.reembolsar(orden)
        self.assertIn('documento electrónico', asistente.resumen)
        asistente.action_confirmar()
        self.assertEqual((factura.state, documento.estado, self.notas(orden).state), ('posted', 'autorizado', 'posted'))
        with self.assertRaises(UserError):
            factura.with_user(self.admin).button_draft()

    def test_dinero_ahora_pide_referencia_y_sale_de_una_vez(self):
        orden, factura = self.facturada(pagada=True)
        asistente = self.reembolsar(orden, dinero_cuando='ahora')
        with self.assertRaisesRegex(UserError, 'referencia'):
            asistente.action_confirmar()
        self.assertFalse(self.notas(orden))
        asistente.write({'diario_id': self.efectivo.id, 'referencia': 'BANCO-9'})
        asistente.action_confirmar()
        fila = orden.dcasa_reembolso_ids
        self.assertEqual((fila.estado, fila.referencia, orden.dcasa_reembolso_por_hacer), ('devuelto', 'BANCO-9', 0.0))
        self.assertEqual(self.dinero_neto(), 0.0)

    def test_efectivo_anotado_bloquea_el_reembolso(self):
        orden, factura = self.facturada(pagada=True)
        self.efectivo_en_libro(orden, 40.0)
        self.assertIn('efectivo', self.reembolsar(orden).bloqueo)

    def test_cantidad_negativa_o_de_mas_se_rechaza(self):
        orden, factura = self.facturada(pagada=True)
        asistente = self.reembolsar(orden)
        asistente.linea_ids[0].cantidad = -1.0
        with self.assertRaises(UserError):
            asistente.action_confirmar()
        asistente.linea_ids[0].cantidad = 99.0
        with self.assertRaises(UserError):
            asistente.action_confirmar()
        self.assertFalse(self.notas(orden))
