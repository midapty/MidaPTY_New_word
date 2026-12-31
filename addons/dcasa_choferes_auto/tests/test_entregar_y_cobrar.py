"""Los pagos del chofer, cerrados: no se entrega sin cobrar, no se devuelve lo cobrado, se cobra desde su panel (también
el saldo de un abono y con la salida ya validada por Bodega) y al liquidar se cuenta el efectivo."""

import re
from datetime import timedelta

from odoo import fields
from odoo.addons.dcasa_choferes.tests.common import PIN
from odoo.addons.dcasa_cobro_entrega.tests.common import TOTAL, HttpCobro, Pasarelas
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from .common import ENVIO, AutoComun


@tagged('post_install', '-at_install')
class TestEntregarYCobrar(AutoComun):
    def test_no_se_entrega_sin_cobrar_ni_se_devuelve_lo_cobrado(self):
        pedido, salida = self.contra_entrega(self.luis)
        viaje = self.entrega_del(salida)
        with self.assertRaisesRegex(UserError, 'Falta cobrar'):
            viaje._marcar(self.luis, 'entregada', 'ok')
        self.assertEqual(viaje.estado, 'tomada')
        self.Movimiento.sudo()._anotar_del_chofer(salida, self.luis)
        for accion in (
            lambda: viaje._marcar(self.luis, 'no_estuvo', 'No contestó'),
            lambda: viaje._marcar(self.luis, 'devuelta', 'No lo quiso'),
            lambda: viaje._dejar(self.luis, 'Se me dañó la moto'),
        ):
            with self.assertRaisesRegex(UserError, 'ya está cobrado'):
                accion()
        viaje._marcar(self.luis, 'entregada', 'ok')
        self.assertEqual(viaje.estado, 'entregada')

    def test_si_caja_corrige_el_efectivo_vuelve_a_faltar(self):
        _pedido, salida = self.contra_entrega(self.luis)
        self.Movimiento.sudo()._anotar_del_chofer(salida, self.luis)
        salida.sudo().dcasa_efectivo_ids.with_user(self.cajera).action_corregir('Se anotó por error')
        self.env.invalidate_all()
        viaje = self.entrega_del(salida)
        with self.assertRaisesRegex(UserError, 'Falta cobrar'):
            viaje._marcar(self.luis, 'entregada', 'ok')
        viaje._marcar(self.luis, 'no_estuvo', 'No contestó')

    def test_lo_que_pago_en_caja_deja_entregar(self):
        pedido, salida = self.contra_entrega(self.luis)
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=pedido.invoice_ids.ids
        ).create({'journal_id': self.diario_efectivo.id})._create_payments()
        self.env.invalidate_all()
        self.entrega_del(salida)._marcar(self.luis, 'entregada', 'ok')

    def test_un_pago_parcial_en_caja_mas_el_efectivo_no_vuelve_a_pedir(self):
        pedido, salida = self.contra_entrega(self.luis)
        total = self.total_a_cobrar(pedido)
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=pedido.invoice_ids.ids
        ).create({'journal_id': self.diario_efectivo.id, 'amount': 30})._create_payments()
        self.env.invalidate_all()
        self.assertEqual(self.Movimiento.sudo()._anotar_del_chofer(salida, self.luis), total - 30)
        self.assertEqual(self.Movimiento.sudo()._anotar_del_chofer(salida, self.luis), 0)
        self.entrega_del(salida)._marcar(self.luis, 'entregada', 'ok')
        self.despachar(salida)
        self.liquidar(self.luis)
        self.assertEqual(pedido.invoice_ids.payment_state, 'paid')
        self.assertEqual(self.Movimiento.sudo()._anotar_del_chofer(salida, self.luis), 0)

    def test_una_factura_anulada_no_es_dinero(self):
        pedido, salida = self.contra_entrega(self.luis)
        factura = pedido.invoice_ids
        self.env['account.move.reversal'].with_context(active_model='account.move', active_ids=factura.ids).create(
            {'journal_id': factura.journal_id.id, 'reason': 'Mal hecha'}
        ).modify_moves()
        self.env.invalidate_all()
        self.assertEqual(factura.payment_state, 'reversed')
        with self.assertRaisesRegex(UserError, 'Falta cobrar'):
            self.entrega_del(salida)._marcar(self.luis, 'entregada', 'ok')

    def test_corregido_el_efectivo_lo_puede_llevar_y_cobrar_otro(self):
        _pedido, salida = self.contra_entrega(self.luis)
        self.Movimiento.sudo()._anotar_del_chofer(salida, self.luis)
        salida.sudo().dcasa_efectivo_ids.with_user(self.cajera).action_corregir('Se anotó por error')
        self.env.invalidate_all()
        viaje = self.entrega_del(salida)
        viaje.with_user(self.ger)._asignar(self.mario)
        self.env.invalidate_all()
        self.assertEqual(salida.dcasa_transportista_id, self.mario.transportista_id)
        self.assertGreater(self.Movimiento.sudo()._anotar_del_chofer(salida, self.mario), 0)

    def test_contabilidad_no_paga_un_envio_sin_cobrar_y_gerencia_si(self):
        pedido, salida = self.contra_entrega(self.luis)
        self.despachar(salida)
        envio = self.PorPagar.search([('orden_id', '=', pedido.id)])
        with self.assertRaisesRegex(AccessError, 'falta cobrarle'):
            envio.with_user(self.contadora)._pagar(chofer=self.contacto_luis)
        envio.with_user(self.ger)._pagar(chofer=self.contacto_luis)
        self.assertEqual(envio.estado, 'pagado')

    def test_quien_ya_no_lo_lleva_no_anota_efectivo(self):
        _pedido, salida = self.contra_entrega(self.luis)
        with self.assertRaisesRegex(UserError, 'ya no lo llevas'):
            self.Movimiento.sudo()._anotar_del_chofer(salida, self.mario)
        self.entrega_del(salida)._marcar(self.luis, 'no_estuvo', 'No contestó')
        with self.assertRaisesRegex(UserError, 'ya no lo llevas'):
            self.Movimiento.sudo()._anotar_del_chofer(salida, self.luis)

    def test_a_mano_sin_cobrar_solo_caja_o_gerencia_y_queda_escrito(self):
        pedido, salida = self.contra_entrega(self.luis)
        self.despachar(salida)
        viaje = self.entrega_del(salida)
        zona = new_test_user(self.env, login='zona_auto', groups='base.group_user,dcasa_zona_ataque.group_za_persona')
        with self.assertRaisesRegex(UserError, 'que Caja o Gerencia'):
            viaje.with_user(zona)._marcar_a_mano()
        viaje.with_user(self.ger)._marcar_a_mano()
        self.assertEqual(viaje.estado, 'entregada')
        self.assertIn('sin cobrar', ' '.join(pedido.message_ids.mapped('body')))
        # Y mientras no entre ese dinero, el envío no se le paga al chofer.
        pendiente = self.luis._cuenta_pendiente()
        self.assertFalse(pendiente['envios'])
        self.assertIn('falta cobrarle', pendiente['bloqueados'][0]['motivo'])
        with self.assertRaisesRegex(UserError, 'falta cobrarle'):
            self.liquidar(self.luis)


