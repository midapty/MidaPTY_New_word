"""Pago contra entrega (models/contra_entrega.py, docs/superpowers/specs/2026-11-29-pago-contra-entrega-diseno.md).

Un cliente no puede marcarse pagado ni elegir la opción donde no aplica; el total a cobrar sale del pedido; sin
confirmar no se despacha; «No se entregó» libera las existencias; sin cobro registrado no hay puntos ni comisión; el
barrido de apartados no lo anula; la nota de entrega trae el monto solo si es contra entrega, y sin costos.
"""
import itertools
import re
from datetime import datetime, timedelta

from freezegun import freeze_time

from odoo import Command, fields
from odoo.addons.dcasa_socios.tests.common import parche_de_reglas_de_prueba
from odoo.addons.website_dcasa.models.contra_entrega import PARAMETRO_DIAS, PARAMETRO_TOPE
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged
from odoo.tests.common import JsonRpcException
from odoo.tools.misc import mute_logger
from odoo.addons.website_dcasa.models.contra_entrega import monto_como_en_la_tienda

DOMICILIO = 'Entrega a domicilio: te cotizamos por WhatsApp'
RETIRO = 'Retiro en tienda'
CONTADOR = itertools.count(1)


class ContraEntregaComun:
    """Un pedido de la tienda con ITBMS y existencias, listo para elegir cómo pagar."""

    @classmethod
    def preparar(cls):
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.website = cls.env.ref('website.default_website')
        cls.company = cls.env.company
        cls.itbms = cls.env['account.tax'].create({
            'name': 'ITBMS de prueba (contra entrega)', 'amount': 7.0, 'amount_type': 'percent',
            'type_tax_use': 'sale'})
        cls.producto = cls.env['product.product'].create({
            'name': 'Crema de prueba (contra entrega)', 'type': 'consu', 'is_storable': True, 'list_price': 100.0,
            'standard_price': 37.77, 'invoice_policy': 'order', 'taxes_id': [Command.set(cls.itbms.ids)]})
        almacen = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.ubicacion = almacen.lot_stock_id
        cls.env['stock.quant']._update_available_quantity(cls.producto, cls.ubicacion, 10.0)
        Carrier = cls.env['delivery.carrier'].with_context(active_test=False)
        cls.domicilio = Carrier.search([('name', '=', DOMICILIO)], limit=1)
        cls.retiro = Carrier.search([('name', '=', RETIRO)], limit=1)
        cls.proveedor = cls.env['payment.provider'].with_context(active_test=False).search(
            [('dcasa_contra_entrega', '=', True)])
        cls.cliente = cls.env['res.partner'].create({
            'name': 'Cliente Contra Entrega', 'phone': '+507 6000-0123', 'email': 'cliente.ce@example.com',
            'street': 'Calle de prueba 7', 'city': 'Ciudad de Prueba', 'country_id': cls.env.ref('base.pa').id})
        cls.con_ubicacion(cls.cliente)
        cls.equipo = new_test_user(
            cls.env, login='contra_entrega_equipo', name='Persona del equipo',
            groups='base.group_user,sales_team.group_sale_salesman_all_leads,stock.group_stock_user,'
                   'account.group_account_invoice')
        cls.portal = new_test_user(cls.env, login='contra_entrega_portal', name='Cliente del portal',
                                   groups='base.group_portal')

    @classmethod
    def con_ubicacion(cls, partner):
        """Lo que el checkout exige para entregar a domicilio (si ``dcasa_ubicacion`` está instalado)."""
        if 'dcasa_ubic_origen' in partner._fields:
            partner._dcasa_poner_escrita(referencia='Casa verde, portón negro')

    def pedido(self, carrier=None, cantidad=2, envio=5.0, precio=None, cliente=None):
        orden = self.env['sale.order'].create({
            'partner_id': (cliente or self.cliente).id, 'website_id': self.website.id,
            'order_line': [Command.create({
                'product_id': self.producto.id, 'product_uom_qty': cantidad,
                **({'price_unit': precio} if precio is not None else {})})]})
        carrier = self.domicilio if carrier is None else carrier
        if carrier:
            orden.carrier_id = carrier
            orden.set_delivery_line(carrier, envio)
        return orden

    def transaccion(self, orden, monto=None, proveedor=None):
        proveedor = proveedor or self.proveedor
        return self.env['payment.transaction'].sudo().create({
            'provider_id': proveedor.id, 'payment_method_id': proveedor.payment_method_ids[:1].id,
            'reference': f'CE-{orden.id}-{next(CONTADOR)}',
            'amount': orden.amount_total if monto is None else monto, 'currency_id': orden.currency_id.id,
            'partner_id': orden.partner_invoice_id.id, 'operation': 'online_direct',
            'sale_order_ids': [Command.set(orden.ids)]})

    def elegir(self, orden):
        """Lo que pasa cuando el cliente elige «Pago contra entrega»: la transacción queda pendiente y Odoo confirma."""
        tx = self.transaccion(orden)
        tx._set_pending()
        tx._post_process()
        return tx

    def pedido_confirmado(self, **kw):
        orden = self.pedido(**kw)
        self.elegir(orden)
        self.assertEqual(orden.state, 'sale')
        return orden

    def reservado(self):
        quants = self.env['stock.quant'].search([
            ('product_id', '=', self.producto.id), ('location_id', '=', self.ubicacion.id)])
        return sum(quants.mapped('reserved_quantity'))

    def salida(self, orden):
        return orden.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')

    def despachar(self, entrega):
        for movimiento in entrega.move_ids:
            movimiento.quantity = movimiento.product_uom_qty
        entrega.move_ids.picked = True
        return entrega.with_context(skip_sms=True, skip_backorder=True).button_validate()

    def ofrecidos(self, orden):
        return self.env['payment.provider'].sudo()._get_compatible_providers(
            self.company.id, orden.partner_id.id, orden.amount_total, currency_id=orden.currency_id.id,
            sale_order_id=orden.id)


