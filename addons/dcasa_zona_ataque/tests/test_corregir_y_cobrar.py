"""Corregir una cotización y cobrarla a la vez: los dos lados toman el mismo candado (``dcasa_base/models/
candado_cobro.py``) y, con un pago o un comprobante en camino, los productos ya no se cambian.

``TestCandadoReal`` usa DOS conexiones de verdad y es **opt-in** (escribe datos y los borra al terminar):
``DCASA_PRUEBA_CONCURRENCIA=1`` y ``--test-tags /dcasa_zona_ataque:TestCandadoReal``, en una base de pruebas."""
import os
import unittest
from unittest.mock import patch

from freezegun import freeze_time

from odoo import SUPERUSER_ID, Command, api, fields
from odoo.addons.dcasa_brian.models.registro import CLAVE_REPETIR
from odoo.addons.dcasa_socios.tests.common import parche_de_reglas_de_prueba, premio_de_prueba
from odoo.addons.website_sale.tests.common import MockRequest
from odoo.exceptions import UserError
from odoo.modules.registry import Registry
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tests import HttpCase, tagged
from odoo.tests.common import BaseCase, get_db_name
from odoo.tools import mute_logger

from .common import AHORA
from .test_comprobante import SALUDO, ComprobanteCase

EN_CAJA, EN_PAGO = 'Caja está revisando', 'pago en curso'


