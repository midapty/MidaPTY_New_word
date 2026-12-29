"""Quién lo lleva, el abono y el saldo, el viaje a la ciudad y el pago al motorizado (propuesta del 2026-12-23).

Las tarifas, los pagos y la empresa de aquí son DE PRUEBA; los tramos del abono son los aprobados (dcasa_abono_precio).
"""
from datetime import timedelta

from odoo import Command, fields
from odoo.addons.dcasa_abono_precio.tests.test_pasarelas import PasarelasComun
from odoo.addons.dcasa_pago_tilopay.tests.common import SimuladorTilopay
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

EMPRESA = 'Mensajería Zeta'
TRAMOS = [(40, 45), (80, 40), (0, 35)]


class PropuestaDatos(PasarelasComun):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.provincias = {p.name: p for p in cls.env['website']._dcasa_zonas_provincias()}
        cls.website.write({'dcasa_zonas_activo': True, 'dcasa_zonas_empresa': EMPRESA, 'dcasa_zonas_viaje_minimo': 2,
                           'dcasa_zonas_pago_intento': 1})
        metodos = cls.env['delivery.carrier'].search([('dcasa_zona_mensajeria', '=', True)])
        cls.agencia = metodos.filtered('dcasa_zona_agencia')
        cls.mensajeria = metodos - cls.agencia
        Cargar = cls.env['dcasa.envio.zona.cargar']
        Cargar.create({'servicio': 'propio', 'texto': (
            'Colón; 8; pago 3\nPanamá; 8; por viaje; pago 5,50\nChiriquí; sin cobertura')}).action_cargar()
        Cargar.create({'servicio': 'mensajeria', 'texto': (
            'Panamá; Ciudad de Prueba; 6\nChiriquí; David; 9.44\nChiriquí; Tolé; sin cobertura')}).action_cargar()
        cls.producto.write({'list_price': 95, 'taxes_id': [Command.clear()], 'dcasa_envio_parte': 8})
        cls.env['dcasa.abono.reglas']._guardar_desde_pantalla(True, [], 'aprobados', modo='total', tramos=TRAMOS,
                                                              piso=34)
        cls.gerencia = new_test_user(cls.env, login='ger_viaje', groups=(
            'base.group_user,dcasa_base.group_gerencia,sales_team.group_sale_manager,stock.group_stock_user'))
        cls.chofer = cls.env['dcasa.chofer'].create({'name': 'Motorizado Zeta', 'celular': '+507 6000-7777'})
        if cls.chofer.estado != 'activo':
            cls.chofer.sudo().write({'estado': 'activo'})

    def web(self, provincia, lugar='Ciudad de Prueba', metodo=None, cantidad=1):
        numero = self.env['res.partner'].search_count([('email', 'like', 'cliente.zona')])
        cliente = self.cliente.copy({'name': f'Cliente de {provincia}', 'phone': False,
                                     'email': f'cliente.zona{numero}@example.com',
                                     'state_id': self.provincias[provincia].id, 'city': lugar})
        self.con_ubicacion(cliente)
        orden = self.env['sale.order'].create({
            'partner_id': cliente.id, 'website_id': self.website.id,
            'order_line': [Command.create({'product_id': self.producto.id, 'product_uom_qty': cantidad})]})
        if metodo:
            orden._set_delivery_method(metodo)
        return orden

    def con_abono(self, *lugar, metodo):
        orden = self.web(*lugar, metodo=metodo)
        orden._dcasa_abono_elegir('abono', acepta=True)
        self.pagar_con_tilopay(orden, orden.dcasa_abono_monto)
        self.assertTrue(orden.dcasa_abono_recibido_el)
        return orden