@tagged('post_install', '-at_install')
class TestLiquidarContando(AutoComun):
    def caso(self):
        pedido, salida = self.contra_entrega(self.luis)
        cobrado = self.cobrar_efectivo_y_entregar(self.luis, pedido, salida)
        self.despachar(salida)
        return pedido, cobrado

    def estado(self):
        return self.Estado.with_user(self.ger).create({'chofer_id': self.luis.id})

    def test_hay_que_escribir_cuanto_efectivo_entrego(self):
        _pedido, cobrado = self.caso()
        estado = self.estado()
        with self.assertRaisesRegex(UserError, 'Cuenta el efectivo'):
            estado.action_liquidar()
        for malo in (cobrado + 1, -5):
            estado.efectivo_recibido = malo
            with self.assertRaisesRegex(UserError, 'cuenta otra vez'):
                estado.action_liquidar()
        self.assertFalse(self.Liquidacion.sudo().search([('chofer_id', '=', self.luis.id)]))
        estado.efectivo_recibido = cobrado
        liquidacion = self.Liquidacion.browse(estado.action_liquidar()['res_id'])
        self.assertEqual((liquidacion.efectivo_total, liquidacion.envios_total), (cobrado, ENVIO))

    def test_si_trae_menos_lo_que_falta_sigue_a_su_nombre(self):
        uno, cobrado = self.caso()
        dos, _ = self.caso()
        estado = self.estado()
        estado.efectivo_recibido = cobrado + 3
        liquidacion = self.Liquidacion.browse(estado.action_liquidar()['res_id'])
        self.assertEqual(liquidacion.efectivo_total, cobrado + 3)
        self.assertIn('le faltan', liquidacion.nota)
        with self.assertRaisesRegex(UserError, 'Cuenta el efectivo'):
            estado.action_liquidar()  # tocar otra vez no da por recibido lo mismo
        self.assertEqual(uno.invoice_ids.payment_state, 'paid')
        self.assertEqual(dos.invoice_ids.payment_state, 'partial')
        luis = self.luis.with_user(self.ger)
        luis.invalidate_recordset()
        self.assertAlmostEqual(luis.efectivo_por_rendir, cobrado - 3)

    def test_sin_factura_lo_dice_en_el_comprobante(self):
        _pedido, salida = self.contra_entrega(self.luis, facturar=False)
        self.cobrar_efectivo_y_entregar(self.luis, _pedido, salida)
        liquidacion = self.liquidar(self.luis)
        self.assertIn('ninguna factura', liquidacion.nota)