@tagged('post_install', '-at_install')
class TestContraEntrega(ContraEntregaComun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar()

    # --- El proveedor ---------------------------------------------------------------------------------------------

    def test_el_proveedor_nace_encendido_publicado_y_con_su_metodo(self):
        self.assertEqual(len(self.proveedor), 1)
        self.assertEqual((self.proveedor.state, self.proveedor.is_published), ('enabled', True))
        self.assertEqual(self.proveedor.custom_mode, 'cash_on_delivery')
        self.assertEqual(self.proveedor.name, 'Pago contra entrega')
        tienda = self.env.ref('delivery.payment_provider_cod')
        self.assertNotEqual(self.proveedor, tienda)
        self.assertFalse(tienda.dcasa_contra_entrega, '«Pago en la tienda» sigue como estaba')
        self.assertEqual(tienda.name, 'Pago en la tienda')
        metodo = self.proveedor.payment_method_ids
        self.assertEqual(len(metodo), 1)
        self.assertEqual(metodo.name, 'Pago contra entrega')
        self.assertNotEqual(metodo, self.env.ref('delivery.payment_method_cash_on_delivery'),
                            'método propio: no se junta con «Pago en la tienda»')
        self.assertIn('WhatsApp', str(self.proveedor.with_context(lang='es_419').pending_msg))

    def test_se_puede_repetir_y_lo_apagado_se_respeta(self):
        Proveedor = self.env['payment.provider'].with_context(active_test=False)
        self.website._dcasa_pagos()
        self.website._dcasa_pagos()
        self.assertEqual(Proveedor.search_count([('dcasa_contra_entrega', '=', True)]), 1)
        self.proveedor.write({'state': 'disabled', 'is_published': False})
        self.website._dcasa_pagos()
        self.assertEqual(self.proveedor.state, 'disabled', 'Gerencia lo apagó: una migración no lo vuelve a encender')
        self.assertEqual(len(self.proveedor.payment_method_ids), 1)

    # --- Dónde se ofrece ----------------------------------------------------------------------------------------

    def test_se_ofrece_con_entrega_a_domicilio(self):
        orden = self.pedido()
        self.assertEqual(orden._dcasa_contra_entrega_motivo(), '')
        self.assertIn(self.proveedor, self.ofrecidos(orden))

    def test_no_se_ofrece_con_retiro_en_tienda(self):
        orden = self.pedido(carrier=self.retiro)
        self.assertIn('domicilio', orden._dcasa_contra_entrega_motivo())
        self.assertNotIn(self.proveedor, self.ofrecidos(orden))

    def test_no_se_ofrece_sin_entrega_elegida(self):
        orden = self.pedido(carrier=self.env['delivery.carrier'])
        self.assertFalse(orden.carrier_id)
        self.assertTrue(orden._dcasa_contra_entrega_motivo())
        self.assertNotIn(self.proveedor, self.ofrecidos(orden))

    def test_no_se_ofrece_si_el_proveedor_esta_apagado(self):
        orden = self.pedido()
        self.proveedor.state = 'disabled'
        self.assertNotIn(self.proveedor, self.ofrecidos(orden))
        with self.assertRaises(ValidationError):
            self.transaccion(orden)

    def test_el_tope_es_configurable_y_vacio_es_sin_tope(self):
        orden = self.pedido()   # 2 × 100 + ITBMS + 5 = 219.00
        self.assertEqual(orden.amount_total, 219.0)
        Parametros = self.env['ir.config_parameter'].sudo()
        self.assertFalse(Parametros.get_param(PARAMETRO_TOPE), 'de fábrica no hay tope ni cifra inventada')
        self.assertEqual(orden._dcasa_contra_entrega_motivo(), '')
        for valor, aplica in (('218.99', False), ('219', True), ('1000', True), ('0', True), ('', True)):
            with self.subTest(tope=valor):
                Parametros.set_param(PARAMETRO_TOPE, valor)
                self.assertEqual(orden._dcasa_contra_entrega_motivo() == '', aplica)
                self.assertEqual(self.proveedor in self.ofrecidos(orden), aplica)
        Parametros.set_param(PARAMETRO_TOPE, '218.99')
        with self.assertRaises(ValidationError):
            self.transaccion(orden)

    def test_el_tope_se_cambia_desde_ajustes(self):
        ajustes = self.env['res.config.settings'].create({'dcasa_contra_entrega_tope': 150.0})
        ajustes.execute()
        self.assertEqual(self.env['ir.config_parameter'].sudo().get_param(PARAMETRO_TOPE), '150.0')
        self.assertTrue(self.pedido()._dcasa_contra_entrega_motivo(), 'pasa de 150')

    def test_pedido_en_cero_no_se_cobra_contra_entrega(self):
        orden = self.pedido(precio=0.0, envio=0.0)
        self.assertEqual(orden.amount_total, 0.0)
        self.assertTrue(orden._dcasa_contra_entrega_motivo())
        with self.assertRaises(ValidationError):
            self.transaccion(orden, monto=0.0)

    # --- Un cliente no puede forzarlo ---------------------------------------------------------------------------

    def test_no_se_puede_crear_la_transaccion_donde_no_aplica(self):
        retiro = self.pedido(carrier=self.retiro)
        with self.assertRaises(ValidationError):
            self.transaccion(retiro)
        orden = self.pedido()
        for monto in (-5.0, 0.0, orden.amount_total + 1):
            with self.subTest(monto=monto), self.assertRaises(ValidationError):
                self.transaccion(orden, monto=monto)
        with self.assertRaises(ValidationError):   # sin pedido
            self.env['payment.transaction'].sudo().create({
                'provider_id': self.proveedor.id, 'payment_method_id': self.proveedor.payment_method_ids.id,
                'reference': f'CE-SIN-PEDIDO-{next(CONTADOR)}', 'amount': 10.0,
                'currency_id': orden.currency_id.id, 'partner_id': self.cliente.id, 'operation': 'online_direct'})
        self.assertFalse(retiro.transaction_ids)

    def test_si_cambia_la_entrega_despues_de_elegir_no_se_confirma(self):
        orden = self.pedido()
        tx = self.transaccion(orden)
        orden.carrier_id = self.retiro
        tx._set_pending()
        tx._post_process()
        self.assertEqual(tx.state, 'cancel')
        self.assertEqual(orden.state, 'draft', 'el pedido no se confirmó')
        self.assertFalse(orden.dcasa_contra_entrega)

    def test_si_el_carrito_pasa_el_tope_despues_de_elegir_no_se_confirma(self):
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_TOPE, '300')
        orden = self.pedido()
        tx = self.transaccion(orden)
        orden.order_line.filtered(lambda ln: ln.product_id == self.producto).product_uom_qty = 5
        tx._set_pending()
        tx._post_process()
        self.assertEqual((tx.state, orden.state), ('cancel', 'draft'))

    def test_si_el_carrito_cambia_dentro_del_tope_se_confirma_con_nota(self):
        orden = self.pedido()
        tx = self.transaccion(orden)
        orden.order_line.filtered(lambda ln: ln.product_id == self.producto).product_uom_qty = 3
        tx._set_pending()
        tx._post_process()
        self.assertEqual(orden.state, 'sale')
        self.assertTrue(orden.dcasa_contra_entrega_por_confirmar, 'una persona lo confirma con el cliente')
        self.assertIn('El total cambió', ' '.join(orden.message_ids.mapped(lambda m: m.body or '')))
        self.assertEqual(orden.dcasa_cobrar_al_entregar, orden.amount_total, 'se cobra lo que dice el pedido, no la tx')

    def test_el_cliente_no_puede_marcar_pagado_el_pago_contra_entrega(self):
        orden = self.pedido()
        tx = self.transaccion(orden)
        tx._set_pending()
        publico = self.env.ref('base.public_user')
        for usuario in (publico, self.portal):
            with self.subTest(usuario=usuario.login):
                en_la_tienda = tx.with_user(usuario).sudo()   # como las rutas de la tienda: sudo, pero del visitante
                with self.assertRaises(AccessError):
                    en_la_tienda._set_done()
                with self.assertRaises(AccessError):
                    en_la_tienda._set_authorized()
        self.assertEqual(tx.state, 'pending')
        self.assertFalse(orden.amount_paid)
        tx.with_user(self.equipo).sudo()._set_done()   # una persona del equipo sí puede
        self.assertEqual(tx.state, 'done')

    def test_las_marcas_no_se_escriben_a_mano(self):
        orden = self.pedido()
        with self.assertRaises(UserError):
            orden.with_user(self.equipo).write({'dcasa_contra_entrega': True})
        with self.assertRaises(UserError):
            orden.with_user(self.equipo).write({'dcasa_contra_entrega_por_confirmar': False})
        otra = self.env['sale.order'].with_user(self.equipo).create({
            'partner_id': self.cliente.id, 'dcasa_contra_entrega': True, 'dcasa_contra_entrega_por_confirmar': False})
        self.assertFalse(otra.dcasa_contra_entrega, 'una marca de la creación se descarta')

    # --- Qué pasa al elegirlo -----------------------------------------------------------------------------------

    def test_el_pedido_aparta_las_existencias_y_queda_por_confirmar(self):
        orden = self.pedido_confirmado()
        self.assertTrue(orden.dcasa_contra_entrega)
        self.assertTrue(orden.dcasa_contra_entrega_por_confirmar)
        self.assertEqual(self.reservado(), 2.0, 'las existencias quedan apartadas')
        self.assertFalse(orden.dcasa_apartado_vence, 'no es un apartado: no tiene fecha de vencimiento')
        self.assertFalse(orden.dcasa_contra_entrega_confirmo_id)
        self.assertTrue(self.salida(orden))
        self.assertFalse(orden.invoice_ids)
        self.assertEqual(orden.amount_paid, 0.0, 'nunca se marca pagado solo')

    def test_el_total_a_cobrar_es_productos_envio_e_itbms(self):
        orden = self.pedido_confirmado()
        # 2 × 100.00 + ITBMS 7 % (14.00 por unidad ×2 → 14.00) + envío 5.00
        self.assertEqual(orden.amount_untaxed, 205.0)
        self.assertEqual(orden.amount_tax, 14.0)
        self.assertEqual(orden.amount_total, 219.0)
        self.assertEqual(orden.dcasa_cobrar_al_entregar, 219.0)
        self.assertEqual(orden._dcasa_cobrar_texto(), 'Cobrar al entregar: ' + monto_como_en_la_tienda(self.env, 219, self.env.company.currency_id))
        # Si el equipo cotiza el envío (cambia el total) el monto sigue al pedido, nunca queda uno viejo.
        linea = orden.order_line.filtered('is_delivery')
        linea.price_unit = 8.0
        self.assertEqual(orden.amount_total, 222.0)
        self.assertEqual(orden.dcasa_cobrar_al_entregar, 222.0)

    def test_no_es_contra_entrega_no_hay_monto_a_cobrar(self):
        orden = self.pedido()
        orden.action_confirm()
        self.assertFalse(orden.dcasa_contra_entrega)
        self.assertEqual(orden.dcasa_cobrar_al_entregar, 0.0)
        self.assertEqual(orden._dcasa_cobrar_texto(), '')

    # --- Sin confirmar no se despacha ----------------------------------------------------------------------------

    def test_sin_confirmar_no_se_despacha_y_confirmado_si(self):
        orden = self.pedido_confirmado()
        entrega = self.salida(orden)
        with self.assertRaises(UserError):
            self.despachar(entrega)
        with self.assertRaises(UserError):
            entrega._action_done()
        self.assertNotEqual(entrega.state, 'done')
        orden.with_user(self.equipo).action_dcasa_confirmar_contra_entrega()
        self.assertFalse(orden.dcasa_contra_entrega_por_confirmar)
        self.assertEqual(orden.dcasa_contra_entrega_confirmo_id, self.equipo)
        self.assertTrue(orden.dcasa_contra_entrega_confirmado_el)
        self.assertIn('confirmó el pago contra entrega', ' '.join(orden.message_ids.mapped(lambda m: m.body or '')))
        self.despachar(entrega.with_user(self.equipo))
        self.assertEqual(entrega.state, 'done')
        self.assertEqual(orden.dcasa_cobrar_al_entregar, 219.0, 'salió, pero falta cobrarlo (lo registra una persona)')

    def test_no_se_confirma_dos_veces(self):
        orden = self.pedido_confirmado()
        orden.with_user(self.equipo).action_dcasa_confirmar_contra_entrega()
        quien = orden.dcasa_contra_entrega_confirmo_id
        otra = new_test_user(self.env, login='contra_entrega_otra', name='Otra persona',
                             groups='base.group_user,sales_team.group_sale_salesman_all_leads')
        with self.assertRaises(UserError):
            orden.with_user(otra).action_dcasa_confirmar_contra_entrega()
        self.assertEqual(orden.dcasa_contra_entrega_confirmo_id, quien, 'no se pisa quién lo confirmó')

    def test_el_cliente_no_puede_confirmar_ni_anular(self):
        orden = self.pedido_confirmado()
        for accion in ('action_dcasa_confirmar_contra_entrega', 'action_dcasa_no_se_entrego'):
            with self.subTest(accion=accion), self.assertRaises(AccessError):
                getattr(orden.with_user(self.portal), accion)()
        self.assertTrue(orden.dcasa_contra_entrega_por_confirmar)
        self.assertEqual(orden.state, 'sale')

    def test_confirmar_un_pedido_que_no_es_contra_entrega_falla(self):
        orden = self.pedido()
        orden.action_confirm()
        with self.assertRaises(UserError):
            orden.with_user(self.equipo).action_dcasa_confirmar_contra_entrega()
        with self.assertRaises(UserError):
            orden.with_user(self.equipo).action_dcasa_no_se_entrego()

    def test_una_persona_que_confirma_el_pedido_a_mano_lo_da_por_confirmado(self):
        orden = self.pedido()
        orden._dcasa_contra_entrega_marcar()
        orden.with_user(self.equipo).action_confirm()
        self.assertFalse(orden.dcasa_contra_entrega_por_confirmar)
        self.assertEqual(orden.dcasa_contra_entrega_confirmo_id, self.equipo)

    # --- «No se entregó» -----------------------------------------------------------------------------------------

    def test_no_se_entrego_libera_las_existencias_y_anula_todo(self):
        orden = self.pedido_confirmado()
        tx = orden.transaction_ids
        self.assertEqual(self.reservado(), 2.0)
        orden.with_user(self.equipo).action_dcasa_no_se_entrego()
        self.assertEqual(orden.state, 'cancel')
        self.assertEqual(self.reservado(), 0.0, 'las existencias vuelven')
        self.assertEqual(tx.state, 'cancel')
        self.assertEqual(set(self.salida(orden).mapped('state')), {'cancel'})
        self.assertFalse(orden.dcasa_contra_entrega_por_confirmar)
        self.assertTrue(orden.dcasa_contra_entrega, 'queda dicho que era contra entrega')
        self.assertIn('No se entregó', ' '.join(orden.message_ids.mapped(lambda m: m.body or '')))
        with self.assertRaises(UserError):
            orden.with_user(self.equipo).action_dcasa_no_se_entrego()   # ya está anulado

    def test_no_se_entrego_con_la_entrega_ya_salida_pide_devolucion(self):
        orden = self.pedido_confirmado()
        orden.with_user(self.equipo).action_dcasa_confirmar_contra_entrega()
        self.despachar(self.salida(orden).with_user(self.equipo))
        with self.assertRaises(UserError) as error:
            orden.with_user(self.equipo).action_dcasa_no_se_entrego()
        self.assertIn('devolución', str(error.exception))
        self.assertEqual(orden.state, 'sale')

    def test_no_se_entrego_no_anula_lo_que_ya_se_cobro(self):
        orden = self.pedido_confirmado()
        factura = orden._create_invoices()
        factura.action_post()
        with self.assertRaises(UserError):
            orden.with_user(self.equipo).action_dcasa_no_se_entrego()
        self.assertEqual(orden.state, 'sale')

    # --- Cobro, puntos y comisión --------------------------------------------------------------------------------

    def pagar(self, factura):
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids).create({
                'payment_date': fields.Date.context_today(self)})._create_payments()

    def test_el_cobro_registrado_marca_pagado_y_sin_cobro_no_hay_puntos_ni_comision(self):
        parche = parche_de_reglas_de_prueba()
        parche.start()
        self.addCleanup(parche.stop)
        orden = self.pedido_confirmado()
        orden.with_user(self.equipo).action_dcasa_confirmar_contra_entrega()
        self.despachar(self.salida(orden).with_user(self.equipo))
        factura = orden._create_invoices()
        factura.action_post()
        Compra = self.env['dcasa.compra'].sudo()
        Venta = self.env['dcasa.web.venta'].sudo() if 'dcasa.web.venta' in self.env else None
        # Entregado y facturado, pero SIN cobro registrado: ni puntos ni comisión.
        self.assertNotEqual(factura.payment_state, 'paid')
        self.assertFalse(Compra.search([('move_id', '=', factura.id)]), 'sin cobro no hay puntos')
        if Venta is not None:
            self.assertFalse(Venta.search([('move_id', '=', factura.id)]), 'sin cobro no hay comisión web')
        self.assertEqual(orden.dcasa_cobrar_al_entregar, 219.0)
        self.assertEqual(orden.amount_paid, 0.0)
        # La persona registra el cobro: ahora sí está pagado y el programa de puntos lo ve.
        self.pagar(factura)
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        self.assertEqual(orden.dcasa_cobrar_al_entregar, 0.0, 'ya se cobró todo')
        self.assertEqual(orden._dcasa_cobrar_texto(), '')
        compra = Compra.search([('move_id', '=', factura.id)])
        self.assertTrue(compra, 'el cobro registrado sí da puntos')
        self.assertGreater(compra.puntos, 0)

    def test_un_cobro_parcial_deja_el_resto_por_cobrar(self):
        orden = self.pedido_confirmado()
        factura = orden._create_invoices()
        factura.action_post()
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids).create({
                'payment_date': fields.Date.context_today(self), 'amount': 100.0})._create_payments()
        self.assertEqual(orden.dcasa_cobrar_al_entregar, 119.0)
        self.assertEqual(orden._dcasa_cobrar_texto(), 'Cobrar al entregar: ' + monto_como_en_la_tienda(self.env, 119, self.env.company.currency_id))

    # --- El barrido de apartados no lo anula ---------------------------------------------------------------------

    def test_el_barrido_de_apartados_no_lo_anula(self):
        with freeze_time(datetime(2026, 11, 30, 15, 0)):
            orden = self.pedido_confirmado()
            self.assertFalse(orden.dcasa_apartado_vence)
            # Aunque alguien le pusiera la fecha a mano, el barrido ni lo mira.
            orden.dcasa_apartado_vence = fields.Date.to_date('2026-11-01')
        with freeze_time(datetime(2026, 11, 30, 15, 0) + timedelta(days=60)):
            anulados = self.env['sale.order']._dcasa_cron_vencer_apartados()
        self.assertEqual(anulados, 0)
        self.assertEqual(orden.state, 'sale')
        self.assertEqual(self.reservado(), 2.0)
        self.assertFalse(orden.activity_ids.filtered(lambda a: 'Apartado por vencer' in (a.summary or '')))

    def test_el_boton_apartar_no_aplica_a_contra_entrega(self):
        orden = self.pedido_confirmado()
        with self.assertRaises(UserError):
            orden.action_dcasa_apartar()

    # --- La nota de entrega ---------------------------------------------------------------------------------------

    def nota(self, entrega):
        html = self.env['ir.actions.report']._render_qweb_html('stock.report_deliveryslip', entrega.ids)[0]
        return re.sub(r'\s+', ' ', html.decode() if isinstance(html, bytes) else html)

    def test_una_salida_sin_pedido_se_imprime_sin_monto(self):
        tipo = self.env['stock.picking.type'].search([('code', '=', 'outgoing')], limit=1)
        entrega = self.env['stock.picking'].create({
            'picking_type_id': tipo.id, 'location_id': tipo.default_location_src_id.id,
            'location_dest_id': self.env.ref('stock.stock_location_customers').id,
            'move_ids': [Command.create({
                'product_id': self.producto.id, 'product_uom_qty': 1, 'product_uom': self.producto.uom_id.id,
                'location_id': tipo.default_location_src_id.id,
                'location_dest_id': self.env.ref('stock.stock_location_customers').id})]})
        self.assertFalse(entrega.sale_id)
        self.assertNotIn('Cobrar al entregar', self.nota(entrega))

    def test_anular_un_pedido_contra_entrega_cancela_su_pago_pendiente(self):
        orden = self.pedido_confirmado()
        orden._action_cancel()    # por cualquier camino, no solo «No se entregó»
        self.assertEqual(orden.transaction_ids.state, 'cancel')
        self.assertFalse(orden.dcasa_contra_entrega_por_confirmar)

    def test_una_transaccion_pendiente_sin_pasar_por_set_pending_igual_marca_el_pedido(self):
        orden = self.pedido()
        tx = self.transaccion(orden)
        tx.write({'state': 'pending'})     # un camino que se salta ``_set_pending``
        tx._post_process()
        self.assertEqual(orden.state, 'sale')
        self.assertTrue(orden.dcasa_contra_entrega_por_confirmar)
        with self.assertRaises(UserError):
            self.despachar(self.salida(orden))

    # --- Revisión adversarial: M1 (vence si se fija un plazo) -----------------------------------------------------

    def anulados_por_vencer(self, dias_despues):
        with freeze_time(datetime(2026, 11, 30, 15, 0) + timedelta(days=dias_despues)):
            return self.env['sale.order']._dcasa_cron_vencer_contra_entrega()

    def test_sin_plazo_el_contra_entrega_no_vence_nunca(self):
        with freeze_time(datetime(2026, 11, 30, 15, 0)):
            orden = self.pedido_confirmado()
        for valor in (None, '', '0', 'no-es-un-numero'):
            self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_DIAS, valor or False)
            self.assertEqual(self.anulados_por_vencer(400), 0, repr(valor))
        self.assertEqual((orden.state, self.reservado()), ('sale', 2.0))

    def test_con_plazo_el_cron_anula_lo_que_nadie_confirmo_y_libera_las_existencias(self):
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_DIAS, '3')
        with freeze_time(datetime(2026, 11, 30, 15, 0)):
            orden = self.pedido_confirmado()
        self.assertEqual(self.anulados_por_vencer(2), 0, 'todavía está dentro del plazo')
        self.assertEqual(orden.state, 'sale')
        self.assertEqual(self.anulados_por_vencer(4), 1)
        self.assertEqual(orden.state, 'cancel')
        self.assertEqual(self.reservado(), 0.0, 'las existencias quedaron libres')
        self.assertEqual(orden.transaction_ids.state, 'cancel')
        self.assertFalse(orden.dcasa_contra_entrega_por_confirmar)
        self.assertIn('Contra entrega vencida', ' '.join(orden.message_ids.mapped(lambda m: m.body or '')))
        self.assertEqual(self.anulados_por_vencer(5), 0, 'no se anula dos veces')

    def test_el_cron_no_toca_lo_confirmado_ni_lo_cobrado_ni_lo_entregado(self):
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_DIAS, '3')
        with freeze_time(datetime(2026, 11, 30, 15, 0)):
            confirmado = self.pedido_confirmado()
            confirmado.with_user(self.equipo).action_dcasa_confirmar_contra_entrega()
            facturado = self.pedido_confirmado()
            facturado._create_invoices().action_post()
            pasarela = self.pedido_confirmado()
            pasarela.transaction_ids.sudo().write({'state': 'done'})   # el pago ya llegó
            tienda = self.pedido()
            tienda.action_confirm()      # no es contra entrega
        self.assertFalse(tienda.dcasa_contra_entrega)
        self.assertEqual(self.anulados_por_vencer(30), 0)
        for orden in (confirmado, facturado, pasarela, tienda):
            self.assertEqual(orden.state, 'sale', orden.name)

    # --- Revisión adversarial: M2 (las marcas no sobreviven a una transacción cancelada) ----------------------------

    def test_si_la_transaccion_se_cancela_el_pedido_no_queda_marcado_y_se_confirma_como_cualquier_otro(self):
        orden = self.pedido()
        tx = self.transaccion(orden)
        tx._set_pending()
        self.assertTrue(orden.dcasa_contra_entrega, 'mientras la transacción vive, el pedido queda marcado')
        orden.carrier_id = self.retiro          # el cliente cambió a «Retiro en tienda» antes del último paso
        tx._post_process()
        self.assertEqual((tx.state, orden.state), ('cancel', 'draft'))
        self.assertFalse(orden.dcasa_contra_entrega, 'la transacción cancelada ya no deja sus marcas')
        self.assertFalse(orden.dcasa_contra_entrega_por_confirmar)
        orden.action_confirm()                  # lo paga en la tienda y se confirma sin el filtro de contra entrega
        self.assertEqual(orden.state, 'sale')
        self.assertFalse(orden.dcasa_contra_entrega)
        self.despachar(self.salida(orden))      # no hay filtro «por confirmar» que lo detenga
        self.assertEqual(self.salida(orden).state, 'done')

    def test_una_transaccion_con_error_tambien_desmarca(self):
        orden = self.pedido()
        tx = self.transaccion(orden)
        tx._set_pending()
        self.assertTrue(orden.dcasa_contra_entrega)
        tx._set_error('falló')
        self.assertFalse(orden.dcasa_contra_entrega)

    def test_si_queda_otra_transaccion_contra_entrega_viva_la_marca_se_queda(self):
        orden = self.pedido()
        una, otra = self.transaccion(orden), self.transaccion(orden)
        una._set_pending()
        otra._set_pending()
        una._set_canceled()
        self.assertTrue(orden.dcasa_contra_entrega)
        otra._set_canceled()
        self.assertFalse(orden.dcasa_contra_entrega)

    def test_confirmar_por_otra_via_un_pedido_marcado_que_ya_no_aplica_quita_las_marcas(self):
        orden = self.pedido()
        tx = self.transaccion(orden)
        tx._set_pending()
        orden.carrier_id = self.retiro          # la transacción sigue pendiente: nadie la canceló todavía
        self.assertTrue(orden.dcasa_contra_entrega)
        orden.action_confirm()                  # «Pago en la tienda» (otro proveedor) confirma el pedido
        self.assertEqual(orden.state, 'sale')
        self.assertFalse(orden.dcasa_contra_entrega)
        self.assertFalse(orden.dcasa_contra_entrega_por_confirmar)
        self.assertEqual(tx.state, 'cancel')

    def test_la_nota_de_entrega_trae_el_monto_solo_si_es_contra_entrega(self):
        contra = self.pedido_confirmado()
        normal = self.pedido()
        normal.action_confirm()
        html = self.nota(self.salida(contra))
        self.assertIn('Cobrar al entregar: ' + monto_como_en_la_tienda(self.env, 219, self.env.company.currency_id).replace('\xa0', ' '),
                      html.replace('\xa0', ' '))
        self.assertNotIn('Cobrar al entregar', self.nota(self.salida(normal)))
        # Ni el costo ni precios de lista en la nota.
        for prohibido in ('37.77', '37,77'):
            self.assertNotIn(prohibido, html, 'el costo nunca sale en la nota')
        # Ya cobrado todo: no hay nada que cobrar al entregar.
        factura = contra._create_invoices()
        factura.action_post()
        self.pagar(factura)
        self.assertNotIn('Cobrar al entregar', self.nota(self.salida(contra)))