def abrir_pago(env, orden):
    proveedor = env.ref('dcasa_pago_yappy.payment_provider_yappy')
    return env['payment.transaction'].sudo().create({
        'provider_id': proveedor.id, 'payment_method_id': env.ref('dcasa_pago_yappy.payment_method_yappy').id,
        'amount': orden.amount_total, 'currency_id': orden.currency_id.id, 'partner_id': orden.partner_id.id,
        'operation': 'online_direct', 'reference': f'CRUCE-{orden.id}', 'sale_order_ids': [Command.set(orden.ids)]})


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestCarritoEnCajaPorLaWeb(HttpCase, ComprobanteCase):

    def test_la_pagina_avisa_y_no_deja_cambiar(self):
        _partner, _conv, _lead, caso = self.caso_de_persona()
        orden = self.cotizada(caso)
        self.za.za_enviar(caso.id, SALUDO)
        web = self.env.ref('website.default_website')
        orden.sudo().write({'website_id': web.id, 'state': 'draft'})
        self.a_caja(caso, self.del_cliente_con_comprobante(caso), orden)
        linea, cantidad = orden.order_line[:1], orden.order_line[:1].product_uom_qty
        # Llega con su carrito en la sesión, como quien lo recupera con su enlace.
        orden._portal_ensure_token()
        self.env.flush_all()
        pagina = self.url_open(f'/shop/cart?id={orden.id}&access_token={orden.access_token}&revive_method=squash')
        self.assertEqual(pagina.status_code, 200)
        self.assertIn('o_dcasa_en_revision', pagina.text)
        self.assertIn(orden.name, pagina.text)
        self.make_jsonrpc_request('/shop/cart/update', {'line_id': linea.id, 'quantity': 7})
        self.url_open('/shop/cart/clear', json={'params': {}})
        self.env.invalidate_all()
        self.assertEqual(linea.exists().product_uom_qty, cantidad)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestCorregirYCobrar(ComprobanteCase):

    def cotizacion(self):
        _partner, _conv, _lead, caso = self.caso_de_persona()
        orden = self.cotizada(caso)
        self.za.za_enviar(caso.id, SALUDO)
        return caso, orden

    def no_se_corrige(self, caso, orden, porque):
        """Ni la Zona ni Brian le cambian los productos, y el total queda igual."""
        total, linea = orden.amount_total, orden.order_line[:1]
        for corregir in (lambda: self.za.za_cotizar(caso.id, self.lineas(self.colchon)),
                         lambda: self.za.za_cotizar(caso.id, self.lineas(self.colchon), orden_id=orden.id),
                         lambda: self.za.za_quitar_linea(caso.id, linea.id)):
            with self.assertRaisesRegex(UserError, porque):
                corregir()
        Brian = self.env['brian.herramientas'].with_user(self.gerencia)
        for nombre, argumentos in (
                ('agregar_linea_cotizacion', {'venta': orden.name, 'producto': self.colchon.default_code}),
                ('quitar_linea_cotizacion', {'venta': orden.name, 'producto': self.cama.default_code}),
                ('poner_precios_de_hoy', {'venta': orden.name})):
            respuesta = Brian.ejecutar(nombre, argumentos)
            self.assertFalse(respuesta['ok'], nombre)
            self.assertRegex(respuesta['error'], porque)
        self.assertEqual((orden.amount_total, orden.order_line[:1]), (total, linea))

    def test_con_el_comprobante_en_caja_no_se_corrige_y_al_rechazarlo_si(self):
        caso, orden = self.cotizacion()
        comprobante = self.a_caja(caso, self.del_cliente_con_comprobante(caso), orden)
        self.no_se_corrige(caso, orden, EN_CAJA)
        otra = self.za.za_cotizar(caso.id, self.lineas(self.colchon), nueva=True)
        self.assertNotEqual(otra['id'], orden.id, 'para otra compra se arma otra cotización')
        comprobante.sudo().estado = 'rechazado'
        datos = self.za.za_cotizar(caso.id, self.lineas(self.colchon), orden_id=orden.id)
        self.assertEqual([ln['producto_id'] for ln in datos['lineas']], self.colchon.ids)

    def test_con_un_pago_en_curso_no_se_corrige(self):
        caso, orden = self.cotizacion()
        abrir_pago(self.env, orden)
        self.no_se_corrige(caso, orden, EN_PAGO)

    def test_los_dos_lados_toman_el_candado(self):
        caso, orden = self.cotizacion()
        canje = self.premio_pedido(orden)
        tomadas, original = [], type(orden)._dcasa_apartar_para_cobro

        def anotar(ventas):
            tomadas.extend(ventas.ids)
            return original(ventas)

        with patch.object(type(orden), '_dcasa_apartar_para_cobro', anotar):
            for que, hacer in (
                    ('corregir', lambda: self.za.za_cotizar(caso.id, self.lineas(self.cama), orden_id=orden.id)),
                    ('cobrar premio', lambda: self.cobrar_premio(orden, canje)),
                    ('la entrega', lambda: self.env['dcasa.envio.reglas']._tocable(orden)),
                    ('el comprobante', lambda: self.a_caja(caso, self.del_cliente_con_comprobante(caso), orden)),
                    ('el pago en línea', lambda: abrir_pago(self.env, orden))):
                tomadas.clear()
                if que == 'el comprobante' and self.env['dcasa.za.caso']._za_metodo_retiro():
                    orden.sudo().carrier_id = self.env['dcasa.za.caso']._za_metodo_retiro()
                hacer()
                self.assertIn(orden.id, tomadas, que)

    def test_el_candado_escribe_en_la_fila(self):
        """Tiene que ser un UPDATE: con ``SELECT … FOR UPDATE`` quien espera sigue con su foto vieja y no se entera."""
        _caso, orden = self.cotizacion()
        self.env.flush_all()
        consultas, original = [], type(self.env.cr).execute

        def anotar(cr, consulta, *args, **kwargs):
            consultas.append(str(consulta))
            return original(cr, consulta, *args, **kwargs)

        with patch.object(type(self.env.cr), 'execute', anotar):
            orden._dcasa_apartar_para_cobro()
        self.assertTrue(any(consulta.startswith('UPDATE sale_order SET') for consulta in consultas), consultas)

    def test_con_el_comprobante_en_caja_no_entra_el_descuento_ni_el_combo_ni_otro_envio(self):
        caso, orden = self.cotizacion()
        self.a_caja(caso, self.del_cliente_con_comprobante(caso), orden)
        total = orden.amount_total
        solicitud = self.env['dcasa.descuento.autorizacion'].sudo().create({
            'order_id': orden.id, 'solicitante_id': self.gerencia.id, 'tipo': 'porcentaje', 'porcentaje': 15,
            'motivo': 'Prueba del cruce', 'total_antes': total})
        venta = orden.sudo()
        for que, hacer in (
                ('descuento', lambda: solicitud._dcasa_aplicar(self.gerencia, 'persona')),
                ('agregar combo', lambda: venta.dcasa_combo_agregar(self.cama.id, self.colchon.id)),
                ('cambiar combo', lambda: venta.dcasa_combo_cambiar(venta.order_line[:1].id)),
                ('quitar combo', lambda: venta.dcasa_combo_quitar(venta.order_line[:1].id))):
            with self.subTest(que), self.assertRaisesRegex(UserError, EN_CAJA):
                hacer()
        self.assertEqual(venta._dcasa_ubic_no_recalcular(), 'caja', 'marcar la casa no cambia el envío')
        venta._dcasa_ubic_nota_sin_recalcular({}, 'caja')
        self.assertIn(EN_CAJA, venta.message_ids[0].body)
        self.assertEqual(venta.amount_total, total)

    def premio_pedido(self, orden):
        """El cliente de esta cotización pidió un premio de $10 y trae el código a la tienda."""
        parche = parche_de_reglas_de_prueba()   # de fábrica el programa de puntos no tiene cifras
        parche.start()
        self.addCleanup(parche.stop)
        socio = orden.partner_id.commercial_partner_id
        self.env['dcasa.movimiento'].sudo()._asentar(socio, 'ajuste', 1500, 'test', motivo='Saldo de prueba')
        return self.env['dcasa.canje'].sudo()._pedir(socio, premio_de_prueba(self.env, 10))

    def cobrar_premio(self, orden, canje):
        self.env['dcasa.cobrar.premio.wizard'].with_user(self.gerencia).create({
            'order_id': orden.id, 'codigo': canje.codigo}).action_confirmar()

    def test_cobrar_premio_espera_a_caja_y_el_codigo_sigue_sirviendo(self):
        caso, orden = self.cotizacion()
        canje, total = self.premio_pedido(orden), orden.amount_total
        comprobante = self.a_caja(caso, self.del_cliente_con_comprobante(caso), orden)
        with self.assertRaisesRegex(UserError, EN_CAJA):
            self.cobrar_premio(orden, canje)
        self.assertEqual((orden.amount_total, canje.estado), (total, 'solicitado'))
        comprobante.sudo().estado = 'rechazado'
        self.cobrar_premio(orden, canje)
        self.assertLess(orden.amount_total, total)

    def test_cobrar_premio_no_entra_con_un_pago_en_curso(self):
        _caso, orden = self.cotizacion()
        canje, total = self.premio_pedido(orden), orden.amount_total
        abrir_pago(self.env, orden)
        with self.assertRaisesRegex(UserError, EN_PAGO):
            self.cobrar_premio(orden, canje)
        self.assertEqual((orden.amount_total, canje.estado), (total, 'solicitado'))

    def test_el_premio_no_vence_ni_se_cancela_con_el_comprobante_en_caja(self):
        caso, orden = self.cotizacion()
        canje = self.premio_pedido(orden)
        self.cobrar_premio(orden, canje)
        total = orden.amount_total
        comprobante = self.a_caja(caso, self.del_cliente_con_comprobante(caso), orden)
        canje.expira_en = fields.Datetime.now()
        canje._vencer_codigos()
        with self.assertRaisesRegex(UserError, 'ya está pagando'):
            canje.with_user(self.gerencia).action_cancelar()
        self.assertEqual((canje.estado, orden.amount_total), ('solicitado', total))
        comprobante.sudo().estado = 'rechazado'
        canje._vencer_codigos()
        self.assertEqual(canje.estado, 'vencido', 'si el pago no pasó, vence como siempre')

    def test_el_carrito_no_cambia_los_puntos_con_el_comprobante_en_caja(self):
        caso, orden = self.cotizacion()
        canje = self.premio_pedido(orden)
        self.cobrar_premio(orden, canje)
        self.a_caja(caso, self.del_cliente_con_comprobante(caso), orden)
        for cambiar in (orden.sudo()._dcasa_quitar_puntos_web, orden.sudo()._dcasa_exigir_puntos_sin_comprobante):
            with self.assertRaisesRegex(UserError, 'revisando tu comprobante'):
                cambiar()
        self.assertEqual(canje.estado, 'solicitado')

    def a_mano(self, orden):
        """Lo que una persona hace con las líneas en la pantalla de Ventas."""
        orden = orden.with_user(self.gerencia)
        linea = orden.order_line[:1]
        return (lambda: linea.write({'product_uom_qty': linea.product_uom_qty + 1}),
                lambda: linea.write({'price_unit': 1.0}),
                lambda: orden.write({'order_line': [Command.create({'product_id': self.colchon.id})]}),
                lambda: orden.write({'order_line': [Command.delete(linea.id)]}))

    def test_a_mano_en_ventas_tampoco_con_el_comprobante_en_caja(self):
        caso, orden = self.cotizacion()
        comprobante = self.a_caja(caso, self.del_cliente_con_comprobante(caso), orden)
        total = orden.amount_total
        for cambiar in self.a_mano(orden):
            with self.assertRaisesRegex(UserError, EN_CAJA):
                cambiar()
        orden.with_user(self.gerencia).order_line[:1].write({'name': 'Con otra descripción'})
        orden.with_user(self.gerencia).write({'order_line': [Command.create(
            {'display_type': 'line_note', 'name': 'Una nota'})]})
        self.assertEqual(orden.amount_total, total)
        self.assertRegex(orden.dcasa_aviso_cobro, EN_CAJA)
        comprobante.sudo().estado = 'rechazado'
        self.a_mano(orden)[0]()
        self.assertGreater(orden.amount_total, total)

    def test_el_envio_a_mano_tampoco_y_el_aviso_no_sale_en_una_nueva(self):
        caso, orden = self.cotizacion()
        self.a_caja(caso, self.del_cliente_con_comprobante(caso), orden)
        envio = self.env['delivery.carrier'].sudo().search([], limit=1)
        with self.assertRaisesRegex(UserError, EN_CAJA):
            orden.with_user(self.gerencia).set_delivery_line(envio, 5.0)
        nueva = self.env['sale.order'].with_user(self.gerencia).new({'partner_id': orden.partner_id.id})
        self.assertFalse(nueva.dcasa_aviso_cobro)

    def test_un_carrito_web_con_el_comprobante_en_caja_se_confirma_con_su_premio_y_su_precio(self):
        """Caja solo valida una venta confirmada y con factura: confirmar no puede chocar con el freno ni recalcular."""
        caso, orden = self.cotizacion()
        canje = self.premio_pedido(orden)
        self.cobrar_premio(orden, canje)
        self.a_caja(caso, self.del_cliente_con_comprobante(caso), orden)
        orden.sudo().write({'website_id': self.env.ref('website.default_website').id, 'state': 'draft'})
        productos = orden.order_line.product_id.product_tmpl_id
        self.env['product.pricelist.item'].sudo().create({
            'pricelist_id': (orden.pricelist_id or self.env['product.pricelist'].sudo().search([], limit=1)).id,
            'applied_on': '1_product', 'product_tmpl_id': productos[:1].id, 'compute_price': 'fixed',
            'fixed_price': 1.0, 'dcasa_impulso_diaria': True})
        total, premio = orden.amount_total, orden._dcasa_lineas_premio()
        aviso = orden.sudo()._cart_update_line_quantity(premio.id, 0)
        self.assertIn('revisando tu comprobante', aviso['warning'])
        with self.assertRaisesRegex(UserError, 'revisando tu comprobante'):
            premio.sudo().unlink()
        self.assertFalse(orden.sudo()._dcasa_limpiar_premios_web())
        orden.with_user(self.gerencia).action_confirm()
        self.assertEqual((orden.state, orden.amount_total, canje.estado), ('sale', total, 'entregado'))

    def carrito_en_caja(self):
        caso, orden = self.cotizacion()
        web = self.env.ref('website.default_website')
        orden.sudo().write({'website_id': web.id, 'state': 'draft'})
        return web, orden, self.a_caja(caso, self.del_cliente_con_comprobante(caso), orden)

    def test_el_cliente_no_cambia_su_carrito_con_el_comprobante_en_caja_y_vuelve_si_lo_rechazan(self):
        web, orden, comprobante = self.carrito_en_caja()
        total = orden.amount_total
        with MockRequest(web.env, website=web) as peticion:
            peticion.session['sale_order_id'] = orden.id
            for _vez in range(2):
                self.assertFalse(web._get_and_cache_current_cart())
            self.assertEqual(web._dcasa_compra_en_revision(), orden)
            self.assertFalse(orden._can_be_edited_on_portal())
            nuevo = web._create_cart()
            self.assertNotEqual(nuevo, orden, 'lo que agregue va en una compra nueva')
            self.assertEqual(web._get_and_cache_current_cart(), nuevo)
            self.assertEqual(web._dcasa_compra_en_revision(), orden, 'el aviso sigue')
            peticion.session['sale_order_id'] = False
            comprobante.sudo().estado = 'rechazado'
            self.assertEqual(web._get_and_cache_current_cart(), orden)
            self.assertFalse(web._dcasa_compra_en_revision())
        self.assertTrue(orden._can_be_edited_on_portal())
        self.assertEqual(orden.amount_total, total)

    def test_al_entrar_con_su_cuenta_tampoco_se_recalcula_ese_carrito(self):
        web, orden, _comprobante = self.carrito_en_caja()
        usuario = self.env['res.users'].sudo().with_context(no_reset_password=True).create({
            'name': 'Con cuenta', 'login': 'con.cuenta', 'partner_id': orden.partner_id.id,
            'group_ids': [Command.set(self.env.ref('base.group_portal').ids)]})
        web = web.with_user(usuario)
        linea = orden.order_line[:1].sudo()
        linea.price_unit += 5       # un precio puesto a mano: si Odoo recalcula, se pierde
        total = orden.amount_total
        with MockRequest(web.env, website=web), \
                patch.object(type(orden), '_verify_cart', side_effect=AssertionError('no se toca')):
            self.assertFalse(web._get_and_cache_current_cart())
            self.assertFalse(web._get_and_cache_current_cart())
            self.assertEqual(web._dcasa_compra_en_revision(), orden)
        self.assertEqual(orden.amount_total, total)

    def test_a_mano_un_pago_andando_frena_y_uno_a_medias_solo_avisa(self):
        _caso, orden = self.cotizacion()
        self.assertFalse(orden.dcasa_aviso_cobro)
        pago = abrir_pago(self.env, orden)
        orden.invalidate_recordset(['dcasa_aviso_cobro'])
        self.assertIn('abrió un pago', orden.dcasa_aviso_cobro)
        self.a_mano(orden)[0]()
        pago.state = 'pending'
        with self.assertRaisesRegex(UserError, EN_PAGO):
            self.a_mano(orden)[0]()
        pago.provider_id = self.env.ref('payment.payment_provider_transfer')
        self.a_mano(orden)[0]()     # una transferencia por llegar no frena: todavía no ha pagado


