"""Urgencia real: oferta del día, insignias, «Se vende rápido», promos N×M, estado por visitante y post-compra."""
import json
from datetime import timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from .test_impulso import _Base

NUEVOS = ['oferta_diaria', 'insignias', 'vende_rapido', 'promos', 'popup_salida', 'recordatorio', 'postcompra',
          'mi_cuenta']


@tagged('post_install', '-at_install')
class TestUrgenciaApagada(_Base, TransactionCase):

    def test_lo_nuevo_nace_apagado(self):
        sitio = self._sitio()
        nuevo = self.env['dcasa.impulso'].create({'website_id': self.env['website'].create({'name': 'Otro'}).id})
        for comp in NUEVOS:
            self.assertFalse(nuevo['usar_' + comp], comp)
        self.assertFalse(nuevo.inventario_confiable)
        nuevo.activo = True
        self.assertFalse(sitio._impulso_oferta_diaria()[0])

    def test_oferta_diaria_apagada_no_crea_reglas(self):
        self._ajuste(activo=True, usar_oferta_diaria=False)
        self.assertFalse(self.env['product.pricelist.item'].search([('dcasa_impulso_diaria', '=', True)]))


@tagged('post_install', '-at_install')
class TestOfertaDiaria(_Base, TransactionCase):

    def setUp(self):
        super().setUp()
        self.p = self.env['product.template'].create({
            'name': 'Diaria A', 'list_price': 20.0, 'is_published': True, 'website_published': True,
            'sale_ok': True})

    def test_crea_reglas_con_fecha_real_y_se_apaga(self):
        ajuste = self._ajuste(activo=True, usar_oferta_diaria=True, oferta_diaria_pct=10,
                              oferta_diaria_producto_ids=[(6, 0, self.p.ids)])
        reglas = self.env['product.pricelist.item'].search([('dcasa_impulso_diaria', '=', True)])
        self.assertTrue(reglas, 'la oferta del día debe quedar como regla con fecha')
        for regla in reglas:
            self.assertTrue(regla.date_start and regla.date_end)
            self.assertEqual(regla.percent_price, 10)
            self.assertLess(regla.date_start, regla.date_end)
        ajuste.usar_oferta_diaria = False
        self.assertFalse(self.env['product.pricelist.item'].search([('dcasa_impulso_diaria', '=', True)]))

    def test_al_vencer_corre_la_tarea_y_avisa_al_borde(self):
        """Las páginas guardadas no pueden seguir mostrando el precio de ayer."""
        tarea = self.env.ref('dcasa_impulso.cron_oferta_diaria')
        Disparo = self.env['ir.cron.trigger'].sudo()
        Disparo.search([('cron_id', '=', tarea.id)]).unlink()
        ajuste = self._ajuste(activo=True, usar_oferta_diaria=True, oferta_diaria_pct=10,
                              oferta_diaria_producto_ids=[(6, 0, self.p.ids)])
        regla = self.env['product.pricelist.item'].search([('dcasa_impulso_diaria', '=', True)], limit=1)
        self.assertIn(regla.date_end + timedelta(seconds=1),
                      Disparo.search([('cron_id', '=', tarea.id)]).mapped('call_at'))
        manana = regla.date_end + timedelta(seconds=2)
        with patch.object(type(ajuste), '_oferta_diaria_de_hoy', lambda s, ahora=None: s.env['product.template']), \
                patch.object(type(ajuste), '_avisar_borde') as aviso:
            ajuste._oferta_diaria_sincronizar(manana)
            self.assertTrue(aviso.called, 'venció y no entró otra: igual se avisa')
            aviso.reset_mock()
            ajuste._oferta_diaria_sincronizar(manana + timedelta(hours=3))
            self.assertFalse(aviso.called, 'no se avisa cada hora por una regla vieja')

    def test_porcentaje_fuera_de_rango_no_se_guarda(self):
        with self.assertRaises(ValidationError):
            self._ajuste(usar_oferta_diaria=True, oferta_diaria_pct=0)
        with self.assertRaises(ValidationError):
            self._ajuste(usar_oferta_diaria=True, oferta_diaria_pct=100)