@tagged('post_install', '-at_install')
class TestQuienLoLleva(PropuestaDatos, TransactionCase):

    def test_cada_lugar_con_quien_le_toca_y_siempre_al_mismo_precio(self):
        propios = self.domicilio | self.mensajeria | self.agencia
        for provincia, lugar, llegan in (
                ('Colón', 'Ciudad de Prueba', self.domicilio),
                ('Panamá', 'Ciudad de Prueba', self.domicilio | self.mensajeria),
                ('Chiriquí', 'David', self.mensajeria),
                ('Chiriquí', 'Tolé', self.env['delivery.carrier'])):
            with self.subTest(provincia=provincia, lugar=lugar):
                orden = self.web(provincia, lugar)
                metodos = orden._get_delivery_methods() & propios
                self.assertEqual(metodos, llegan)
                self.assertEqual(orden._dcasa_zona_nadie_llega(orden._get_delivery_methods()), not llegan)
                for metodo in metodos:
                    self.assertEqual(orden._dcasa_zona_precio(metodo)['paga'], 0, 'el cliente nunca paga diferencia')

    def test_apartado_la_diferencia_la_pone_la_tienda_aunque_no_quede_margen(self):
        self.producto.standard_price = 94
        orden = self.web('Chiriquí', 'David', metodo=self.mensajeria)
        self.assertEqual(orden.amount_total, 95)
        # Sin envío en el precio no hay de dónde: paga la tarifa.
        self.producto.dcasa_envio_parte = 0
        self.assertEqual(self.web('Chiriquí', 'David')._dcasa_zona_precio(self.mensajeria)['paga'], 9.44)

    def test_con_itbms_el_total_es_el_producto_mas_el_7_y_el_envio_no_suma(self):
        """$42.50 se paga a $45.48 en todas partes, aunque el envío también lleve el impuesto."""
        itbms = self.env['account.tax'].create({
            'name': 'ITBMS de prueba', 'amount': 7, 'amount_type': 'percent', 'type_tax_use': 'sale'})
        self.producto.write({'list_price': 42.5, 'taxes_id': itbms})
        (self.domicilio | self.mensajeria).product_id.taxes_id = itbms
        self.env['dcasa.envio.zona.cargar'].create({'servicio': 'mensajeria', 'texto': (
            'Bocas del Toro; Changuinola; 9.44; 2 días')}).action_cargar()
        for lugar, metodo in ((('Colón',), self.domicilio), (('Panamá',), self.domicilio),
                              (('Panamá',), self.mensajeria), (('Chiriquí', 'David'), self.mensajeria),
                              (('Bocas del Toro', 'Changuinola'), self.mensajeria)):
            with self.subTest(lugar=lugar, metodo=metodo.name):
                orden = self.web(*lugar, metodo=metodo)
                self.assertEqual(orden.order_line.filtered('is_delivery').price_total, 0)
                self.assertAlmostEqual(orden.amount_total, 45.48)

    def test_donde_llegan_los_dos_queda_marcado_el_motorizado(self):
        orden = self.web('Panamá')
        metodos = orden._get_delivery_methods()
        self.assertEqual(orden._get_preferred_delivery_method(metodos), self.domicilio)
        propio = orden._dcasa_zona_textos(self.domicilio, metodos)
        otro = orden._dcasa_zona_textos(self.mensajeria, metodos)
        self.assertTrue(propio['preferido'])
        self.assertFalse(otro['preferido'] or otro['recomendado'] or propio['recomendado'])
        self.assertIn('Si en 1 día no se juntan, puede ir por Mensajería Zeta', propio['viaje'])
        self.assertFalse(otro['viaje'])
        # Lo que escogió el cliente se respeta.
        orden._set_delivery_method(self.mensajeria)
        self.assertEqual(orden._get_preferred_delivery_method(metodos), self.mensajeria)
        lejos = self.web('Chiriquí', 'David')
        self.assertEqual(lejos._get_preferred_delivery_method(lejos._get_delivery_methods()), self.mensajeria)
        self.assertEqual(orden._dcasa_entrega_opcion(), 'mensajeria', 'no es retiro en la tienda')
        self.assertFalse(self.web('Colón')._dcasa_zona_textos(self.domicilio, metodos)['viaje'])