@unittest.skipUnless(os.environ.get('DCASA_PRUEBA_CONCURRENCIA'),
                     'Opt-in: escribe datos de verdad. Se corre con DCASA_PRUEBA_CONCURRENCIA=1')
@tagged('post_install', '-at_install')
class TestCandadoReal(BaseCase):
    """La segunda petición empieza su foto ANTES de que termine la primera: tiene que chocar (Odoo la repite) y, al
    repetirse, ver lo que hizo la otra."""

    def setUp(self):
        super().setUp()
        self.registry = Registry(get_db_name())
        self.addCleanup(self._limpiar)
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            self.cliente_id = env['res.partner'].create({'name': 'Cliente Cruce Real'}).id
            producto = env['product.product'].create({
                'name': 'Servicio cruce real', 'default_code': 'CRUCE-REAL', 'type': 'service', 'list_price': 10.0})
            self.producto_id = producto.id
            orden = env['sale.order'].create({
                'partner_id': self.cliente_id,
                'order_line': [Command.create({'product_id': producto.id, 'product_uom_qty': 1})]})
            self.orden_id, self.numero = orden.id, orden.name
            chat = env['dcasa.conversacion'].create({
                'canal': 'whatsapp_qr', 'id_externo': '50760009999', 'partner_id': self.cliente_id})
            foto = env['ir.attachment'].create({
                'name': 'pago.jpg', 'raw': b'\xff\xd8\xffcruce', 'mimetype': 'image/jpeg',
                'dcasa_clase': 'comprobante'})
            mensaje = env['dcasa.mensaje'].create({
                'conversacion_id': chat.id, 'id_mensaje': 'wamid.cruce.real', 'direccion': 'entrante',
                'autor': 'cliente', 'tipo': 'mensaje', 'texto': 'pago', 'estado_envio': 'recibido',
                'ts': fields.Datetime.now(), 'adjunto_ids': [Command.set(foto.ids)]})
            self.chat_id, self.mensaje_id = chat.id, mensaje.id

    def _limpiar(self):
        with self.registry.cursor() as cr:
            cr.execute('DELETE FROM dcasa_za_comprobante WHERE orden_id = %s', [self.orden_id])
            cr.execute('DELETE FROM payment_transaction WHERE reference = %s', [f'CRUCE-{self.orden_id}'])
            env = api.Environment(cr, SUPERUSER_ID, {})
            env['sale.order'].browse(self.orden_id).unlink()
            for modelo, id_ in (('dcasa.mensaje', self.mensaje_id), ('dcasa.conversacion', self.chat_id),
                                ('product.product', self.producto_id), ('res.partner', self.cliente_id)):
                try:
                    with mute_logger('odoo.sql_db'), cr.savepoint():
                        env[modelo].browse(id_).exists().unlink()
                except Exception:  # noqa: BLE001 - limpiar es de mejor esfuerzo
                    pass

    def _corregir(self, env):
        return env['brian.herramientas'].with_context(**{CLAVE_REPETIR: True}).ejecutar(
            'agregar_linea_cotizacion', {'venta': self.numero, 'producto': 'CRUCE-REAL'}, canal='mcp')

    def _juan(self, env):
        """El asistente corrige la misma cotización porque el cliente cambió su pedido."""
        orden, _igual, corregida, rechazo = env['brian.herramientas']._j_orden_para_cotizar(
            env['dcasa.conversacion'].browse(self.chat_id), [(env['product.product'].browse(self.producto_id), 3)],
            self.numero, None)
        return rechazo or {'corregida': corregida, 'orden': orden.id}

    def _entrega(self, env):
        env['dcasa.envio.reglas']._tocable(env['sale.order'].browse(self.orden_id))

    def _comprobante(self, env):
        env['dcasa.comprobante.reglas']._mandar(
            env['sale.order'].browse(self.orden_id), env['dcasa.mensaje'].browse(self.mensaje_id),
            env['dcasa.conversacion'].browse(self.chat_id), 'yappy', env.user, 'conversaciones')

    def _pago(self, env):
        abrir_pago(env, env['sale.order'].browse(self.orden_id))

    def _a_la_vez(self, primero, segundo):
        """Corre los dos cruzados, comprueba el choque y devuelve lo que da el segundo al repetirse."""
        with self.registry.cursor() as cr_a, self.registry.cursor() as cr_b:
            cr_b.execute('SELECT 1 FROM sale_order WHERE id = %s', [self.orden_id])   # aquí empieza la foto de B
            env_a = api.Environment(cr_a, SUPERUSER_ID, {})
            primero(env_a)
            env_a.flush_all()
            cr_a.commit()
            with mute_logger('odoo.sql_db'), self.assertRaises(PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                segundo(api.Environment(cr_b, SUPERUSER_ID, {}))
            cr_b.rollback()
            env_b = api.Environment(cr_b, SUPERUSER_ID, {})
            resultado = segundo(env_b)
            env_b.flush_all()
            cr_b.commit()
            return resultado

    def _montos(self):
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            orden = env['sale.order'].browse(self.orden_id)
            comprobantes = env['dcasa.za.comprobante'].search([('orden_id', '=', orden.id)])
            return orden.amount_total, comprobantes.mapped('monto_esperado') + orden.transaction_ids.mapped('amount')

    def test_entra_el_comprobante_y_alguien_corrige(self):
        self.assertRegex(self._a_la_vez(self._comprobante, self._corregir)['error'], EN_CAJA)
        total, cobrado = self._montos()
        self.assertEqual(cobrado, [total])

    def test_se_abre_el_pago_y_alguien_corrige(self):
        self.assertRegex(self._a_la_vez(self._pago, self._corregir)['error'], EN_PAGO)
        total, cobrado = self._montos()
        self.assertEqual(cobrado, [total])

    def test_entra_el_comprobante_y_alguien_cambia_la_entrega(self):
        with self.assertRaisesRegex(UserError, EN_CAJA):
            self._a_la_vez(self._comprobante, self._entrega)

    def test_entra_el_comprobante_y_juan_corrige(self):
        self.assertEqual(self._a_la_vez(self._comprobante, self._juan)['motivo'], 'se_esta_pagando')
        total, cobrado = self._montos()
        self.assertEqual(cobrado, [total])

    def test_se_abre_el_pago_y_juan_corrige(self):
        self.assertEqual(self._a_la_vez(self._pago, self._juan)['motivo'], 'se_esta_pagando')
        total, cobrado = self._montos()
        self.assertEqual(cobrado, [total])

    def test_juan_corrige_y_entra_el_comprobante(self):
        self._se_cobra_lo_corregido(self._comprobante, self._juan)

    def test_juan_corrige_y_se_abre_el_pago(self):
        self._se_cobra_lo_corregido(self._pago, self._juan)

    def _se_cobra_lo_corregido(self, cobrar, corregir=None):
        antes, _nada = self._montos()
        self._a_la_vez(corregir or self._corregir, cobrar)
        total, cobrado = self._montos()
        self.assertGreater(total, antes)
        self.assertEqual(cobrado, [total], 'se cobra el total ya corregido')

    def test_alguien_corrige_y_entra_el_comprobante(self):
        self._se_cobra_lo_corregido(self._comprobante)

    def test_alguien_corrige_y_se_abre_el_pago(self):
        self._se_cobra_lo_corregido(self._pago)