@tagged('post_install', '-at_install')
class TestInsigniasReales(_Base, TransactionCase):

    def test_ultimas_unidades_exige_inventario_confiable_y_dato_real(self):
        sitio = self._sitio()
        p = self.env['product.template'].create({'name': 'Sin inventario', 'list_price': 5.0, 'is_published': True})
        self._ajuste(activo=True, usar_stock_bajo=True, inventario_confiable=False)
        self.assertEqual(sitio._impulso_existencias(p), '')
        self._ajuste(inventario_confiable=True)
        # confiable pero sin inventario controlado en el producto: tampoco se afirma nada
        self.assertEqual(sitio._impulso_existencias(p), '')

    def test_mas_vendido_sin_ventas_no_sale(self):
        sitio = self._sitio()
        self._ajuste(activo=True, usar_insignias=True, minimo_mas_vendido=5)
        self.assertEqual(sitio._impulso_top_ids(), set())

    def test_se_vende_rapido_sin_ventas_no_sale(self):
        sitio = self._sitio()
        self._ajuste(activo=True, usar_vende_rapido=True)
        self.assertFalse(sitio._impulso_rapidos(self.env['product.template'].search([], limit=20)))


@tagged('post_install', '-at_install')
class TestPromosNxM(_Base, TransactionCase):

    def setUp(self):
        super().setUp()
        self.sitio = self._sitio()
        self.ajuste = self._ajuste(activo=True, usar_promos=True)
        self.p10 = self.env['product.template'].create({'name': 'Promo 10', 'list_price': 10.0, 'sale_ok': True,
                                                       'is_published': True})
        self.p6 = self.env['product.template'].create({'name': 'Promo 6', 'list_price': 6.0, 'sale_ok': True,
                                                      'is_published': True})
        self.socio = self.env['res.partner'].create({'name': 'Cliente promo'})

    def _promo(self, lleva, paga, **extra):
        valores = {'impulso_id': self.ajuste.id, 'lleva': lleva, 'paga': paga, 'alcance': 'todo'}
        valores.update(extra)
        return self.env['dcasa.impulso.promo'].create(valores)

    def _carrito(self, *lineas):
        orden = self.env['sale.order'].create({'partner_id': self.socio.id, 'website_id': self.sitio.id})
        for plantilla, cantidad in lineas:
            self.env['sale.order.line'].create({
                'order_id': orden.id, 'product_id': plantilla.product_variant_id.id, 'product_uom_qty': cantidad,
                'tax_ids': [(5, 0, 0)]})
        return orden

    def _descuento(self, orden):
        return -sum(orden.order_line.filtered('dcasa_promo_id').mapped('price_subtotal'))

    def test_la_linea_del_descuento_lleva_icono_y_no_un_cuadro_de_foto_vacio(self):
        from odoo.addons.dcasa_impulso.models.website import _MEMO
        from odoo.addons.website_sale.tests.common import MockRequest
        self._promo(2, 1)
        orden = self._carrito((self.p10, 2))
        self.assertTrue(orden.order_line.filtered('dcasa_promo_id'))
        with MockRequest(self.sitio.env, website=self.sitio, sale_order_id=orden.id) as peticion:
            setattr(peticion, _MEMO, {})
            html = str(self.env['ir.qweb']._render('website_sale.cart_summary_content', {
                'website_sale_order': orden, 'website': self.sitio, 'request': peticion}))
        self.assertIn('o_impulso_promo_icono', html)
        self.assertEqual(html.count('o_impulso_promo_icono'), 1, 'Solo la línea del descuento lleva el ícono.')

    def test_el_envio_gratis_no_sale_dos_veces_en_el_carrito(self):
        """El resumen ya dice cuánto falta para el envío gratis: la franja de ofertas no repite el umbral."""
        from odoo.addons.dcasa_impulso.models.website import _MEMO
        from odoo.addons.website_sale.tests.common import MockRequest
        self.sitio._impulso().write({'activo': True, 'usar_envio_gratis': True, 'envio_gratis_desde': 50.0})
        orden = self._carrito((self.p10, 1))

        def pintar(plantilla, **extra):
            with MockRequest(self.sitio.env, website=self.sitio, sale_order_id=orden.id) as peticion:
                setattr(peticion, _MEMO, {})
                return str(self.env['ir.qweb']._render(plantilla, {
                    'website_sale_order': orden, 'website': self.sitio, 'request': peticion, **extra}))

        sola = pintar('dcasa_impulso.impulso_franja_turno')
        self.assertIn('Envío gratis en compras de más de', sola, 'fuera del carrito la franja sí lo dice')
        en_carrito = pintar('dcasa_impulso.impulso_franja_turno', franja_sin_envio=True)
        self.assertNotIn('Envío gratis en compras de más de', en_carrito)
        resumen = pintar('dcasa_impulso.impulso_resumen')
        self.assertEqual(resumen.count('para el envío gratis'), 1)

    def test_dos_por_uno(self):
        self._promo(2, 1)
        orden = self._carrito((self.p10, 2))
        self.assertAlmostEqual(self._descuento(orden), 10.0)
        self.assertAlmostEqual(orden.amount_total, 10.0)

    def test_lleva_3_paga_2_regala_lo_mas_barato(self):
        self._promo(3, 2)
        orden = self._carrito((self.p10, 2), (self.p6, 1))
        self.assertAlmostEqual(self._descuento(orden), 6.0)
        self.assertAlmostEqual(orden.amount_total, 20.0)

    def test_sin_grupo_completo_no_hay_descuento_y_dice_cuanto_falta(self):
        self._promo(3, 2)
        orden = self._carrito((self.p10, 2))
        self.assertEqual(self._descuento(orden), 0)
        resumen = orden._impulso_promos_resumen()
        self.assertEqual(resumen[0]['falta'], 1)

    def test_cambiar_la_cantidad_recalcula_y_quitar_borra_la_linea(self):
        self._promo(2, 1)
        orden = self._carrito((self.p10, 2))
        orden.order_line.filtered(lambda linea: not linea.dcasa_promo_id).product_uom_qty = 4
        self.assertAlmostEqual(self._descuento(orden), 20.0)
        orden.order_line.filtered(lambda linea: not linea.dcasa_promo_id).product_uom_qty = 1
        self.assertFalse(orden.order_line.filtered('dcasa_promo_id'))

    def test_promo_vencida_o_apagada_no_descuenta(self):
        ayer = fields.Date.today() - timedelta(days=3)
        self._promo(2, 1, hasta=ayer)
        orden = self._carrito((self.p10, 2))
        self.assertEqual(self._descuento(orden), 0)
        self.ajuste.usar_promos = False
        self.assertEqual(self.env['dcasa.impulso.promo']._vigentes_del_sitio(self.sitio),
            self.env['dcasa.impulso.promo'])

    def test_alcance_por_productos(self):
        self._promo(2, 1, alcance='productos', producto_ids=[(6, 0, self.p6.ids)])
        orden = self._carrito((self.p10, 2))
        self.assertEqual(self._descuento(orden), 0)
        orden2 = self._carrito((self.p6, 2))
        self.assertAlmostEqual(self._descuento(orden2), 6.0)

    def test_la_linea_de_la_promo_es_solo_del_sistema(self):
        promo = self._promo(3, 2)
        orden = self._carrito((self.p10, 3))
        linea = orden.order_line.filtered('dcasa_promo_id')
        self.assertTrue(linea)
        vendedora = new_test_user(
            self.env, login='promo_vend', groups='base.group_user,sales_team.group_sale_salesman')
        orden.user_id = vendedora
        antes = orden.amount_total
        with self.assertRaises(AccessError):
            linea.with_user(vendedora).write({'price_unit': linea.price_unit * 2})
        with self.assertRaises(AccessError):
            orden.with_user(vendedora).write({'order_line': [Command.create({
                'product_id': linea.product_id.id, 'price_unit': -1, 'dcasa_promo_id': promo.id})]})
        normal = orden.order_line.filtered(lambda ln: not ln.dcasa_promo_id)[0]
        with self.assertRaises(AccessError):
            normal.with_user(vendedora).write({'dcasa_promo_id': promo.id})
        # Lo de siempre sigue: cambiar la cantidad recalcula la promo, y «Actualizar precios» no la daña.
        orden.with_user(vendedora).action_update_prices()
        self.assertAlmostEqual(orden.amount_total, antes)
        normal.with_user(vendedora).product_uom_qty = 1
        self.assertFalse(orden.order_line.filtered('dcasa_promo_id'))

    def test_confirmado_solo_gerencia_corrige_la_linea(self):
        self._promo(3, 2)
        orden = self._carrito((self.p10, 3))
        linea = orden.order_line.filtered('dcasa_promo_id')
        gerente = new_test_user(self.env, login='promo_ger',
                                groups='base.group_user,sales_team.group_sale_manager,dcasa_base.group_gerencia')
        with self.assertRaises(AccessError):
            linea.with_user(gerente).price_unit = -1
        orden.action_confirm()
        vendedora = new_test_user(
            self.env, login='promo_vend2', groups='base.group_user,sales_team.group_sale_salesman')
        orden.user_id = vendedora
        with self.assertRaises(AccessError):
            linea.with_user(vendedora).price_unit = -1
        linea.with_user(gerente).price_unit = -1
        self.assertEqual(linea.price_unit, -1)
        with self.assertRaises(AccessError):
            linea.with_user(gerente).dcasa_promo_id = False

    def test_cancelar_y_volver_a_borrador_no_deja_el_descuento(self):
        self._promo(3, 2)
        for con_tienda in (True, False):
            orden = self._carrito((self.p10, 3))
            normal = orden.order_line.filtered(lambda ln: not ln.dcasa_promo_id)
            self.env['payment.transaction'].create({
                'provider_id': self.env['payment.provider'].search([('code', '!=', 'custom')], limit=1).id,
                'reference': f'promo-{con_tienda}', 'amount': orden.amount_total,
                'payment_method_id': self.env['payment.method'].search([], limit=1).id,
                'currency_id': orden.currency_id.id, 'partner_id': orden.partner_id.id, 'state': 'done',
                'sale_order_ids': [Command.set(orden.ids)]})
            orden.action_confirm()
            orden._action_cancel()
            if not con_tienda:
                orden.website_id = False
            normal.product_uom_qty = 1
            orden.action_draft()
            self.assertFalse(orden.order_line.filtered('dcasa_promo_id'))
            orden.action_confirm()
            self.assertAlmostEqual(orden.amount_untaxed, 10)

    def test_confirmado_la_vendedora_no_baja_la_cantidad(self):
        self._promo(3, 2)
        orden = self._carrito((self.p10, 3))
        orden.action_confirm()
        vendedora = new_test_user(
            self.env, login='promo_vend3', groups='base.group_user,sales_team.group_sale_salesman')
        orden.user_id = vendedora
        normal = orden.order_line.filtered(lambda ln: not ln.dcasa_promo_id).with_user(vendedora)
        with self.assertRaises(AccessError):
            normal.product_uom_qty = 1
        normal.product_uom_qty = 4

    def test_la_copia_calcula_su_propia_promo(self):
        self._promo(3, 2)
        orden = self._carrito((self.p10, 3))
        copia = orden.copy()
        copia.website_id = orden.website_id
        [promo] = copia.order_line.filtered(lambda ln: ln.price_unit < 0)
        self.assertTrue(promo.dcasa_promo_id)
        copia.order_line.filtered(lambda ln: ln.price_unit > 0).product_uom_qty = 1
        self.assertFalse(copia.order_line.filtered(lambda ln: ln.price_unit < 0))

    def test_sin_tienda_o_sin_sus_productos_no_queda_descuento(self):
        self._promo(3, 2)
        orden, otra = self._carrito((self.p10, 3)), self._carrito((self.p6, 1))
        orden.order_line.filtered(lambda ln: not ln.dcasa_promo_id).order_id = otra
        self.assertFalse(orden.order_line.filtered('dcasa_promo_id'))
        self.assertTrue(otra.order_line.filtered('dcasa_promo_id'))
        otra.website_id = False
        self.assertFalse(otra.order_line.filtered('dcasa_promo_id'))

    def test_lo_que_ya_pago_no_cambia_si_la_promo_termina(self):
        promo = self._promo(3, 2)
        orden, sin_pago = self._carrito((self.p10, 3)), self._carrito((self.p10, 3))
        total = orden.amount_total
        self.env['payment.transaction'].create({
            'provider_id': self.env['payment.provider'].search([('code', '!=', 'custom')], limit=1).id,
            'reference': 'promo-pagada',
            'payment_method_id': self.env['payment.method'].search([], limit=1).id, 'amount': total,
            'currency_id': orden.currency_id.id, 'partner_id': orden.partner_id.id, 'state': 'done',
            'sale_order_ids': [Command.set(orden.ids)]})
        promo.activo = False
        (orden | sin_pago).action_confirm()
        self.assertEqual(orden.amount_total, total)
        self.assertGreater(sin_pago.amount_total, total)

    def test_una_promo_incoherente_no_se_guarda(self):
        with self.assertRaises(ValidationError):
            self._promo(2, 2)
        with self.assertRaises(ValidationError):
            self._promo(3, 0)

    def test_la_venta_del_mostrador_no_se_toca(self):
        self._promo(2, 1)
        orden = self.env['sale.order'].create({'partner_id': self.socio.id})
        self.env['sale.order.line'].create({'order_id': orden.id, 'product_id': self.p10.product_variant_id.id,
                                            'product_uom_qty': 2})
        self.assertFalse(orden.order_line.filtered('dcasa_promo_id'))