@tagged('post_install', '-at_install')
class TestPanelCobrar(AutoComun, HttpCase):
    def entrar(self, celular):
        self.opener.cookies.clear()
        token = self.csrf_de(self.url_open('/choferes').text)
        self.url_open('/choferes/entrar', data={'csrf_token': token, 'celular': celular, 'pin': PIN})

    def test_el_panel_dice_cuanto_cobrar_y_anota_el_efectivo_una_vez(self):
        pedido, salida = self.contra_entrega(self.luis)
        viaje = self.entrega_del(salida)
        total = self.total_a_cobrar(pedido)
        ruta = f'/choferes/entrega/{viaje.codigo}'
        self.entrar(self.luis.celular)
        self.assertIn('Cobrar', self.url_open('/choferes/mias').text)
        pagina = self.url_open(ruta).text
        self.assertIn(pedido._dcasa_monto_txt(total), pagina.replace('&#160;', '\xa0'))
        token = self.csrf_de(pagina)
        self.assertIn('Falta cobrar', self.url_open(
            ruta + '/marcar', data={'csrf_token': token, 'resultado': 'entregada'}).text)
        # Vio otro monto en su pantalla: no se anota.
        self.assertIn('El monto cambió', self.url_open(
            ruta + '/efectivo', data={'csrf_token': token, 'visto': '1.00'}).text)
        self.assertFalse(salida.sudo().dcasa_efectivo_ids)
        visto = re.search(r'name="visto" value="([^"]+)"', pagina).group(1)
        for _toque in range(2):
            self.url_open(ruta + '/efectivo', data={'csrf_token': token, 'visto': visto})
        self.env.invalidate_all()
        self.assertEqual(salida.sudo().dcasa_efectivo_ids.mapped('monto'), [total])
        self.assertIn('Ya está cobrado', self.url_open(ruta).text)
        self.url_open(ruta + '/marcar', data={'csrf_token': token, 'resultado': 'entregada'})
        self.env.invalidate_all()
        self.assertEqual(viaje.estado, 'entregada')

    def test_otro_chofer_no_cobra_y_sin_csrf_tampoco(self):
        pedido, salida = self.contra_entrega(self.luis)
        ruta = f'/choferes/entrega/{self.entrega_del(salida).codigo}/efectivo'
        visto = f'{self.total_a_cobrar(pedido):.2f}'
        self.entrar(self.mario.celular)
        token = self.csrf_de(self.url_open('/choferes/cuenta').text)
        self.assertEqual(self.url_open(ruta, data={'csrf_token': token, 'visto': visto}).status_code, 404)
        self.entrar(self.luis.celular)
        self.assertEqual(self.url_open(ruta, data={'visto': visto}).status_code, 400)
        self.env.invalidate_all()
        self.assertFalse(salida.sudo().dcasa_efectivo_ids)

    def test_el_camino_tiene_el_paso_de_cobrar_y_no_deja_entregar_antes(self):
        """Con algo por cobrar el camino es Tomado · En camino · Cobrar · Entregar: lo que toca es cobrar, el botón
        de abajo lleva a cobrar y «Entregado» espera. Cobrado, lo que toca es entregar."""
        _pedido, salida = self.contra_entrega(self.luis)
        viaje = self.entrega_del(salida)
        ruta = f'/choferes/entrega/{viaje.codigo}'
        self.entrar(self.luis.celular)
        token = self.csrf_de(self.url_open(ruta).text)

        def camino(html):
            lista = re.search(r'<ol class="pasos"[^>]*>(.*?)</ol>', html, re.S).group(1)
            return [(clase, ' '.join(re.sub(r'<[^>]+>', ' ', texto).split()))
                    for clase, texto in re.findall(r'<li(?: class="(\w+)")?>(.*?)</li>', lista, re.S)]

        pagina = self.url_open(ruta + '/en-camino', data={'csrf_token': token}).text
        self.assertEqual(camino(pagina), [('hecho', 'Tomado (listo)'), ('hecho', 'En camino (listo)'),
                                          ('ahora', 'Cobrar (ahora)'), ('', 'Entregar')])
        self.assertIn('Ahora: cobra', pagina)
        franja = pagina.split('class="barra"')[1]
        self.assertIn('href="#cobrar"', franja)
        self.assertIn('Cobrar y entregar', franja)
        self.assertIn('class="op entregada fuerte espera"', pagina)
        self.assertIn('Sin cobrar no se puede marcar como entregado', pagina)
        self.assertEqual(len(re.findall(r'<h2[^>]*class="paso"', pagina)), 3)
        visto = re.search(r'name="visto" value="([^"]+)"', pagina).group(1)
        self.url_open(ruta + '/efectivo', data={'csrf_token': token, 'visto': visto})
        pagina = self.url_open(ruta).text
        self.assertEqual(camino(pagina), [('hecho', 'Tomado (listo)'), ('hecho', 'En camino (listo)'),
                                          ('hecho', 'Cobrado (listo)'), ('ahora', 'Entregar (ahora)')])
        self.assertIn('Ahora: entrégalo', pagina)
        franja = pagina.split('class="barra"')[1]
        self.assertIn('href="#como-salio"', franja)
        self.assertIn('Entregar el pedido', franja)
        self.assertNotIn('espera', pagina.split('id="como-salio"')[1].split('</summary>')[0])
        self.assertNotIn('Sin cobrar no se puede', pagina)

    def test_un_pedido_ya_pagado_no_muestra_dinero(self):
        viaje = self.disponible()
        viaje._tomar(self.luis)
        self.entrar(self.luis.celular)
        self.assertNotIn('id="cobrar"', self.url_open(f'/choferes/entrega/{viaje.codigo}').text)