@tagged('post_install', '-at_install')
class TestAbonoYSaldo(PropuestaDatos, TransactionCase):

    def test_con_motorizado_el_saldo_se_cobra_al_recibir(self):
        orden = self.con_abono('Colón', metodo=self.domicilio)
        self.assertEqual((orden.dcasa_abono_monto, orden._dcasa_por_cobrar()), (34, 61))
        self.assertTrue(orden.dcasa_contra_entrega and orden.dcasa_contra_entrega_por_confirmar)
        self.assertEqual(orden._dcasa_abono_estado()['texto'], 'Hoy $34.00, al recibir $61.00')
        self.assertFalse(orden._dcasa_abono_saldo_por_pagar_en_linea())

    def test_con_mensajeria_no_sale_hasta_que_pague_el_saldo(self):
        orden = self.con_abono('Chiriquí', 'David', metodo=self.mensajeria)
        entrega = self.salida(orden)
        self.assertEqual(orden.state, 'sale')
        self.assertFalse(orden.dcasa_contra_entrega, 'nadie se lo cobra en la puerta')
        self.assertEqual(orden._dcasa_abono_estado()['texto'], 'Hoy $34.00, antes de enviarlo $61.00')
        self.assertEqual(orden._dcasa_abono_saldo_por_pagar_en_linea(), 61)
        self.assertIn('payment_amount=61.00', orden._dcasa_abono_enlace_saldo())
        with self.assertRaisesRegex(UserError, r'falta cobrar \$61'):
            entrega.with_user(self.gerencia).action_dcasa_aprobar_guia()
        with self.assertRaisesRegex(UserError, 'falta cobrar'):
            self.despachar(entrega)
        self.pagar_con_tilopay(orden, 61)
        self.assertEqual((orden._dcasa_por_cobrar(), orden._dcasa_abono_saldo_por_pagar_en_linea()), (0, 0))
        with self.assertRaisesRegex(UserError, 'Gerencia no la ha aprobado'):
            self.despachar(entrega)
        entrega.with_user(self.gerencia).action_dcasa_aprobar_guia()
        self.despachar(entrega)
        self.assertEqual(entrega.state, 'done')

    def test_con_mensajeria_el_descuento_es_de_quien_paga_todo_y_el_saldo_va_sin_el(self):
        self.env['ir.config_parameter'].set_param('dcasa_abono_precio.exigido', 'True')
        ajuste = self.env['dcasa.impulso'].search([('website_id', '=', self.website.id)]) \
            or self.env['dcasa.impulso'].create({'website_id': self.website.id})
        ajuste.write({'activo': True, 'usar_pago_adelantado': True, 'pago_adelantado_pct': 5})
        for pagar in (self.pagar_con_yappy, self.pagar_con_tilopay):
            with self.subTest(pasarela=pagar.__name__):
                completa = self.web('Chiriquí', 'David', metodo=self.mensajeria)
                completa._cierre_preparar_pago()
                self.assertEqual(completa.amount_total, 90.25)
                self.assertEqual(completa._dcasa_abono_estado()['texto'], 'Hoy $34.00, antes de enviarlo $61.00')
                pagar(completa, 90.25)
                self.assertEqual((completa.state, completa._dcasa_por_cobrar()), ('sale', 0))
                orden = self.web('Chiriquí', 'David', metodo=self.mensajeria)
                orden._cierre_preparar_pago()
                orden._dcasa_abono_elegir('abono', acepta=True)
                pagar(orden, 34)
                self.assertEqual((orden.amount_total, orden._dcasa_abono_saldo_por_pagar_en_linea()), (95, 61))
                pagar(orden, 61)
                self.assertEqual((orden.amount_total, orden._dcasa_por_cobrar()), (95, 0))

    def facturar(self, orden, cobra=0.0):
        factura = orden._create_invoices(final=True)
        factura.action_post()
        if cobra:
            self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=factura.ids).create({'amount': cobra})._create_payments()
        return factura

    def test_el_saldo_se_paga_con_cualquiera_de_las_dos_pasarelas_y_con_la_factura_hecha(self):
        for pagar in (self.pagar_con_yappy, self.pagar_con_tilopay):
            for facturada in (False, True):
                with self.subTest(pasarela=pagar.__name__, facturada=facturada):
                    orden = self.con_abono('Chiriquí', 'David', metodo=self.mensajeria)
                    factura = self.facturar(orden) if facturada else self.env['account.move']
                    if facturada:
                        self.assertEqual((factura.payment_state, factura.amount_residual), ('partial', 61))
                    self.assertEqual(orden._dcasa_abono_saldo_por_pagar_en_linea(), 61)
                    tx = pagar(orden, 61)
                    self.assertEqual((tx.state, orden._dcasa_por_cobrar()), ('done', 0))
                    self.assertIn(factura.payment_state, (False, 'paid', 'in_payment'))
                    with self.assertRaises(ValidationError):
                        pagar(orden, 61)

    def test_el_dia_de_la_conexion_se_cobra_todo_con_cualquiera_de_las_dos_y_con_itbms(self):
        """Con el 7 %: el pago completo, el abono y el saldo, por quien lo lleve. La venta queda en lo que debe."""
        itbms = self.env['account.tax'].create({
            'name': 'ITBMS de prueba', 'amount': 7, 'amount_type': 'percent', 'type_tax_use': 'sale'})
        self.producto.taxes_id = itbms
        for pagar in (self.pagar_con_yappy, self.pagar_con_tilopay):
            for lugar, metodo in ((('Colón',), self.domicilio), (('Chiriquí', 'David'), self.mensajeria)):
                with self.subTest(pasarela=pagar.__name__, lugar=lugar):
                    completa = self.web(*lugar, metodo=metodo)
                    self.assertAlmostEqual(completa.amount_total, 101.65)
                    self.assertEqual(pagar(completa, completa.amount_total).state, 'done')
                    self.assertEqual((completa.state, completa._dcasa_por_cobrar()), ('sale', 0))
                    orden = self.web(*lugar, metodo=metodo)
                    orden._dcasa_abono_elegir('abono', acepta=True)
                    self.assertGreater(orden.dcasa_abono_monto, orden.amount_total * 0.34)
                    pagar(orden, orden.dcasa_abono_monto)
                    self.assertTrue(orden.dcasa_abono_recibido_el)
                    saldo = orden.amount_total - orden.dcasa_abono_monto
                    self.assertAlmostEqual(orden._dcasa_por_cobrar(), saldo)
                    if metodo == self.mensajeria:
                        self.assertAlmostEqual(orden._dcasa_abono_saldo_por_pagar_en_linea(), saldo)
                        pagar(orden, orden._dcasa_abono_saldo_por_pagar_en_linea())
                        self.assertEqual(orden._dcasa_por_cobrar(), 0)

    def test_si_cambio_la_direccion_con_el_pago_abierto_se_avisa_y_la_venta_entra(self):
        for cambia in (True, False):
            orden = self.web('Chiriquí', 'David', metodo=self.mensajeria)
            tx = self.tx_tilopay(orden, orden.amount_total)
            if cambia:
                orden.partner_shipping_id.city = 'Tolé'
            tx._set_done()
            tx._post_process()
            self.assertEqual(orden.state, 'sale')
            avisos = orden.activity_ids.filtered(lambda a: 'no corresponde a su dirección' in (a.summary or ''))
            self.assertEqual(len(avisos), int(cambia))

    def test_la_factura_en_borrador_toma_los_dos_pagos_al_publicarse(self):
        orden = self.con_abono('Chiriquí', 'David', metodo=self.mensajeria)
        factura = orden._create_invoices(final=True)
        self.pagar_con_tilopay(orden, 61)
        self.assertEqual(factura.state, 'draft')
        factura.action_post()
        self.assertEqual(factura.amount_residual, 0)

    def test_si_el_chofer_ya_cobro_y_tilopay_tambien_se_avisa(self):
        orden = self.con_abono('Colón', metodo=self.domicilio)
        orden.action_dcasa_confirmar_contra_entrega()
        self.salida(orden).dcasa_transportista_id = self.env['dcasa.transportista'].create({'name': 'Chofer Zeta'})
        tx = self.tx_tilopay(orden, 61)
        with SimuladorTilopay() as t:
            tx._get_processing_values()
            self.env['dcasa.efectivo.movimiento'].sudo()._registrar(self.salida(orden), 'cobrado', 61, 'Prueba')
            t.aprobar(tx.dcasa_tilopay_orden, 61)
            tx._dcasa_tilopay_confirmar('retorno')
        self.assertTrue(orden.activity_ids.filtered(lambda a: 'ya tenía un pago' in (a.summary or '')))

    def test_lo_que_ya_cobro_caja_no_se_cobra_otra_vez_con_el_enlace_viejo(self):
        for pagar in (self.pagar_con_yappy, self.pagar_con_tilopay):
            orden = self.con_abono('Chiriquí', 'David', metodo=self.mensajeria)
            self.facturar(orden, cobra=61)
            self.assertEqual(orden._dcasa_abono_saldo_por_pagar_en_linea(), 0)
            with self.assertRaisesRegex(ValidationError, 'ya tiene un pago registrado'):
                pagar(orden, 61)

    def test_el_chofer_cobra_el_saldo_una_sola_vez(self):
        orden = self.con_abono('Colón', metodo=self.domicilio)
        orden.action_dcasa_confirmar_contra_entrega()
        salida = self.salida(orden)
        viaje = self.env['dcasa.chofer.entrega']._crear_de(salida)
        viaje._tomar(self.chofer)
        Libro = self.env['dcasa.efectivo.movimiento']
        if not hasattr(Libro, '_anotar_del_chofer'):
            self.skipTest('Lo anota el chofer desde su enlace: módulo dcasa_choferes_auto.')
        self.assertEqual(orden._dcasa_debia_en_efectivo(), 61)
        self.assertEqual(Libro._anotar_del_chofer(salida, self.chofer), 61)
        self.assertEqual((orden._dcasa_debia_en_efectivo(), salida.dcasa_efectivo_diferencia), (61, 0))
        self.assertEqual(Libro._anotar_del_chofer(salida, self.chofer), 0, 'el segundo toque no anota el abono')
        with self.assertRaisesRegex(ValidationError, 'ya tiene un pago registrado'):
            self.pagar_con_yappy(orden, 61)
        # Caja registra ese efectivo en la factura: sigue siendo el mismo dinero.
        self.facturar(orden, cobra=61)
        self.assertEqual((orden._dcasa_debia_en_efectivo(), Libro._anotar_del_chofer(salida, self.chofer)), (61, 0))

    def test_si_cambia_quien_lo_lleva_el_saldo_nunca_se_queda_sin_cobrar(self):
        orden = self.con_abono('Panamá', metodo=self.mensajeria)
        self.assertFalse(orden.dcasa_contra_entrega)
        orden.set_delivery_line(self.domicilio, 0)
        self.assertTrue(orden.dcasa_contra_entrega and orden.dcasa_contra_entrega_por_confirmar)
        self.assertEqual((orden.dcasa_cobrar_al_entregar, orden._dcasa_abono_saldo_por_pagar_en_linea()), (61, 0))
        orden.carrier_id = self.mensajeria
        self.assertFalse(orden.dcasa_contra_entrega or orden.dcasa_contra_entrega_por_confirmar)
        self.assertEqual(orden._dcasa_abono_saldo_por_pagar_en_linea(), 61)
        # Encender el recaudo después no deja el saldo sin botón: nadie quedó encargado de cobrarlo en la puerta.
        self.website.dcasa_zonas_recaudo = True
        self.assertEqual(orden._dcasa_abono_saldo_por_pagar_en_linea(), 61)

    def test_con_abono_confirmado_se_puede_mandar_al_chofer(self):
        orden = self.con_abono('Colón', metodo=self.domicilio)
        Entrega = self.env['dcasa.chofer.entrega']
        salida = self.salida(orden)
        self.assertTrue(Entrega._falta_de_la_salida(salida, 'envio', 'abono', None))
        orden.action_dcasa_confirmar_contra_entrega()
        self.assertFalse(Entrega._falta_de_la_salida(salida, 'envio', 'abono', None))

    def test_con_mensajeria_el_saldo_no_tiene_el_tope_de_contra_entrega(self):
        self.env['ir.config_parameter'].sudo().set_param('website_dcasa.contra_entrega_tope', '10')
        self.assertEqual(self.web('Chiriquí', 'David', metodo=self.mensajeria)._dcasa_abono_motivo_no(), '')
        self.assertTrue(self.web('Colón', metodo=self.domicilio)._dcasa_abono_motivo_no())

    def test_cambiar_de_metodo_cambia_cuando_se_paga_el_saldo(self):
        orden = self.web('Panamá', metodo=self.domicilio)
        orden._dcasa_abono_elegir('abono', acepta=True)
        orden._set_delivery_method(self.mensajeria)
        self.assertFalse(orden._dcasa_abono_vigente())
        orden._dcasa_abono_refrescar()
        self.assertTrue(orden._dcasa_abono_vigente())
        self.assertIn('antes de enviarlo', orden._dcasa_abono_estado()['texto'])

    def test_anular_con_abono_no_devuelve_solo_y_dice_lo_decidido(self):
        orden = self.con_abono('Colón', metodo=self.domicilio)
        orden._action_cancel()
        self.assertIn('Todavía no está decidido', orden.message_ids[0].body + orden.message_ids[1].body)
        self.assertEqual(orden.transaction_ids.filtered(lambda t: t.state == 'done').amount, 34)
        self.env['ir.config_parameter'].sudo().set_param('dcasa_abono_precio.si_no_recibe', 'caso')
        otra = self.con_abono('Colón', metodo=self.domicilio)
        otra._action_cancel()
        self.assertIn('Gerencia decide cada caso', ''.join(otra.message_ids.mapped('body')))