@tagged('post_install', '-at_install')
class TestEstadoPorVisitante(_Base, HttpCase):

    def _estado(self):
        respuesta = self.url_open('/impulso/estado')
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('no-store', respuesta.headers.get('Cache-Control', ''))
        return json.loads(respuesta.text)

    def test_apagado_no_cuenta_nada(self):
        self._ajuste(activo=False)
        self.assertEqual(self._estado(), {'carrito': None, 'oferta': None, 'envio': None})

    def test_visitante_sin_carrito_no_ve_recordatorio_ni_envio(self):
        self._ajuste(activo=True, usar_recordatorio=True)
        estado = self._estado()
        self.assertIsNone(estado['carrito'])
        self.assertIsNone(estado['envio'])

    def test_hora_del_servidor_sin_cache(self):
        respuesta = self.url_open('/impulso/hora')
        self.assertIn('no-store', respuesta.headers.get('Cache-Control', ''))
        self.assertGreater(json.loads(respuesta.text)['ahora'], 1_700_000_000_000)


@tagged('post_install', '-at_install')
class TestFichaAgotada(_Base, HttpCase):
    """En la ficha de un producto agotado no sale nada que empuje a comprar junto al AGOTADO."""

    def _ficha(self, existencias):
        sitio = self._sitio()
        self._ajuste(activo=True, usar_tarjetas=True, usar_insignias=True, usar_promos=True, usar_ficha=True)
        ajuste = self._ajuste()
        self.env['dcasa.impulso.promo'].create({'impulso_id': ajuste.id, 'lleva': 3, 'paga': 2, 'alcance': 'todo'})
        producto = self.env['product.template'].create({
            'name': 'Ficha agotada prueba', 'list_price': 10.0, 'sale_ok': True, 'is_published': True,
            'is_storable': True, 'website_id': sitio.id})
        if existencias:
            bodega = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
            self.env['stock.quant']._update_available_quantity(
                producto.product_variant_id, bodega.lot_stock_id, existencias)
        self.env.flush_all()
        return self.url_open(producto.website_url).text

    def test_con_existencias_salen_nuevo_y_promo(self):
        html = self._ficha(10)
        self.assertIn('o_impulso_promo_ficha', html)
        self.assertIn('o_impulso_insignia_nuevo', html)

    def test_agotada_no_sale_nuevo_ni_promo(self):
        html = self._ficha(0)
        self.assertIn('data-estado="agotado"', html)
        for clase in ('o_impulso_promo_ficha', 'o_impulso_insignia_nuevo', 'o_impulso_insignia_vendido',
                      'o_impulso_rapido', 'o_impulso_volumen'):
            self.assertNotIn(clase, html, clase + ' no debe salir en una ficha agotada')