@tagged('post_install', '-at_install')
class TestYappyConElViaje(HttpCobro, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_cobro()

    def setUp(self):
        super().setUp()
        self.encender()
        self.orden = self.asignar()
        self.como(self.uno)
        self.chofer = (
            self.env['dcasa.chofer'].sudo()
            .create({'name': 'Moto Inventado', 'celular': '6000-7001', 'transportista_id': self.uno.id})
        )
        self.salida_ = self.salida(self.orden)
        self.salida_._seguir_al_transportista()
        self.fila = self.env['dcasa.chofer.entrega'].sudo().search([('picking_id', '=', self.salida_.id)])

    def pagar(self):
        with Pasarelas():
            cobro = self.abrir_cobro(self.orden, 'yappy')
            with self.assertRaisesRegex(UserError, 'todavía no dice PAGADO'):
                self.fila._marcar(self.chofer, 'entregada', 'ok')
            self.aviso_yappy(cobro.transaction_id, 'E')
        self.env.invalidate_all()
        return cobro

    def test_se_cobra_con_yappy_aunque_bodega_ya_valido_la_salida(self):
        self.salida_.move_ids.quantity = self.salida_.move_ids.product_uom_qty
        self.salida_.with_context(skip_backorder=True).button_validate()
        self.assertEqual(self.salida_.state, 'done')
        self.assertEqual(self.pagar().estado, 'pagado')
        self.assertEqual(self.fila.estado, 'entregada')

    def test_un_viaje_que_ya_no_lleva_no_se_cobra(self):
        self.fila._marcar(self.chofer, 'no_estuvo', 'No contestó')
        self.assertIn('no está en tu entrega', self.orden._dcasa_cobro_motivo(self.uno))

    def test_una_revision_resuelta_y_devuelta_deja_cobrar(self):
        with Pasarelas():
            cobro = self.abrir_cobro(self.orden, 'yappy')
        cobro.transaction_id.sudo().state = 'error'
        cobro._escribir(estado='revision')
        self.assertTrue(self.orden._dcasa_cobro_con_dinero())
        cobro.sudo().action_revisado()
        self.assertFalse(self.orden._dcasa_cobro_con_dinero())
        self.env['dcasa.efectivo.movimiento'].sudo()._anotar_del_chofer(self.salida_, self.chofer)
        self.fila._marcar(self.chofer, 'entregada', 'ok')

    def test_bodega_valido_hace_dias_y_la_pagina_de_cobro_sigue_abierta(self):
        self.salida_.move_ids.quantity = self.salida_.move_ids.product_uom_qty
        self.salida_.with_context(skip_backorder=True).button_validate()
        self.salida_.date_done = fields.Datetime.now() - timedelta(days=5)
        self.assertTrue(self.entrega_de(self.orden)._abierta())
        self.assertTrue(self.fila._vista_tomada()['cobro']['pagina'])
        self.fila._marcar(self.chofer, 'no_estuvo', 'No contestó')
        self.assertFalse(self.entrega_de(self.orden)._abierta())

    def con_abono(self, abono=20.0):
        if 'dcasa_abono_recibido_el' not in self.orden._fields:
            self.skipTest('sin el módulo del abono')
        self.env['payment.transaction'].sudo().create({
            'provider_id': self.tilopay_prov.id, 'amount': abono, 'currency_id': self.orden.currency_id.id,
            'payment_method_id': self.env.ref('dcasa_pago_tilopay.payment_method_tilopay').id,
            'partner_id': self.orden.partner_id.id, 'sale_order_ids': [(6, 0, self.orden.ids)], 'state': 'done'})
        self.orden._dcasa_abono_escribir(dcasa_abono_elegido=True, dcasa_abono_monto=abono,
                                         dcasa_abono_recibido_el=fields.Datetime.now())
        self.env.flush_all()
        self.env.invalidate_all()

    def test_el_saldo_de_un_abono_se_cobra_con_yappy_por_ese_monto(self):
        self.con_abono()
        self.assertEqual(self.orden._dcasa_por_cobrar(), TOTAL - 20)
        cobro = self.pagar()
        self.assertEqual((cobro.monto, cobro.estado), (TOTAL - 20, 'pagado'))
        self.assertEqual(self.orden._dcasa_por_cobrar(), 0)
        self.assertIn('Ya hay un cobro', self.orden._dcasa_cobro_motivo(self.uno))

    def test_el_saldo_ya_cobrado_en_efectivo_no_se_cobra_otra_vez(self):
        self.con_abono()
        self.env['dcasa.efectivo.movimiento'].sudo()._anotar_del_chofer(self.salida_, self.chofer)
        self.assertEqual(self.orden._dcasa_cobro_efectivo_anotado(), TOTAL - 20)
        self.assertTrue(self.orden._dcasa_cobro_motivo(self.uno))
