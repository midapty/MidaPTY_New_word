"""El cierre de venta: envío gratis desde un monto, premio por pagar antes, producto extra y carrito al lado."""
import re

from lxml.html import fromstring as html_fromstring

from odoo import Command
from odoo.addons.dcasa_base import itbms_de_venta
from odoo.addons.website_dcasa.models.envio_gratis import NOMBRE_DEL_ENVIO_GRATIS
from odoo.addons.website_dcasa.tests.test_contra_entrega import ContraEntregaComun
from odoo.addons.website_dcasa.tests.test_plazo_entrega import PlazoEnLaTienda
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged


class CierreComun(ContraEntregaComun):

    @classmethod
    def preparar(cls):
        super().preparar()
        cls.proveedor.write({'state': 'enabled', 'is_published': True})
        cls.transferencia = cls.env.ref('payment.payment_provider_transfer')
        cls.transferencia.write({'state': 'enabled', 'is_published': True})
        cls.ajuste = cls.env['dcasa.impulso'].search([('website_id', '=', cls.website.id)]) \
            or cls.env['dcasa.impulso'].create({'website_id': cls.website.id})

    def encender(self, **valores):
        self.ajuste.write({'activo': True, **valores})

    def entrega(self, orden):
        return orden.order_line.filtered('is_delivery')

    def cantidad(self, orden, cantidad):
        orden._cart_update_line_quantity(orden.website_order_line[0].id, cantidad)
        orden._verify_cart_after_update()