@tagged('post_install', '-at_install')
class TestViaje(PropuestaDatos, TransactionCase):

    def pagado(self, provincia='Panamá'):
        orden = self.web(provincia, metodo=self.domicilio)
        self.pagar_con_tilopay(orden, orden.amount_total)
        self.assertEqual(orden.state, 'sale')
        return orden

    def pantalla(self):
        return self.env['dcasa.envio.viaje'].with_user(self.gerencia).create({})

    def avisos(self, ordenes):
        return ordenes.activity_ids.filtered(lambda a: 'viaje' in (a.summary or ''))

    def test_solo_los_lugares_por_viaje_esperan_y_se_cuentan(self):
        self.assertFalse(self.pagado('Colón').dcasa_viaje)
        una = self.pagado()
        self.assertTrue(una.dcasa_viaje and una.dcasa_viaje_desde)
        sin_confirmar = self.con_abono('Panamá', metodo=self.domicilio)
        pantalla = self.pantalla()
        self.assertEqual(pantalla.linea_ids.order_id, una | sin_confirmar)
        self.assertIn('Hay 1 de 2', pantalla.resumen)
        # Con el abono confirmado por una persona, también cuenta.
        sin_confirmar.action_dcasa_confirmar_contra_entrega()
        self.assertIn('Hay 2 paquetes listos', self.pantalla().resumen)

    def test_avisa_una_sola_vez(self):
        una = self.pagado()
        cron = self.env['sale.order']._dcasa_cron_viaje
        cron()
        self.assertFalse(self.avisos(una))
        una.dcasa_viaje_desde = fields.Datetime.now() - timedelta(hours=25)
        cron()
        cron()
        self.assertEqual(len(self.avisos(una)), 1)
        self.assertEqual((una.dcasa_viaje_aviso, una.carrier_id), ('vencido', self.domicilio), 'nada cambia solo')
        otra = self.pagado()
        cron()
        cron()
        self.assertEqual(len(self.avisos(una | otra)), 2)
        self.assertEqual((una | otra).mapped('dcasa_viaje_junto'), [True, True])
        self.assertEqual(una.dcasa_viaje_aviso, 'vencido')
        # Baja la cuenta y se vuelve a juntar: se avisa otra vez, y lo vencido no se repite.
        otra.with_user(self.gerencia)._dcasa_pasar_a_mensajeria()
        cron()
        self.assertEqual(len(self.avisos(una | otra)), 2)
        self.pagado()
        cron()
        self.assertEqual(len(self.avisos(self.env['sale.order'].search([('dcasa_viaje', '=', True)]))), 3)

    def test_pasar_a_la_mensajeria(self):
        orden = self.pagado()
        total = orden.amount_total
        viaje = self.env['dcasa.chofer.entrega']._crear_de(self.salida(orden))
        vendedora = new_test_user(self.env, login='vend_viaje', groups='base.group_user,sales_team.group_sale_manager')
        with self.assertRaises(AccessError):
            orden.with_user(vendedora)._dcasa_pasar_a_mensajeria()
        self.pantalla().linea_ids.action_pasar()
        self.assertEqual((orden.carrier_id, self.salida(orden).carrier_id), (self.mensajeria, self.mensajeria))
        self.assertEqual((orden.amount_total, orden.dcasa_viaje, viaje.estado), (total, False, 'cancelada'))
        self.assertFalse(self.salida(orden).dcasa_guia_aprobada_el, 'todavía la aprueba Gerencia')
        self.salida(orden).with_user(self.gerencia).action_dcasa_aprobar_guia()
        with self.assertRaisesRegex(UserError, 'No es un pedido confirmado del reparto propio'):
            orden.with_user(self.gerencia)._dcasa_pasar_a_mensajeria()

    def test_con_saldo_no_pasa_hasta_pagarlo(self):
        orden = self.con_abono('Panamá', metodo=self.domicilio)
        with self.assertRaisesRegex(UserError, r'Primero el cliente paga lo que falta: \$61'):
            orden.with_user(self.gerencia)._dcasa_pasar_a_mensajeria()
        self.pagar_con_tilopay(orden, 61)
        orden.with_user(self.gerencia)._dcasa_pasar_a_mensajeria()
        self.assertFalse(orden.dcasa_contra_entrega or orden.dcasa_contra_entrega_por_confirmar)
        self.salida(orden).with_user(self.gerencia).action_dcasa_aprobar_guia()
        self.assertEqual(self.despachar(self.salida(orden)), True)

    def test_lo_que_ya_tiene_un_chofer_no_pasa(self):
        orden = self.pagado()
        self.env['dcasa.chofer.entrega']._crear_de(self.salida(orden))._tomar(self.chofer)
        self.assertFalse(self.pantalla().linea_ids)
        with self.assertRaisesRegex(UserError, 'ya lo tiene alguien'):
            orden.with_user(self.gerencia)._dcasa_pasar_a_mensajeria()


