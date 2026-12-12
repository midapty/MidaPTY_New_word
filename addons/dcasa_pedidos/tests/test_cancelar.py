"""Cancelar pedido, con contabilidad y existencias de verdad: cada punto en que puede estar el pedido, lo que se niega y por
qué, el doble clic, dos personas a la vez y que el dinero nunca «desaparezca»."""
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged

from .comun_acciones import TOTAL, AccionesComun


@tagged('post_install', '-at_install')
class TestCancelar(AccionesComun, TransactionCase):

    def test_sin_factura_el_equipo_cancela_y_libera_las_existencias(self):
        orden = self.mostrador()
        self.assertEqual(self.existencias() + self.reservado(), 10.0)
        self.assertGreater(self.reservado(), 0)
        asistente = self.cancelar(self.vendedora, orden, motivo='El cliente ya no lo quiere')
        self.assertEqual(asistente.bloqueo, '')
        asistente.action_confirmar()
        self.assertEqual((orden.state, asistente.estado), ('cancel', 'hecho'))
        self.assertEqual(self.reservado(), 0.0, 'las existencias quedaron libres')
        self.assertFalse(orden.dcasa_reembolso_ids)
        self.assertEqual(orden.dcasa_reembolso_por_hacer, 0.0)
        self.assertIn('El cliente ya no lo quiere', self.mensajes(orden))
        self.assertIn('Pedido cancelado', self.mensajes(orden))

    def test_una_cotizacion_tambien_se_cancela(self):
        orden = self.pedido()
        self.cancelar(self.vendedora, orden).action_confirmar()
        self.assertEqual(orden.state, 'cancel')

    def test_el_motivo_es_obligatorio(self):
        orden = self.mostrador()
        asistente = self.cancelar(self.vendedora, orden, motivo='  ')
        with self.assertRaisesRegex(UserError, 'motivo'):
            asistente.action_confirmar()
        self.assertEqual(orden.state, 'sale')

    def test_con_factura_en_borrador_la_anula_y_cancela(self):
        orden = self.mostrador()
        orden.sudo()._create_invoices()
        borrador = orden.invoice_ids
        self.assertEqual(borrador.state, 'draft')
        self.cancelar(self.vendedora, orden).action_confirmar()
        self.assertEqual((orden.state, borrador.state), ('cancel', 'cancel'))
        self.assertFalse(self.notas(orden), 'una factura en borrador no necesita nota de crédito')

    def test_con_factura_publicada_sin_cobro_hace_nota_de_credito_y_solo_gerencia(self):
        orden, factura = self.facturada()
        asistente = self.cancelar(self.vendedora, orden)
        self.assertIn('Gerencia', asistente.bloqueo)
        with self.assertRaisesRegex(UserError, 'Gerencia'):
            asistente.action_confirmar()
        self.assertEqual(orden.state, 'sale')
        self.assertFalse(self.notas(orden))
        # Gerencia sí: nota completa cruzada con la factura; ni un centavo por devolver.
        asistente = self.cancelar(self.gerencia, orden, motivo='Se equivocaron de producto')
        self.assertEqual(asistente.a_reembolsar, TOTAL)
        self.assertEqual(asistente.a_devolver, 0.0)
        asistente.action_confirmar()
        nota = self.notas(orden)
        self.assertEqual((orden.state, nota.state, nota.amount_total, factura.amount_residual),
                         ('cancel', 'posted', TOTAL, 0.0))
        self.assertEqual(nota.amount_residual, 0.0)
        fila = orden.dcasa_reembolso_ids
        self.assertEqual((fila.estado, fila.monto, fila.monto_dinero, fila.nota_id), ('sin_dinero', TOTAL, 0.0, nota))
        self.assertEqual(orden.dcasa_reembolso_por_hacer, 0.0)
        self.assertEqual(self.por_cobrar_del_cliente(orden), 0.0)

    def test_con_cobro_despues_queda_reembolso_pendiente_visible_para_gerencia(self):
        orden, factura = self.facturada(pagada=True)
        asistente = self.cancelar(self.gerencia, orden, motivo='Cliente se arrepintió')
        self.assertEqual(asistente.a_devolver, TOTAL)
        self.assertEqual(asistente.dinero_cuando, 'despues')
        asistente.action_confirmar()
        fila = orden.dcasa_reembolso_ids
        self.assertEqual((orden.state, fila.estado, fila.monto_dinero), ('cancel', 'por_devolver', TOTAL))
        self.assertEqual(orden.dcasa_reembolso_por_hacer, TOTAL, 'el dinero no desaparece')
        self.assertEqual(orden.dcasa_reembolso_pendiente, True, 'lo que ya mostraba el estado simple')
        avisos = orden.activity_ids.filtered(lambda a: a.summary == 'Reembolso pendiente')
        self.assertIn(self.gerencia, avisos.user_id, 'Gerencia recibe una actividad')
        self.assertEqual(len(avisos.filtered(lambda a: a.user_id == self.gerencia)), 1)
        self.assertIn('Reembolso pendiente', self.mensajes(orden))
        # Gerencia lo ve en la lista de reembolsos pendientes.
        pendientes = self.env['dcasa.reembolso'].with_user(self.gerencia).search([('estado', '=', 'por_devolver')])
        self.assertIn(fila, pendientes)
        # Y cierra el reembolso con su referencia: el dinero sale y todo cuadra.
        banco_antes = self.dinero_neto()
        cierre = self.asistente('dcasa.pedido.devuelto', self.gerencia, orden, diario_id=self.efectivo.id,
                                referencia='RECIBO-001', motivo='Se le devolvió en efectivo')
        cierre.action_confirmar()
        self.assertEqual((fila.estado, orden.dcasa_reembolso_por_hacer), ('devuelto', 0.0))
        self.assertTrue(fila.pago_id)
        self.assertEqual(fila.pago_id.payment_type, 'outbound')
        self.assertEqual(self.por_cobrar_del_cliente(orden), 0.0)
        self.assertEqual(round(banco_antes - self.dinero_neto(), 2), TOTAL, 'salió lo cobrado')

    def test_con_cobro_ahora_exige_diario_y_referencia_y_lo_devuelve_de_una_vez(self):
        orden, factura = self.facturada(pagada=True)
        asistente = self.cancelar(self.gerencia, orden, dinero_cuando='ahora')
        with self.assertRaisesRegex(UserError, 'referencia'):
            asistente.action_confirmar()
        self.assertEqual((orden.state, len(self.notas(orden))), ('sale', 0), 'no quedó nada a medias')
        asistente.write({'diario_id': self.efectivo.id, 'referencia': 'TRANSF-77'})
        asistente.action_confirmar()
        fila = orden.dcasa_reembolso_ids
        self.assertEqual((orden.state, fila.estado, fila.referencia), ('cancel', 'devuelto', 'TRANSF-77'))
        self.assertEqual(orden.dcasa_reembolso_por_hacer, 0.0)
        self.assertEqual(self.por_cobrar_del_cliente(orden), 0.0)
        self.assertEqual(self.dinero_neto(), 0.0)

    def test_pedido_de_la_web_cobrado_sin_factura_queda_con_dinero_pendiente(self):
        orden = self.pagado_por_la_web()
        self.cancelar(self.gerencia, orden).action_confirmar()
        fila = orden.dcasa_reembolso_ids
        self.assertEqual((orden.state, fila.estado, fila.monto_dinero, bool(fila.nota_id)),
                         ('cancel', 'por_devolver', TOTAL, False))
        self.assertEqual(orden.dcasa_reembolso_por_hacer, TOTAL)
        cierre = self.asistente('dcasa.pedido.devuelto', self.gerencia, orden, diario_id=self.banco.id,
                                referencia='TILOPAY-REF-1')
        cierre.action_confirmar()
        self.assertEqual((fila.estado, orden.dcasa_reembolso_por_hacer), ('devuelto', 0.0))
        self.assertEqual(self.por_cobrar_del_cliente(orden), 0.0, 'el cobro y su devolución quedan cruzados')

    def test_un_abono_de_la_web_se_devuelve_solo_lo_cobrado(self):
        orden = self.abono_elegido()
        self.pagar_con_yappy(orden, 20.0)
        asistente = self.cancelar(self.gerencia, orden)
        self.assertEqual(asistente.a_devolver, 20.0)
        asistente.action_confirmar()
        self.assertEqual((orden.state, orden.dcasa_reembolso_ids.monto_dinero, orden.dcasa_reembolso_por_hacer),
                         ('cancel', 20.0, 20.0))

    def test_con_entrega_hecha_se_niega_y_manda_a_devolver_al_stock(self):
        orden, factura = self.facturada(pagada=True)
        self.entregada(orden)
        asistente = self.cancelar(self.gerencia, orden)
        self.assertIn('Devolver al stock', asistente.bloqueo)
        with self.assertRaisesRegex(UserError, 'Devolver al stock'):
            asistente.action_confirmar()
        self.assertEqual((orden.state, len(self.notas(orden))), ('sale', 0))
        self.assertFalse(orden.dcasa_reembolso_ids)

    def test_con_documento_electronico_vivo_se_niega_y_explica_la_nota_de_credito(self):
        orden, factura = self.facturada()
        self.fe_viva(factura)
        asistente = self.cancelar(self.gerencia, orden)
        self.assertIn('documento electrónico', asistente.bloqueo)
        self.assertIn('nota de crédito', asistente.bloqueo)
        with self.assertRaisesRegex(UserError, 'documento electrónico'):
            asistente.action_confirmar()
        self.assertEqual((orden.state, factura.state), ('sale', 'posted'))
        # Ni Gerencia ni el administrador: la factura no vuelve a borrador ni se cancela por ningún camino.
        for usuario in (self.gerencia, self.admin):
            with self.assertRaisesRegex(UserError, 'documento electrónico'):
                factura.with_user(usuario).button_draft()
            with self.assertRaisesRegex(UserError, 'documento electrónico'):
                factura.with_user(usuario).button_cancel()
            with self.assertRaises(UserError):
                factura.with_user(usuario).write({'state': 'draft'})
        self.assertEqual(factura.state, 'posted')
        # El camino: Reembolsar (nota de crédito) y después sí se cancela.
        self.reembolsar(orden).action_confirmar()
        self.assertEqual(factura.state, 'posted')
        self.cancelar(self.gerencia, orden).action_confirmar()
        self.assertEqual(orden.state, 'cancel')

    def test_con_efectivo_anotado_se_niega_hasta_corregirlo(self):
        orden = self.mostrador()
        original = self.efectivo_en_libro(orden, 50.0)
        asistente = self.cancelar(self.gerencia, orden)
        self.assertIn('efectivo', asistente.bloqueo)
        with self.assertRaisesRegex(UserError, 'efectivo'):
            asistente.action_confirmar()
        self.assertEqual(orden.state, 'sale')
        # Con su asiento contrario el libro queda en cero y entonces sí.
        self.corregir_efectivo(original)
        self.cancelar(self.vendedora, orden).action_confirmar()
        self.assertEqual(orden.state, 'cancel')

    def test_un_pedido_ya_cancelado_o_bloqueado_se_explica(self):
        orden = self.mostrador()
        orden.locked = True
        self.assertIn('bloqueado', self.cancelar(self.vendedora, orden).bloqueo)
        orden.locked = False
        orden._action_cancel()
        self.assertIn('ya está cancelado', self.cancelar(self.vendedora, orden).bloqueo)

    def test_doble_clic_hace_una_sola_cancelacion(self):
        orden, factura = self.facturada(pagada=True)
        asistente = self.cancelar(self.gerencia, orden)
        asistente.action_confirmar()
        with self.assertRaisesRegex(UserError, 'ya se hizo'):
            asistente.action_confirmar()
        self.assertEqual((len(self.notas(orden)), len(orden.dcasa_reembolso_ids)), (1, 1))

    def test_dos_personas_a_la_vez_una_sola_gana(self):
        orden, factura = self.facturada(pagada=True)
        una = self.cancelar(self.gerencia, orden, motivo='Lo pidió ella')
        otra = self.cancelar(self.admin, orden, motivo='Lo pidió él')
        una.action_confirmar()
        with self.assertRaises(UserError) as cm:
            otra.action_confirmar()
        self.assertIn('cancelado', str(cm.exception))
        self.assertEqual((len(self.notas(orden)), len(orden.dcasa_reembolso_ids), orden.dcasa_reembolso_por_hacer),
                         (1, 1, TOTAL))

    def test_toma_la_fila_del_pedido_con_select_for_update(self):
        orden, factura = self.facturada(pagada=True)
        asistente = self.cancelar(self.gerencia, orden)
        with self.espiar_consultas() as consultas:
            asistente.action_confirmar()
        tomadas = [c for c in consultas if 'FROM sale_order' in c and 'FOR UPDATE' in c]
        self.assertTrue(tomadas, 'el pedido se bloquea con SELECT … FOR UPDATE antes de cambiarlo')
        primera_nota = next(i for i, c in enumerate(consultas) if 'INSERT INTO "account_move"' in c)
        self.assertLess(consultas.index(tomadas[0]), primera_nota, 'el candado va antes de crear la nota')

    def test_la_vendedora_no_cancela_nada_con_dinero_por_ningun_camino(self):
        orden, factura = self.facturada(pagada=True)
        with self.assertRaises(UserError):
            self.cancelar(self.vendedora, orden).action_confirmar()
        with self.assertRaises(AccessError):
            orden.with_user(self.vendedora)._dcasa_emitir_nota(factura, {}, 'x')
        self.assertEqual((orden.state, len(self.notas(orden))), ('sale', 0))