@tagged('post_install', '-at_install')
class TestContraEntregaPorLaTienda(ContraEntregaComun, HttpCase):
    """Las rutas de pago de la tienda con un visitante que manda la petición a mano."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar()

    def pagar_por_la_ruta(self, orden, **extra):
        self.env.flush_all()
        datos = {
            'access_token': orden.sudo()._portal_ensure_token(), 'provider_id': self.proveedor.id,
            'payment_method_id': self.proveedor.payment_method_ids.id, 'token_id': None, 'amount': orden.amount_total,
            'flow': 'direct', 'tokenization_requested': False, 'landing_route': '/shop/payment/validate', **extra}
        with mute_logger('odoo.http'):
            return self.make_jsonrpc_request(f'/shop/payment/transaction/{orden.id}', datos)

    def test_un_visitante_no_puede_forzar_el_pago_contra_entrega_con_retiro(self):
        orden = self.pedido(carrier=self.retiro)
        with self.assertRaises(JsonRpcException):
            self.pagar_por_la_ruta(orden)
        self.assertFalse(orden.transaction_ids)
        self.assertEqual(orden.state, 'draft')

    def test_un_visitante_no_puede_pagar_contra_entrega_un_monto_distinto(self):
        orden = self.pedido()
        with self.assertRaises(JsonRpcException):
            self.pagar_por_la_ruta(orden, amount=-10.0)
        with self.assertRaises(JsonRpcException):
            self.pagar_por_la_ruta(orden, amount=orden.amount_total + 50)
        self.assertFalse(orden.transaction_ids)

    def test_el_visitante_con_entrega_a_domicilio_si_puede_y_no_queda_pagado(self):
        orden = self.pedido()
        self.pagar_por_la_ruta(orden)
        tx = orden.transaction_ids
        self.assertEqual(len(tx), 1)
        self.assertEqual(tx.state, 'draft')
        tx._set_pending()
        tx._post_process()
        # El estado que ve el cliente (``/payment/status``) nunca dice pagado.
        respuesta = self.make_jsonrpc_request('/payment/status/poll', {})
        self.assertNotEqual((respuesta or {}).get('state'), 'done')
        self.assertEqual(tx.state, 'pending')
        self.assertEqual(orden.amount_paid, 0.0)
        self.assertTrue(orden.dcasa_contra_entrega_por_confirmar)
