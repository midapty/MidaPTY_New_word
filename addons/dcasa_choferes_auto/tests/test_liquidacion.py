"""El estado de cuenta y «Liquidar»: efectivo que entrega, lo que se le paga y el saldo, sin pasos a mano."""

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import ENVIO, AutoComun


@tagged('post_install', '-at_install')
class TestLiquidacion(AutoComun):
    def caso(self, chofer=None, cobrar=True):
        """Un contra entrega que el chofer entregó (con el efectivo anotado, si ``cobrar``) y que Bodega despachó: el
        efectivo está en sus manos y el envío ya se le debe."""
        chofer = chofer or self.luis
        pedido, salida = self.contra_entrega(chofer)
        monto = self.Movimiento.sudo()._anotar_del_chofer(salida, chofer) if cobrar else 0.0
        self.entrega_del(salida)._marcar(chofer, 'entregada', 'Entregado')
        self.despachar(salida)
        return pedido, salida, monto

    def test_el_estado_de_cuenta_suma_lo_que_debe_y_lo_que_se_le_debe(self):
        pedido, salida, cobrado = self.caso()
        pendiente = self.luis._cuenta_pendiente()
        self.assertEqual([(i['orden'], i['monto']) for i in pendiente['efectivo']], [(pedido, cobrado)])
        self.assertEqual([(i['orden'], i['monto']) for i in pendiente['envios']], [(pedido, ENVIO)])
        luis = self.luis.with_user(self.ger)
        self.assertEqual(
            (luis.efectivo_por_rendir, luis.por_pagarle, luis.saldo_neto), (cobrado, ENVIO, ENVIO - cobrado)
        )
        estado = self.Estado.with_user(self.ger).create({'chofer_id': self.luis.id})
        self.assertEqual((estado.efectivo_total, estado.debe_total, estado.neto), (cobrado, ENVIO, ENVIO - cobrado))
        self.assertTrue(estado.hay_algo)
        self.assertIn(pedido.name, estado.cuerpo)

    def test_el_saldo_neto_se_dice_en_palabras_sin_signo_menos(self):
        from odoo.addons.dcasa_choferes_auto.models.chofer import frase_saldo

        lang = self.env['res.lang']._activate_lang('es_419')
        lang.write({'decimal_point': ',', 'thousands_sep': '.'})
        env = self.env(context=dict(self.env.context, lang='es_419'))
        self.assertEqual(frase_saldo(env, -31.03), 'El chofer debe $\xa031,03 a la tienda')
        self.assertEqual(frase_saldo(env, 5), 'La tienda debe $\xa05,00 al chofer')
        self.assertEqual(frase_saldo(env, 0), 'Están a mano: no se deben nada')
        self.assertEqual(frase_saldo(env, -4, liquidado=True), 'El chofer puso $\xa04,00')
        for neto in (-31.03, 5, 0):
            self.assertNotIn('-', frase_saldo(env, neto))
        # La pantalla real: el chofer cobró más de lo que se le debe -> «El chofer debe … a la tienda».
        _pedido, _salida, cobrado = self.caso()
        estado = self.Estado.with_user(self.ger).create({'chofer_id': self.luis.id})
        self.assertLess(estado.neto, 0)
        self.assertTrue(estado.neto_frase.startswith('El chofer debe '))
        self.assertNotIn('-', estado.neto_frase)

    def test_lo_de_otro_chofer_no_se_mezcla(self):
        self.caso(self.mario)
        pendiente = self.luis._cuenta_pendiente()
        self.assertEqual((pendiente['efectivo'], pendiente['envios']), ([], []))
        self.assertEqual(self.luis.with_user(self.ger).saldo_neto, 0)

    def test_liquidar_anota_todo_y_deja_al_chofer_en_cero(self):
        pedido, salida, cobrado = self.caso()
        envio = self.PorPagar.search([('orden_id', '=', pedido.id)])
        liquidacion = self.liquidar(self.luis)
        self.assertRegex(liquidacion.name, r'^LIQ-\d{5}$')
        self.assertEqual(
            (liquidacion.efectivo_total, liquidacion.envios_total, liquidacion.neto), (cobrado, ENVIO, ENVIO - cobrado)
        )
        # El libro del efectivo: lo que entregó.
        entregado = self.Movimiento.sudo().search([('picking_id', '=', salida.id), ('tipo', '=', 'entregado')])
        self.assertEqual((entregado.monto, entregado.transportista_id), (cobrado, self.luis.transportista_id))
        self.assertIn(liquidacion.name, entregado.motivo)
        # Su envío: la factura del chofer y su pago (el «Pagar al chofer» de siempre).
        self.assertEqual(envio.estado, 'pagado')
        self.assertEqual(envio.chofer_id, self.luis.contacto_pago_id)
        self.assertEqual(envio.factura_id.partner_id, self.luis.contacto_pago_id)
        self.assertEqual(envio.pagado_por, self.ger)
        # La factura del cliente quedó pagada con ese efectivo.
        self.assertEqual(pedido.invoice_ids.payment_state, 'paid')
        lineas = {ln.tipo: ln for ln in liquidacion.linea_ids}
        self.assertEqual(set(lineas), {'efectivo', 'envio'})
        self.assertEqual(lineas['envio'].factura_id, envio.factura_id)
        self.assertEqual(lineas['envio'].pago_id, envio.pago_id)
        self.assertTrue(lineas['efectivo'].cobro_cliente_id)
        self.assertEqual(lineas['efectivo'].movimiento_id, entregado)
        # Y el chofer queda en cero.
        luis = self.luis.with_user(self.ger)
        luis.invalidate_recordset()
        self.assertEqual((luis.efectivo_por_rendir, luis.por_pagarle, luis.saldo_neto), (0, 0, 0))
        self.assertIn(liquidacion.name, ' '.join(self.luis.message_ids.mapped('body')))

    def test_el_envio_no_se_vuelve_venta_ni_gasto(self):
        """Lo que se le paga al chofer sale de la cuenta de «envíos por pagar» (pasivo), no de ingresos ni de gastos."""
        pedido, salida, _ = self.caso()
        self.liquidar(self.luis)
        envio = self.PorPagar.search([('orden_id', '=', pedido.id)])
        cuentas = envio.factura_id.line_ids.filtered(lambda ln: ln.display_type == 'product').account_id
        self.assertEqual(cuentas, self.cuenta)
        tipos = set(self.liquidacion_cuentas(envio).mapped('account_id.account_type'))
        self.assertFalse(tipos & {'income', 'income_other', 'expense', 'expense_direct_cost'}, tipos)

    def liquidacion_cuentas(self, envio):
        return envio.factura_id.line_ids | envio.pago_id.move_id.line_ids

    def test_liquidar_dos_veces_no_repite_nada(self):
        pedido, salida, cobrado = self.caso()
        self.liquidar(self.luis)
        with self.assertRaises(UserError) as error:
            self.liquidar(self.luis)
        self.assertIn('nada por liquidar', str(error.exception.args[0]))
        self.assertEqual(self.Liquidacion.sudo().search_count([('chofer_id', '=', self.luis.id)]), 1)
        self.assertEqual(
            self.Movimiento.sudo().search_count([('picking_id', '=', salida.id), ('tipo', '=', 'entregado')]), 1
        )
        self.assertEqual(self.PorPagar.search_count([('orden_id', '=', pedido.id), ('estado', '=', 'pagado')]), 1)

    def test_solo_el_envio_o_solo_el_efectivo(self):
        # Solo efectivo: marcado entregado pero Bodega todavía no validó la salida (aún no se le debe el envío).
        pedido, salida = self.contra_entrega(self.luis)
        self.Movimiento.sudo()._anotar_del_chofer(salida, self.luis)
        self.entrega_del(salida)._marcar(self.luis, 'entregada', 'ok')
        pendiente = self.luis._cuenta_pendiente()
        self.assertEqual(len(pendiente['efectivo']), 1)
        self.assertEqual(pendiente['envios'], [])
        self.assertEqual(pendiente['esperando'].order_id, pedido, 'está esperando que Bodega valide la salida')
        liquidacion = self.liquidar(self.luis)
        self.assertEqual((liquidacion.efectivo_total, liquidacion.envios_total), (self.total_a_cobrar(pedido), 0))
        # Cuando Bodega valida, solo queda el envío.
        self.despachar(salida)
        self.assertEqual(len(self.luis._cuenta_pendiente()['envios']), 1)
        otra = self.liquidar(self.luis)
        self.assertEqual((otra.efectivo_total, otra.envios_total), (0, ENVIO))

    def test_un_viaje_que_no_se_entrego_no_se_le_paga_solo(self):
        pedido, salida = self.contra_entrega(self.luis)
        self.entrega_del(salida)._marcar(self.luis, 'no_estuvo', 'No contestaron')
        self.despachar(salida)
        self.assertEqual(self.luis._cuenta_pendiente()['envios'], [])
        with self.assertRaises(UserError):
            self.liquidar(self.luis)

    def test_si_la_factura_cambio_no_se_paga_y_se_dice(self):
        pedido, salida, cobrado = self.caso()
        envio = self.PorPagar.search([('orden_id', '=', pedido.id)])
        envio.sudo().monto = ENVIO + 5  # la factura ya no vale lo que se anotó al despachar
        pendiente = self.luis._cuenta_pendiente()
        self.assertEqual(pendiente['envios'], [])
        self.assertEqual(pendiente['bloqueados'][0]['orden'], pedido)
        liquidacion = self.liquidar(self.luis)
        self.assertEqual((liquidacion.efectivo_total, liquidacion.envios_total), (cobrado, 0))
        self.assertIn(pedido.name, liquidacion.nota)
        self.assertEqual(envio.estado, 'por_pagar')

    def test_sin_el_diario_no_se_hace_nada_a_medias(self):
        pedido, salida, cobrado = self.caso()
        self.env.company.sudo().dcasa_envio_diario_id = False
        with self.assertRaises(UserError) as error:
            self.liquidar(self.luis)
        self.assertIn('diario', str(error.exception.args[0]))
        self.assertEqual(
            self.Movimiento.sudo().search_count([('picking_id', '=', salida.id), ('tipo', '=', 'entregado')]), 0
        )
        self.assertEqual(self.Liquidacion.sudo().search_count([('chofer_id', '=', self.luis.id)]), 0)

    def test_el_ajuste_de_cobrar_la_factura_se_puede_apagar(self):
        self.env['dcasa.chofer.ajustes'].sudo().search([], limit=1).cobrar_factura_al_liquidar = False
        pedido, salida, _ = self.caso()
        liquidacion = self.liquidar(self.luis)
        self.assertNotEqual(pedido.invoice_ids.payment_state, 'paid')
        self.assertFalse(liquidacion.linea_ids.filtered(lambda ln: ln.tipo == 'efectivo').cobro_cliente_id)

    def test_la_tarifa_distinta_se_avisa_pero_no_cambia_lo_que_se_paga(self):
        self.luis.sudo().tarifa_entrega = 3.0
        pedido, salida, _ = self.caso()
        pendiente = self.luis._cuenta_pendiente()
        self.assertTrue(any(pedido.name in aviso and 'tarifa' in aviso for aviso in pendiente['avisos']))
        self.assertEqual(pendiente['envios'][0]['monto'], ENVIO)
        self.assertEqual(self.liquidar(self.luis).envios_total, ENVIO)

    def test_varios_pedidos_se_liquidan_juntos(self):
        casos = [self.caso() for _ in range(3)]
        liquidacion = self.liquidar(self.luis)
        self.assertEqual(liquidacion.envios_total, ENVIO * 3)
        self.assertEqual(len(liquidacion.linea_ids), 6)
        self.assertEqual(round(liquidacion.efectivo_total, 2), round(sum(c[2] for c in casos), 2))

    # -- quién puede ----------------------------------------------------------------------------------------------

    def test_liquidar_es_de_gerencia(self):
        pedido, salida, _ = self.caso()
        for usuario in (self.contadora, self.cajera, self.zona, self.vend):
            with self.subTest(usuario.login), self.assertRaises(AccessError):
                self.luis.with_user(usuario)._liquidar()
        self.assertEqual(self.Liquidacion.sudo().search_count([('chofer_id', '=', self.luis.id)]), 0)

    def test_el_estado_de_cuenta_lo_abren_gerencia_contabilidad_y_caja(self):
        for usuario in (self.ger, self.contadora, self.cajera):
            accion = self.luis.with_user(usuario).action_estado_cuenta()
            self.assertEqual(accion['res_model'], 'dcasa.chofer.estado')
        for usuario in (self.zona, self.vend):
            with self.assertRaises(AccessError):
                self.luis.with_user(usuario).action_estado_cuenta()

    def test_el_boton_liquidar_solo_lo_ve_gerencia(self):
        for usuario, ve in ((self.ger, True), (self.contadora, False), (self.cajera, False)):
            arch = self.env['dcasa.chofer.estado'].with_user(usuario).get_view(view_type='form')['arch']
            self.assertEqual('action_liquidar' in arch, ve, usuario.login)

    def test_la_liquidacion_no_se_edita_ni_se_borra_ni_se_crea_a_mano(self):
        pedido, salida, _ = self.caso()
        liquidacion = self.liquidar(self.luis)
        with self.assertRaises(UserError):
            liquidacion.sudo().write({'neto': 1})
        with self.assertRaises(UserError):
            liquidacion.sudo().unlink()
        with self.assertRaises(UserError):
            liquidacion.linea_ids.sudo().write({'monto': 1})
        with self.assertRaises(UserError):
            liquidacion.linea_ids.sudo().unlink()
        with self.assertRaises(AccessError):
            self.Liquidacion.with_user(self.ger).create({'chofer_id': self.luis.id})
        with self.assertRaises(AccessError):
            self.Liquidacion.sudo().create({'chofer_id': self.luis.id})
        self.assertTrue(self.Liquidacion.with_user(self.contadora).browse(liquidacion.id).name)
        with self.assertRaises(AccessError):
            self.Liquidacion.with_user(self.vend).browse(liquidacion.id).name  # noqa: B018

    def test_las_pantallas_cargan(self):
        for usuario in (self.ger, self.contadora):
            for modelo, tipo in (
                ('dcasa.chofer.liquidacion', 'list'),
                ('dcasa.chofer.liquidacion', 'form'),
                ('dcasa.chofer.estado', 'form'),
            ):
                vista = self.env[modelo].with_user(usuario).get_view(view_type=tipo)
                self.assertIn('<' + tipo, vista['arch'])
