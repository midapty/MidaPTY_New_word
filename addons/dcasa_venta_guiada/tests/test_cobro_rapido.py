"""«Cobrar» en un paso: cobra de verdad (contabilidad y pagos reales), avisa por qué no deja avanzar y evita los errores
comunes: cobrar de más, sin decir cómo pagó, dos veces lo mismo, sin factura publicada o quien no cobra."""
from odoo.addons.dcasa_pedidos.tests.comun_acciones import TOTAL, AccionesComun
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestCobroRapido(AccionesComun, TransactionCase):

    def cobro(self, documento, usuario=None, **valores):
        """El asistente «Cobrar» abierto desde un pedido o desde una factura, como lo hace el botón."""
        usuario = usuario or self.caja
        contexto = {'default_order_id': documento.id} if documento._name == 'sale.order' \
            else {'default_move_id': documento.id}
        valores.setdefault('diario_id', self.efectivo.id)
        return self.env['dcasa.cobro.rapido'].with_user(usuario).with_context(**contexto).create(valores)

    def test_cobra_todo_desde_la_factura(self):
        orden, factura = self.facturada()
        cobro = self.cobro(factura)
        self.assertEqual((cobro.saldo, cobro.bloqueo), (TOTAL, ''))
        accion = cobro.action_cobrar()
        self.assertEqual(accion['params']['type'], 'success')
        self.assertEqual(factura.amount_residual, 0.0)
        self.assertEqual(self.dinero_neto(), TOTAL)
        self.assertEqual(self.por_cobrar_del_cliente(orden), 0.0, 'la cuenta del cliente cuadra')
        self.assertIn('La factura quedó pagada', self.mensajes(orden))
        self.assertEqual(orden.dcasa_estado_simple, 'por_enviar')

    def test_el_pago_cae_en_el_diario_elegido_con_su_referencia(self):
        _orden, factura = self.facturada()
        yappy = self.env['account.journal'].search([('type', '=', 'bank')], limit=1)
        self.cobro(factura, diario_id=yappy.id, referencia='YP-123').action_cobrar()
        pago = factura._get_reconciled_payments()
        self.assertEqual((pago.journal_id, pago.amount), (yappy, TOTAL))
        self.assertTrue(pago.memo.endswith(' · YP-123'), pago.memo)

    def test_abono_y_luego_el_resto(self):
        orden, factura = self.facturada()
        self.cobro(factura, tipo='parcial', monto=100.0).action_cobrar()
        self.assertEqual((factura.amount_residual, orden.dcasa_estado_simple), (119.0, 'abono'))
        segundo = self.cobro(factura)
        self.assertEqual(segundo.pagado, 100.0)
        segundo.action_cobrar()
        self.assertEqual(factura.amount_residual, 0.0)
        self.assertEqual(self.dinero_neto(), TOTAL)

    def test_no_deja_cobrar_mas_de_lo_que_falta(self):
        _orden, factura = self.facturada()
        cobro = self.cobro(factura, tipo='parcial', monto=500.0)
        self.assertIn('es mayor que lo que falta', cobro.bloqueo)
        with self.assertRaisesRegex(UserError, 'mayor que lo que falta'):
            cobro.action_cobrar()
        self.assertEqual(self.dinero_neto(), 0.0)

    def test_pide_decir_como_pago_y_un_monto_mayor_que_cero(self):
        _orden, factura = self.facturada()
        sin_medio = self.cobro(factura, diario_id=False)
        self.assertIn('Elige cómo pagó', sin_medio.bloqueo)
        with self.assertRaises(UserError):
            sin_medio.action_cobrar()
        self.assertIn('más de cero', self.cobro(factura, tipo='parcial', monto=0.0).bloqueo)

    def test_quien_no_cobra_no_cobra(self):
        _orden, factura = self.facturada()
        with self.assertRaises(AccessError):
            self.cobro(factura, usuario=self.vendedora)  # ni siquiera puede abrir el asistente
        # Aunque alguien lo cree con permisos de sistema y lo pulse como Vendedora, el servidor lo niega.
        cobro = self.cobro(factura, usuario=self.caja).with_user(self.vendedora)
        self.assertIn('Caja', cobro.bloqueo)
        with self.assertRaises(AccessError):
            cobro.action_cobrar()
        self.assertEqual(self.dinero_neto(), 0.0)

    def test_doble_clic_del_mismo_asistente_cobra_una_vez(self):
        _orden, factura = self.facturada()
        cobro = self.cobro(factura)
        cobro.action_cobrar()
        with self.assertRaisesRegex(UserError, 'ya se registró'):
            cobro.action_cobrar()
        self.assertEqual(self.dinero_neto(), TOTAL)

    def test_dos_asistentes_abiertos_a_la_vez_el_segundo_ya_no_cabe(self):
        _orden, factura = self.facturada()
        uno, otro = self.cobro(factura), self.cobro(factura, usuario=self.gerencia)
        uno.action_cobrar()
        with self.assertRaisesRegex(UserError, 'Ya está todo pagado'):
            otro.action_cobrar()
        self.assertEqual(self.dinero_neto(), TOTAL)

    def test_un_cobro_igual_de_hace_poco_pide_confirmar(self):
        _orden, factura = self.facturada()
        self.cobro(factura, tipo='parcial', monto=50.0).action_cobrar()
        repetido = self.cobro(factura, tipo='parcial', monto=50.0)
        self.assertIn('ya se registró un cobro igual', repetido.bloqueo)
        with self.assertRaises(UserError):
            repetido.action_cobrar()
        otro_pago = self.cobro(factura, tipo='parcial', monto=50.0, es_otro_pago=True)
        self.assertEqual(otro_pago.bloqueo, '')
        otro_pago.action_cobrar()
        self.assertEqual(factura.amount_residual, TOTAL - 100.0)
        # Otro monto no es «igual»: no hace falta confirmar nada.
        self.assertEqual(self.cobro(factura, tipo='parcial', monto=20.0).bloqueo, '')

    def test_una_referencia_ya_usada_no_se_repite(self):
        _orden, factura = self.facturada()
        self.cobro(factura, tipo='parcial', monto=50.0, referencia='ABC-1').action_cobrar()
        otra = self.cobro(factura, tipo='parcial', monto=30.0, referencia='ABC-1')
        self.assertIn('Esa referencia (ABC-1) ya está registrada', otra.bloqueo)
        with self.assertRaises(UserError):
            otra.action_cobrar()
        self.assertEqual(self.cobro(factura, tipo='parcial', monto=30.0, referencia='ABC-2').bloqueo, '')

    def test_desde_el_pedido_sin_factura_la_crea_y_la_publica(self):
        orden = self.mostrador()
        self.assertFalse(orden.invoice_ids)
        cobro = self.cobro(orden)
        self.assertTrue(cobro.factura_nueva)
        self.assertEqual((cobro.total, cobro.saldo, cobro.bloqueo), (TOTAL, TOTAL, ''))
        self.assertIn('se crea y se publica', cobro.aviso)
        cobro.action_cobrar()
        factura = orden.invoice_ids
        self.assertEqual((len(factura), factura.state, factura.amount_residual), (1, 'posted', 0.0))
        self.assertEqual((self.dinero_neto(), self.por_cobrar_del_cliente(orden)), (TOTAL, 0.0))
        self.assertEqual(orden.invoice_status, 'invoiced')

    def test_si_el_cobro_falla_no_queda_factura_a_medias(self):
        orden = self.mostrador()
        cobro = self.cobro(orden, tipo='parcial', monto=0.0)
        with self.assertRaises(UserError):
            cobro.action_cobrar()
        self.assertFalse(orden.invoice_ids)

    def test_pedido_sin_confirmar_y_factura_en_borrador_dicen_que_falta(self):
        cotizacion = self.pedido(cantidad=1)
        self.assertIn('todavía no está confirmado', self.cobro(cotizacion).bloqueo)
        orden = self.mostrador()
        orden.sudo()._create_invoices()
        borrador = orden.invoice_ids
        self.assertIn('está en borrador', self.cobro(borrador).bloqueo)

    def test_pedido_ya_pagado(self):
        orden, _factura = self.facturada(pagada=True)
        self.assertIn('Ya está todo pagado', self.cobro(orden).bloqueo)

    def test_el_abono_minimo_de_la_tabla_se_muestra_pero_no_frena(self):
        orden = self.mostrador(cantidad=1)
        cobro = self.cobro(orden, tipo='parcial', monto=1.0)
        propuesta = orden._dcasa_abono_propuesta()
        if propuesta:
            self.assertIn('abono mínimo de la tabla', cobro.aviso)
        self.assertNotIn('tabla', cobro.bloqueo)

    def test_siguiente_paso_en_pedido_y_factura(self):
        cotizacion = self.pedido(cantidad=1)
        self.assertIn('Confirmar', cotizacion.dcasa_siguiente_paso)
        orden = self.mostrador()
        self.assertEqual(orden.dcasa_siguiente_paso, 'Pulsa «Crear factura».')
        orden.sudo()._create_invoices()
        self.assertIn('Publicar factura', orden.dcasa_siguiente_paso)
        orden.invoice_ids.action_post()
        self.assertIn('Falta cobrar $\xa0219', orden.with_user(self.caja).dcasa_siguiente_paso)
        self.assertIn('lo registra Caja', orden.with_user(self.vendedora).dcasa_siguiente_paso)
        self.cobro(orden.invoice_ids).action_cobrar()
        self.assertFalse(orden.dcasa_siguiente_paso)

    def test_los_botones_cobrar_estan_en_el_pedido_y_la_factura(self):
        orden, factura = self.facturada()
        self.assertEqual(orden.action_dcasa_cobrar()['res_model'], 'dcasa.cobro.rapido')
        self.assertEqual(factura.action_dcasa_cobrar()['context'], {'default_move_id': factura.id})
        vista = self.env['sale.order'].with_user(self.caja).get_view(
            self.env.ref('sale.view_order_form').id, 'form')['arch']
        self.assertIn('name="action_dcasa_cobrar"', vista)
        vista = self.env['sale.order'].with_user(self.vendedora).get_view(
            self.env.ref('sale.view_order_form').id, 'form')['arch']
        self.assertNotIn('name="action_dcasa_cobrar"', vista, 'la vendedora no ve «Cobrar»')