@tagged('post_install', '-at_install')
class TestCierreApagado(CierreComun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar()

    def test_nace_apagado_y_sin_cifras(self):
        nuevo = self.env['dcasa.impulso'].create({'website_id': self.env['website'].create({'name': 'Otro'}).id})
        for campo in ('usar_carrito_lateral', 'usar_extra_pago', 'usar_pago_adelantado', 'pago_adelantado_pct'):
            self.assertFalse(nuevo[campo], campo)

    def test_apagado_el_pedido_no_cambia(self):
        self.encender(activo=False, usar_pago_adelantado=True, pago_adelantado_pct=5, usar_envio_gratis=True,
                      envio_gratis_desde=10, usar_extra_pago=True)
        orden = self.pedido()
        total = orden.amount_total
        orden._cierre_preparar_pago()
        self.assertEqual(orden.amount_total, total)
        orden._verify_cart_after_update()
        self.assertFalse(orden.dcasa_forma_pago)
        self.assertFalse(orden._cierre_pago_estado())
        self.assertFalse(orden._cierre_extra_ofrecido())
        self.assertFalse(self.entrega(orden).dcasa_envio_gratis)

    def test_el_porcentaje_tiene_limites(self):
        for malo in (-1, 51):
            with self.assertRaises(ValidationError):
                self.ajuste.pago_adelantado_pct = malo


@tagged('post_install', '-at_install')
class TestEnvioGratisDesde(CierreComun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar()
        cls.ajuste.write({'activo': True, 'usar_envio_gratis': True, 'envio_gratis_desde': 150})

    def test_al_pasar_el_monto_el_envio_es_gratis_y_al_bajar_deja_de_serlo(self):
        orden = self.pedido(cantidad=1)
        orden._verify_cart_after_update()
        self.assertTrue(self.domicilio._dcasa_sale_por_cotizar(orden))
        self.cantidad(orden, 2)
        self.assertEqual(self.entrega(orden).name, NOMBRE_DEL_ENVIO_GRATIS)
        self.assertTrue(self.entrega(orden).dcasa_envio_gratis)
        self.assertEqual(self.entrega(orden).price_unit, 0)
        self.assertFalse(self.domicilio._dcasa_sale_por_cotizar(orden))
        self.cantidad(orden, 1)
        self.assertFalse(self.entrega(orden).dcasa_envio_gratis)
        self.assertTrue(self.domicilio._dcasa_sale_por_cotizar(orden))

    def test_mientras_paga_cambiar_el_monto_no_le_cobra_el_envio_pero_quitar_productos_si(self):
        orden = self.pedido(cantidad=1)
        self.cantidad(orden, 2)
        self.transaccion(orden, proveedor=self.transferencia)._set_pending()
        self.ajuste.envio_gratis_desde = 500
        orden._cierre_envio_al_dia()
        self.assertTrue(self.entrega(orden).dcasa_envio_gratis)
        self.cantidad(orden, 1)
        self.assertFalse(self.entrega(orden).dcasa_envio_gratis)

    def test_un_combo_cuenta_por_lo_que_vale(self):
        combo = self.env['product.combo'].create(
            {'name': 'Pieza', 'combo_item_ids': [Command.create({'product_id': self.producto.id})]})
        plantilla = self.env['product.template'].create(
            {'name': 'Combo de prueba', 'type': 'combo', 'list_price': 200, 'combo_ids': [Command.set(combo.ids)]})
        orden = self.env['sale.order'].create({
            'partner_id': self.cliente.id, 'website_id': self.website.id,
            'order_line': [Command.create({'product_id': plantilla.product_variant_id.id, 'product_uom_qty': 1})]})
        self.env['sale.order.line'].create({
            'order_id': orden.id, 'product_id': self.producto.id, 'combo_item_id': combo.combo_item_ids.id,
            'linked_line_id': orden.order_line.id, 'product_uom_qty': 1})
        self.assertEqual(orden.amount_untaxed, 200)
        self.assertTrue(orden._dcasa_envio_gratis_activo())

    def test_un_envio_gratis_por_otra_razon_no_se_toca(self):
        orden = self.pedido(cantidad=1)
        linea = self.entrega(orden)
        linea.dcasa_envio_gratis = True
        orden._cierre_envio_al_dia()
        self.assertEqual(self.entrega(orden), linea)

    def test_con_el_monto_justo_todavia_no(self):
        self.ajuste.envio_gratis_desde = 200
        orden = self.pedido(cantidad=2)
        self.assertFalse(orden._dcasa_envio_gratis_activo())

    def test_si_no_se_cumple_no_se_anuncia(self):
        self.assertEqual(self.website._impulso_umbral_envio()['monto'], 150)
        self.ajuste.write({'usar_envio_gratis': False, 'usar_anuncios': True})
        self.assertFalse(self.website._impulso_umbral_envio())
        self.ajuste.usar_envio_gratis = True
        self.website.dcasa_flete_activo = True
        self.assertFalse(self.website._impulso_umbral_envio())
        self.assertFalse(self.pedido(cantidad=2)._dcasa_envio_gratis_activo())

    def test_el_premio_por_pagar_antes_no_quita_el_envio_gratis(self):
        self.ajuste.write({'usar_pago_adelantado': True, 'pago_adelantado_pct': 10, 'envio_gratis_desde': 190})
        orden = self.pedido(cantidad=2)
        orden._cierre_preparar_pago()
        orden._recompute_cart()
        self.assertTrue(orden._cierre_premio_lineas())
        self.assertTrue(self.entrega(orden).dcasa_envio_gratis)

    def test_retiro_no_se_marca(self):
        orden = self.pedido(carrier=self.retiro, envio=0)
        orden._verify_cart_after_update()
        self.assertFalse(self.entrega(orden).dcasa_envio_gratis)


@tagged('post_install', '-at_install')
class TestPagoAdelantado(CierreComun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar()
        cls.ajuste.write({'activo': True, 'usar_pago_adelantado': True, 'pago_adelantado_pct': 5})

    def abierto(self, **kw):
        orden = self.pedido(**kw)
        self.completo = orden.amount_total
        orden._cierre_preparar_pago()
        return orden

    def test_empieza_en_pagar_ahora_con_el_descuento_y_sus_impuestos(self):
        orden = self.abierto()                          # 2 × $100 + 7 % + envío de $5
        self.assertEqual(orden.dcasa_forma_pago, 'adelantado')
        linea = orden._cierre_premio_lineas()
        self.assertEqual(linea.price_unit, -10)         # 5 % de los productos, sin el envío
        self.assertEqual(linea.tax_ids, self.itbms)
        self.assertAlmostEqual(orden.amount_total, self.completo - 10.70)
        estado = orden._cierre_pago_estado()
        self.assertAlmostEqual(estado['completo'], self.completo)
        self.assertAlmostEqual(estado['ahora'], orden.amount_total)
        # Sin ITBMS: la misma cifra que la línea del descuento y que «Ahorraste» del resumen (no dos ahorros).
        self.assertAlmostEqual(estado['ahorro'], 10)
        self.assertAlmostEqual(estado['ahorro'], orden._impulso_ahorro_total())

    def test_las_dos_cifras_son_las_que_se_cobran_al_centavo(self):
        self.producto.list_price = 14.5                 # 5 × $14.50 + 7 %: el impuesto cae en medio centavo
        orden = self.abierto(cantidad=5, envio=0, precio=14.5)
        antes = orden._cierre_pago_estado()
        self.assertEqual(antes['ahora'], orden.amount_total)
        orden._cierre_escoger_pago('entrega')
        despues = orden._cierre_pago_estado()
        self.assertEqual(antes['completo'], orden.amount_total)
        self.assertEqual({**antes, 'forma': 0}, {**despues, 'forma': 0}, 'las cifras no bailan al escoger')

    def test_no_es_un_producto_del_carrito(self):
        orden = self.abierto()
        self.assertEqual(orden.cart_quantity, 2)
        self.assertNotIn(orden._cierre_premio_lineas(), orden.website_order_line)
        self.assertAlmostEqual(orden._impulso_ahorro_promos(), 10)

    def test_con_el_premio_no_se_paga_al_recibir(self):
        orden = self.abierto()
        self.assertNotIn(self.proveedor, self.ofrecidos(orden))
        self.assertIn(self.transferencia, self.ofrecidos(orden))
        with self.assertRaises(ValidationError):
            self.transaccion(orden)

    def test_escoger_al_recibir_quita_el_premio(self):
        orden = self.abierto()
        orden._cierre_escoger_pago('entrega')
        self.assertFalse(orden._cierre_premio_lineas())
        self.assertAlmostEqual(orden.amount_total, self.completo)
        # (La pantalla de pago con solo «Pago contra entrega» se prueba en TestCierreEnLaTienda.)
        self.assertIn(self.proveedor, self.ofrecidos(orden))
        self.assertAlmostEqual(orden._cierre_pago_estado()['ahorro'], 10)
        orden._cierre_preparar_pago()
        self.assertEqual(orden.dcasa_forma_pago, 'entrega', 'lo que escogió se respeta al recargar')
        orden._set_delivery_method(self.domicilio)
        orden._cierre_preparar_pago()
        self.assertEqual(orden.dcasa_forma_pago, 'entrega', 'volver a poner la entrega no cambia lo que escogió')
        self.elegir(orden)
        self.assertEqual(orden.state, 'sale')
        self.assertTrue(orden.dcasa_contra_entrega)

    def test_sigue_al_carrito_y_a_los_precios_que_recalcula_odoo(self):
        orden = self.abierto()
        self.cantidad(orden, 4)
        self.assertEqual(orden._cierre_premio_lineas().price_unit, -20)
        orden._recompute_cart()
        self.assertEqual(orden._cierre_premio_lineas().price_unit, -20)
        self.assertEqual(len(orden._cierre_premio_lineas()), 1)

    def test_solo_si_se_podria_pagar_contra_entrega(self):
        self.assertFalse(self.abierto(carrier=self.retiro, envio=0).dcasa_forma_pago)
        self.proveedor.is_published = False
        self.assertFalse(self.abierto().dcasa_forma_pago)

    def test_sin_otra_forma_de_pago_no_sale(self):
        self.env['payment.provider'].search([('id', '!=', self.proveedor.id)]).write({'is_published': False})
        self.assertFalse(self.abierto().dcasa_forma_pago)

    def test_apagarlo_quita_el_premio_antes_de_cobrar(self):
        orden = self.abierto()
        self.ajuste.usar_pago_adelantado = False
        orden._check_cart_is_ready_to_be_paid()
        self.assertFalse(orden._cierre_premio_lineas())
        self.assertAlmostEqual(orden.amount_total, self.completo)

    def test_lo_que_ya_se_paga_no_cambia(self):
        orden = self.abierto()
        total = orden.amount_total
        self.transaccion(orden, proveedor=self.transferencia)._set_pending()
        self.ajuste.usar_pago_adelantado = False
        self.ajuste.pago_adelantado_pct = 50
        orden._impulso_promos_al_dia()
        orden._recompute_prices()
        orden._recompute_taxes()
        self.assertEqual(orden.amount_total, total)

    def test_con_un_pago_pendiente_el_descuento_sigue_a_los_productos(self):
        orden = self.abierto(cantidad=10)
        tx = self.transaccion(orden, proveedor=self.transferencia)
        tx._set_pending()
        tx._post_process()
        orden.order_line[0].with_user(self.equipo).product_uom_qty = 2
        self.assertEqual(orden._cierre_premio_lineas().price_unit, -10)
        orden.with_user(self.equipo).action_confirm()
        self.assertEqual(orden._cierre_premio_lineas().price_unit, -10)

    def test_un_pago_a_medias_no_congela_a_quien_ya_no_puede_pagar_al_recibir(self):
        orden = self.abierto()
        self.transaccion(orden, proveedor=self.transferencia)      # abierto, sin terminar
        orden._set_delivery_method(self.retiro)
        orden._check_cart_is_ready_to_be_paid()
        self.assertFalse(orden._cierre_premio_lineas())

    def test_encenderlo_a_mitad_de_un_pago_no_cambia_el_total(self):
        self.ajuste.usar_pago_adelantado = False
        orden = self.abierto()
        self.transaccion(orden, proveedor=self.transferencia)
        self.ajuste.usar_pago_adelantado = True
        orden._cierre_preparar_pago()
        self.assertEqual(orden.amount_total, self.completo)

    def test_termina_pagando_el_pago_que_abrio_con_descuento(self):
        orden = self.abierto()
        total = orden.amount_total
        tx = self.transaccion(orden, proveedor=self.transferencia)
        orden._cierre_escoger_pago('entrega')
        self.assertGreater(orden.amount_total, total)
        tx._set_pending()
        tx._post_process()
        self.assertEqual(orden.amount_total, total)
        self.assertEqual(orden.dcasa_forma_pago, 'adelantado')

    def test_confirmado_sin_ningun_pago_no_lleva_descuento(self):
        orden = self.abierto()
        orden.with_user(self.equipo).action_confirm()
        self.assertEqual(orden.state, 'sale')
        self.assertAlmostEqual(orden.amount_total, self.completo)
        self.assertIn('sin ningún pago', ''.join(orden.message_ids.mapped('body')))

    def test_el_duplicado_no_se_lleva_el_descuento(self):
        copia = self.abierto().copy()
        self.assertFalse(copia.order_line.filtered(lambda ln: ln.price_unit < 0))
        self.assertFalse(copia.dcasa_forma_pago or copia.dcasa_pago_adelantado_pct)

    def test_nadie_pone_la_marca_a_mano(self):
        vendedora = new_test_user(
            self.env, login='cierre_vend', groups='base.group_user,sales_team.group_sale_salesman')
        orden = self.pedido()
        orden.user_id = vendedora
        linea = {'product_id': self.producto.id, 'price_unit': -150, 'dcasa_pago_adelantado': True}
        with self.assertRaises(AccessError):
            orden.with_user(vendedora).write({'order_line': [Command.create(linea)]})
        with self.assertRaises(AccessError):
            orden.order_line[0].with_user(vendedora).write({'dcasa_pago_adelantado': True})
        for valores in ({'dcasa_forma_pago': 'adelantado'}, {'dcasa_pago_adelantado_pct': 50}):
            with self.assertRaises(AccessError):
                orden.with_user(vendedora).write(valores)
        premio = self.abierto()._cierre_premio_lineas()
        with self.assertRaises(AccessError):
            premio.with_user(self.equipo).write({'price_unit': -150})

    def test_fuera_de_la_tienda_quien_escogio_al_recibir_puede_pagar_en_linea(self):
        orden = self.abierto()
        orden._cierre_escoger_pago('entrega')
        fuera = self.env['payment.provider'].sudo()._get_compatible_providers(
            orden.company_id.id, orden.partner_id.id, orden.amount_total, currency_id=orden.currency_id.id,
            sale_order_id=orden.id)
        self.assertIn(self.transferencia, fuera)

    def test_se_confirma_con_su_descuento(self):
        orden = self.abierto()
        total = orden.amount_total
        self.transaccion(orden, proveedor=self.transferencia)._set_pending()
        orden.action_confirm()
        self.assertEqual(orden.state, 'sale')
        self.assertEqual(orden.amount_total, total)
        self.assertTrue(orden._cierre_premio_lineas())

    def test_no_se_junta_con_el_abono(self):
        orden = self.abierto()
        self.assertTrue(orden._dcasa_abono_motivo_no())
        orden._dcasa_abono_escribir(dcasa_abono_elegido=True)
        self.assertFalse(orden._cierre_premio_aplica())

    # --- «Pagar al recibir solo con abono»: pagar todo hoy con el premio, o reservar con abono sin él
    def exigir_abono(self, con_tabla=True):
        self.env['ir.config_parameter'].set_param('dcasa_abono_precio.exigido', 'True')
        self.env.company.dcasa_abono_condiciones = 'Condición de prueba.'
        self.env['dcasa.abono.reglas']._guardar_desde_pantalla(con_tabla, [(25, 500, 20)], 'prueba')

    def test_con_abono_exigido_se_escoge_entre_pagar_todo_y_reservar(self):
        self.exigir_abono()
        sin_premio = self.pedido()._dcasa_abono_propuesta()
        orden = self.abierto()
        self.assertEqual(orden.dcasa_forma_pago, 'adelantado')
        self.assertAlmostEqual(orden.amount_total, self.completo - 10.70)
        self.assertTrue(orden._cierre_pago_estado()['con_abono'])
        self.assertIn(self.transferencia, self.ofrecidos(orden), 'nunca se queda sin forma de pagar')
        estado = orden._dcasa_abono_estado()
        self.assertTrue(estado['ofrece'])
        self.assertEqual((estado['hoy'], estado['saldo']), (sin_premio['abono'], sin_premio['saldo']),
                         'el abono promete las cifras sin el descuento')
        orden._cierre_escoger_pago('entrega')
        self.assertEqual(orden.dcasa_forma_pago, 'adelantado', 'pagar al recibir sin pagar nada no se ofrece')

        orden._dcasa_abono_elegir('abono', acepta=True)
        self.assertFalse(orden._cierre_premio_lineas() or orden.dcasa_forma_pago)
        self.assertAlmostEqual(orden.amount_total, self.completo)
        self.assertEqual((orden.dcasa_abono_monto, orden.dcasa_abono_saldo), (estado['hoy'], estado['saldo']))
        orden._cierre_preparar_pago()
        self.assertFalse(orden._cierre_premio_lineas())
        self.assertTrue(orden._dcasa_abono_vigente())

        orden._dcasa_abono_elegir('completo')
        orden._cierre_preparar_pago()
        self.assertAlmostEqual(orden.amount_total, self.completo - 10.70)

    def test_con_abono_exigido_volver_a_pagar_todo_devuelve_el_descuento(self):
        self.exigir_abono()
        orden = self.abierto()
        total = orden.amount_total
        orden._dcasa_abono_elegir('abono', acepta=True)
        self.transaccion(orden, proveedor=self.transferencia)    # abrió el pago del abono y se regresó
        orden._dcasa_abono_elegir('completo')
        self.assertEqual((orden.dcasa_forma_pago, orden.amount_total), ('adelantado', total))

    def test_con_abono_exigido_termina_pagando_todo_en_otra_pestana(self):
        self.exigir_abono()
        orden = self.abierto()
        total = orden.amount_total
        tx = self.transaccion(orden, proveedor=self.transferencia)
        orden._dcasa_abono_elegir('abono', acepta=True)
        tx._set_pending()
        tx._post_process()
        self.assertEqual((orden.amount_total, orden.dcasa_forma_pago), (total, 'adelantado'))
        self.assertFalse(orden.dcasa_abono_elegido)
        self.assertTrue(orden._cierre_premio_lineas())

    def test_con_abono_exigido_si_no_acepta_las_condiciones_el_premio_sigue(self):
        self.exigir_abono()
        orden = self.abierto()
        with self.assertRaises(UserError):
            orden._dcasa_abono_elegir('abono')
        self.assertEqual(orden.dcasa_forma_pago, 'adelantado')
        self.assertTrue(orden._cierre_premio_lineas())

    def test_con_abono_exigido_pero_sin_abono_posible_no_hay_nada_que_premiar(self):
        self.exigir_abono(con_tabla=False)
        orden = self.abierto()
        self.assertFalse(orden._cierre_premio_lineas())
        self.assertIn(self.transferencia, self.ofrecidos(orden))

    def test_quien_escogio_al_recibir_antes_de_exigir_el_abono_no_queda_atrapado(self):
        orden = self.abierto()
        self.transaccion(orden, proveedor=self.transferencia)    # con un pago abierto y a medias
        orden._cierre_escoger_pago('entrega')
        self.exigir_abono()
        orden._cierre_preparar_pago()
        self.assertEqual(orden.dcasa_forma_pago, 'adelantado')
        self.assertIn(self.transferencia, self.ofrecidos(orden))


@tagged('post_install', '-at_install')
class TestCierreEnLaTienda(PlazoEnLaTienda, HttpCase):

    def setUp(self):
        super().setUp()
        self.preparar_pago()
        self.preparar_tienda()
        self.extra = self.env['product.template'].create({
            'name': 'Esponja extra', 'list_price': 4, 'is_published': True, 'type': 'consu',
            'taxes_id': [Command.clear()]})
        self.ajuste = self.env['dcasa.impulso'].search([('website_id', '=', self.website.id)]) \
            or self.env['dcasa.impulso'].create({'website_id': self.website.id})
        self.ajuste.activo = True

    def enviar(self, ruta, **datos):
        csrf = re.search(r'csrf_token: "([^"]+)"', self.url_open('/shop/payment').text).group(1)
        return self.url_open(ruta, data={'csrf_token': csrf, **datos})

    def en_el_pago(self):
        orden = self.llenar_el_carrito()
        self.elegir_entrega(self.domicilio)
        if hasattr(orden.partner_shipping_id, '_dcasa_poner_escrita'):
            orden.partner_shipping_id._dcasa_poner_escrita(referencia='Casa verde, portón negro')
        return orden

    def test_el_carrito_al_lado_es_de_cada_visitante_y_no_se_guarda(self):
        self.ajuste.usar_carrito_lateral = False   # la base puede traerlo encendido (dcasa_ficha_venta 19.0.1.1.0)
        self.assertEqual(self.url_open('/impulso/carrito').status_code, 404)
        self.assertNotIn('o_cierre_carrito', self.url_open('/').text)
        self.ajuste.usar_carrito_lateral = True
        self.assertIn('o_cierre_carrito', self.url_open('/').text)
        portada = html_fromstring(self.url_open('/').text)
        self.assertTrue(portada.xpath('//div[@id="wrapwrap"]/dialog'), 'fuera de wrapwrap Odoo no arranca su código')
        vacio = self.url_open('/impulso/carrito')
        self.assertIn('no-store', vacio.headers['Cache-Control'])
        self.assertIn('Tu carrito está vacío', vacio.text)
        orden = self.llenar_el_carrito()
        html = self.url_open('/impulso/carrito').text
        self.assertIn(f'data-linea="{orden.website_order_line[0].id}"', html)
        self.assertIn('Ir a pagar', html)
        self.assertNotIn('<html', html)

    def test_el_7_por_ciento_se_ve_en_su_linea_y_la_cuenta_cuadra(self):
        impuesto = itbms_de_venta(self.env, self.env.company)
        self.mueble.product_tmpl_id.taxes_id = impuesto
        self.extra.taxes_id = impuesto
        self.ajuste.write({'usar_carrito_lateral': True, 'usar_extra_pago': True, 'usar_pago_adelantado': True,
                           'pago_adelantado_pct': 5, 'extra_pago_producto_ids': [Command.set(self.extra.ids)]})
        orden = self.en_el_pago()
        self.assertGreater(orden.amount_tax, 0)
        lateral = html_fromstring(self.url_open('/impulso/carrito').text)
        (itbms,) = lateral.xpath('//p[contains(@class, "o_cierre_itbms")]')
        self.assertIn('ITBMS', itbms.text_content())
        self.assertIn(f'{orden.amount_tax:,.2f}', itbms.text_content())
        pago = html_fromstring(self.url_open('/shop/payment').text)
        (boton,) = pago.xpath('//form[@action="/impulso/extra/agregar"]//button')
        self.assertIn('+ ITBMS', boton.text_content())
        self.assertIn(f'{orden.amount_tax:,.2f}', pago.xpath('//tr[@name="o_order_total_taxes"]')[0].text_content())
        self.assertAlmostEqual(orden.amount_untaxed + orden.amount_tax, orden.amount_total, 2)

    def test_el_extra_se_suma_y_se_quita_al_pagar(self):
        self.ajuste.write({'usar_extra_pago': True, 'extra_pago_producto_ids': [Command.set(self.extra.ids)]})
        orden = self.en_el_pago()
        self.assertIn('Esponja Extra', self.url_open('/shop/payment').text)
        self.enviar('/impulso/extra/agregar', product_template_id=self.mueble.product_tmpl_id.id)
        self.assertFalse(orden._cierre_extra_lineas(), 'solo se suma el que se ofrece')
        html = self.enviar('/impulso/extra/agregar', product_template_id=self.extra.id).text
        self.assertEqual(orden._cierre_extra_lineas().product_id.product_tmpl_id, self.extra)
        self.assertIn('Sumaste', html)
        self.enviar('/impulso/extra/agregar', product_template_id=self.extra.id)
        self.assertEqual(orden._cierre_extra_lineas().product_uom_qty, 1, 'dos toques no suman dos')
        self.make_jsonrpc_request('/shop/cart/add', {
            'product_template_id': self.extra.id, 'product_id': self.extra.product_variant_id.id, 'quantity': 3})
        self.enviar('/impulso/extra/quitar')
        self.assertFalse(orden._cierre_extra_lineas())
        resto = orden.order_line.filtered(lambda ln: ln.product_id.product_tmpl_id == self.extra)
        self.assertEqual(resto.product_uom_qty, 3, 'los que agregó desde la tienda se quedan')

    def test_escoger_cuando_pagar(self):
        self.ajuste.write({'usar_pago_adelantado': True, 'pago_adelantado_pct': 5})
        self.env['payment.provider'].search([('dcasa_contra_entrega', '=', True)]).write(
            {'state': 'enabled', 'is_published': True})
        self.env.ref('payment.payment_provider_transfer').write({'state': 'enabled', 'is_published': True})
        orden = self.en_el_pago()
        html = self.url_open('/shop/payment').text
        self.assertEqual(orden.dcasa_forma_pago, 'adelantado')
        self.assertIn('¿Cuándo quieres pagar?', html)
        self.assertIn('cierre_pago_adelantado', html)
        self.assertIn('data-payment-method-code="yappy"', html)
        self.assertNotIn('data-payment-method-code="contra_entrega"', html)
        self.assertNotIn('data-payment-method-code="cash_on_delivery"', html, 'en la tienda no se paga antes')
        html = self.enviar('/impulso/pago/forma', forma='entrega').text
        self.assertEqual(orden.dcasa_forma_pago, 'entrega')
        self.assertIn('data-payment-method-code="contra_entrega"', html)
        self.assertNotIn('data-payment-method-code="yappy"', html)
        self.assertNotIn('cierre_pago_adelantado', html)

    def test_con_abono_exigido_un_solo_selector_con_el_ahorro(self):
        self.ajuste.write({'usar_pago_adelantado': True, 'pago_adelantado_pct': 5})
        self.env['payment.provider'].search([('dcasa_contra_entrega', '=', True)]).write(
            {'state': 'enabled', 'is_published': True})
        self.env['ir.config_parameter'].set_param('dcasa_abono_precio.exigido', 'True')
        self.env.company.dcasa_abono_condiciones = 'Condición de prueba.'
        self.env['dcasa.abono.reglas']._guardar_desde_pantalla(True, [(25, 500, 20)], 'prueba')
        self.en_el_pago()
        html = self.url_open('/shop/payment').text
        self.assertNotIn('¿Cuándo quieres pagar?', html)
        self.assertIn('Pagar todo hoy', html)
        self.assertIn('Ahorras', html)
        self.assertIn('Reservar con abono', html)
        self.assertIn('data-payment-method-code="yappy"', html)
        self.assertNotIn('data-payment-method-code="contra_entrega"', html)