@tagged('post_install', '-at_install')
class TestMotorizado(PropuestaDatos, TransactionCase):

    def viaje(self, provincia='Panamá', cantidad=1):
        orden = self.web(provincia, metodo=self.domicilio, cantidad=cantidad)
        self.pagar_con_tilopay(orden, orden.amount_total)
        viaje = self.env['dcasa.chofer.entrega']._crear_de(self.salida(orden))
        viaje._tomar(self.chofer)
        return viaje

    def libro(self, viaje):
        return self.env['dcasa.envio.motorizado'].search([('entrega_id', '=', viaje.id)], order='id')

    def test_por_paquete_y_no_por_unidad_segun_el_lugar(self):
        for provincia, monto in (('Panamá', 5.5), ('Colón', 3)):
            viaje = self.viaje(provincia, cantidad=3)
            self.assertFalse(self.libro(viaje))
            viaje._marcar(self.chofer, 'entregada')
            self.assertEqual(self.libro(viaje).mapped(lambda r: (r.tipo, r.monto, r.chofer_id)),
                             [('entregado', monto, self.chofer)])
        self.env['dcasa.envio.zona.tarifa'].search([('servicio', '=', 'propio')]).pago = 99
        self.assertEqual(self.libro(viaje).monto, 3, 'lo ya hecho no cambia')

    def test_si_fue_y_no_pudo_entregar_y_al_deshacer(self):
        viaje = self.viaje()
        viaje._marcar(self.chofer, 'no_estuvo', nota='No contestaron')
        viaje._reofrecer()
        viaje._tomar(self.chofer)
        viaje._marcar(self.chofer, 'entregada')
        self.assertEqual(self.libro(viaje).mapped('monto'), [1, 5.5])
        viaje._deshacer_entregado('en_camino', 'Se marcó por error')
        self.assertEqual(self.libro(viaje).mapped('monto'), [1, 5.5, -5.5])
        viaje._marcar(self.chofer, 'entregada')
        self.assertEqual(sum(self.libro(viaje).mapped('monto')), 6.5)

    def test_no_estuvo_corregido_a_entregada_no_paga_las_dos(self):
        viaje = self.viaje()
        viaje._marcar(self.chofer, 'no_estuvo', nota='No contestaron')
        self.despachar(viaje.picking_id)
        viaje._marcar_a_mano('Sí se entregó', usuario=self.gerencia)
        self.assertEqual(self.libro(viaje).mapped('monto'), [1, -1, 5.5])

    def test_marcar_pagado_y_que_nadie_edite_el_libro(self):
        viaje = self.viaje()
        viaje._marcar(self.chofer, 'entregada')
        renglon = self.libro(viaje)
        for accion in (lambda: renglon.write({'monto': 9}), renglon.unlink,
                       lambda: renglon.create({'entrega_id': viaje.id, 'chofer_id': self.chofer.id,
                                               'tipo': 'intento', 'monto': 1})):
            with self.assertRaises(UserError):
                accion()
        with self.assertRaises(AccessError):
            renglon.with_user(self.equipo).action_marcar_pagado()
        renglon.with_user(self.gerencia).action_marcar_pagado()
        self.assertEqual(renglon.pagado_por, self.gerencia)
        with self.assertRaisesRegex(UserError, 'Ya estaba pagado'):
            renglon.with_user(self.gerencia).action_marcar_pagado()
        viaje._deshacer_entregado('en_camino', 'Se marcó por error')
        with self.assertRaisesRegex(UserError, 'menos de cero'):
            (self.libro(viaje) - renglon).with_user(self.gerencia).action_marcar_pagado()

    def test_sin_montos_o_apagado_no_se_lleva_la_cuenta(self):
        self.env['dcasa.envio.zona.tarifa'].search([]).pago = 0
        viaje = self.viaje()
        viaje._marcar(self.chofer, 'entregada')
        self.assertFalse(self.libro(viaje))


@tagged('post_install', '-at_install')
class TestSaldoEnLaTienda(PropuestaDatos, HttpCase):

    def test_la_pagina_del_pedido_deja_pagar_lo_que_falta(self):
        orden = self.con_abono('Chiriquí', 'David', metodo=self.mensajeria)
        self.env.flush_all()
        html = self.url_open(orden.get_portal_url()).text
        self.assertIn('Tu pedido sale cuando pagues lo que falta', html)
        self.assertIn('Pagar lo que falta', html)
        html = self.url_open(orden._dcasa_abono_enlace_saldo()).text
        self.assertIn('data-amount="61.0"', html)
        self.pagar_con_tilopay(orden, 61)
        self.env.flush_all()
        self.assertNotIn('o_dcasa_abono_saldo', self.url_open(orden.get_portal_url()).text)
