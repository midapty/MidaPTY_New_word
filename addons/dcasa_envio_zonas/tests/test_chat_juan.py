"""Juan y su enlace de pago con las tarifas por provincia: el precio sale de la misma cuenta de la tienda web y quien
marca su casa puede pagar (2026-12-31)."""
from unittest.mock import patch

from freezegun import freeze_time

from odoo import Command
from odoo.addons.dcasa_conversaciones.tests.test_api import ApiCase
from odoo.addons.dcasa_envios.tests.common import importar
from odoo.addons.dcasa_zona_ataque.tests.common import AHORA
from odoo.addons.dcasa_zona_ataque.tests.test_compra_cliente import CompraCase
from odoo.tests import new_test_user, tagged


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestJuanPorProvincia(CompraCase):

    def setUp(self):
        super().setUp()
        self.sitio = self.env['website'].sudo().search([('company_id', '=', self.env.company.id)], limit=1)
        self.provincias = {p.name: p for p in self.env['website']._dcasa_zonas_provincias()}
        self.sitio.write({'dcasa_zonas_activo': True, 'dcasa_zonas_empresa': 'EMPRESA ZETA',
                          'dcasa_flete_activo': False})
        self.Tarifa = self.env['dcasa.envio.zona.tarifa'].sudo()
        self.Tarifa.search([]).unlink()
        self.env['dcasa.envio.no.vamos'].sudo().search([]).active = False
        self.env['dcasa.envio.tarifa'].sudo().search([]).write({'aprobada': False}) \
            if 'aprobada' in self.env['dcasa.envio.tarifa']._fields else None
        self.producto.product_tmpl_id.sudo().dcasa_envio_parte = 5
        self.env['dcasa.juan.ajustes'].sudo().obtener().cotizar_envios = True
        self.orden.sudo().action_cancel()
        self.conv.sudo().asignada_a = False
        self.orden = self.env['sale.order'].with_user(self.juan).sudo().create({
            'partner_id': self.cliente.id, 'user_id': False,
            'origin': f'Conversación {self.conv.name or self.conv.id_externo}',
            'order_line': [Command.create({'product_id': self.producto.id, 'product_uom_qty': 1})]})
        self.orden.state = 'sent'
        self.vaciar()
        formas = patch.object(type(self.env['brian.herramientas']), '_j_formas_de_pago', return_value=['Yappy'])
        formas.start()
        self.addCleanup(formas.stop)

    def tarifa(self, servicio, provincia, distrito='', precio=9.0, **extra):
        return self.Tarifa.create({'servicio': servicio, 'state_id': self.provincias[provincia].id,
                                   'distrito': distrito, 'precio': precio, **extra})

    def juan_usa(self, herramienta, **argumentos):
        r = self.env['brian.herramientas'].with_user(self.juan).with_context(
            juan_conversacion_id=self.conv.id).ejecutar(f'juan_{herramienta}', argumentos)
        self.assertTrue(r.get('ok'), r)
        return r['datos']

    def enlace(self):
        r = self.juan_usa('enlace_de_pago')
        self.assertTrue(r['enviado'], r)
        return self.env['dcasa.compra.enlace'].sudo().search([('orden_id', '=', self.orden.id)]).with_user(
            self.env.ref('base.public_user')).sudo()

    def lineas(self):
        return self.orden._dcasa_envio_lineas()

    # --- cotizar_envio -----------------------------------------------------------------------------------------------

    def test_con_el_envio_en_el_precio_lo_dice_y_no_pasa_a_una_persona(self):
        self.tarifa('mensajeria', 'Chiriquí', 'David')
        for texto in ('David, Chiriquí', 'David', 'para David', 'David de Chiriquí', 'David, Panamá'):
            r = self.juan_usa('cotizar_envio', lugar=texto)
            self.assertEqual(r['estado'], 'precio', (texto, r))
            self.assertIn('ya va incluido en el precio', r['frase_para_el_cliente'])
            self.assertTrue(r['respaldo_envio']['lugares'][0]['gratis'])
            self.assertIn('enlace_de_pago', r['instruccion'])

    def test_con_diferencia_dice_lo_que_paga_y_escoge_el_mas_barato(self):
        self.sitio.write({'dcasa_zonas_sin_diferencia': False, 'dcasa_zonas_absorbe': 0,
                          'dcasa_zonas_absorbe_propio': 0})
        self.tarifa('propio', 'Chiriquí', precio=20)
        self.tarifa('mensajeria', 'Chiriquí', precio=9)
        r = self.juan_usa('cotizar_envio', lugar='Boquete, Chiriquí')
        self.assertIn('cuesta $4.', r['frase_para_el_cliente'])
        self.assertEqual(r['respaldo_envio']['lugares'][0]['normal'], 4)

    def test_no_adivina_la_provincia_ni_da_precio_donde_no_hay(self):
        self.tarifa('propio', 'Panamá', 'Santa Ana Zeta')
        self.tarifa('propio', 'Los Santos', 'Santa Ana Zeta')
        self.assertEqual(self.juan_usa('cotizar_envio', lugar='Santa Ana Zeta')['estado'], 'falta_provincia')
        self.assertEqual(self.juan_usa('cotizar_envio', lugar='Santa Ana Zeta, Los Santos')['estado'], 'precio')
        self.tarifa('propio', 'Darién', estado='no', precio=0)
        r = self.juan_usa('cotizar_envio', lugar='Metetí, Darién')
        self.assertEqual(r['estado'], 'sin_cobertura')
        self.assertNotIn('$', r['frase_para_el_cliente'])
        self.assertNotEqual(self.juan_usa('cotizar_envio', lugar='Chitré, Herrera')['estado'], 'sin_cobertura')

    def test_a_donde_no_vamos_manda_sobre_la_tarifa(self):
        self.env['dcasa.envio.no.vamos'].sudo().with_context(active_test=False).search([]).unlink()
        self.env['dcasa.envio.no.vamos'].sudo()._poner_los_de_la_tienda()
        self.tarifa('propio', 'Panamá')
        self.tarifa('mensajeria', 'Darién', 'Meteti')
        for lugar in ('Metetí', 'Metetí, Darién', 'Contadora', 'Isla Contadora, Panamá', 'Taboga, Panamá'):
            with self.subTest(lugar=lugar):
                r = self.juan_usa('cotizar_envio', lugar=lugar)
                self.assertEqual(r['estado'], 'no_vamos')
                self.assertNotIn('$', r['frase_para_el_cliente'])
        self.assertEqual(self.juan_usa('cotizar_envio', lugar='Bethania, Panamá')['estado'], 'precio')

    def test_la_provincia_mas_larga_manda(self):
        Juan = self.env['brian.herramientas']
        for texto, provincia, lugares in (
                ('Arraiján Panamá Oeste', 'Panamá Oeste', ['arraijan']),
                ('Santiago de Veraguas', 'Veraguas', ['santiago']),
                ('Chiriquí', 'Chiriquí', []), ('Los Santos', 'Los Santos', [])):
            hallada, resto, _no = Juan._j_zona_de_un_texto(texto)
            self.assertEqual((hallada.name, resto), (provincia, lugares), texto)

    def test_sin_cotizacion_solo_promete_si_todo_lo_trae(self):
        self.tarifa('propio', 'Chiriquí')
        self.orden.action_cancel()
        Juan = type(self.env['brian.herramientas'])
        for sin_envio, estado in (([], 'precio'), (['COSA ZETA'], 'precio'), (None, 'falta_producto')):
            with patch.object(Juan, '_j_productos_sin_el_envio', lambda *a, s=sin_envio: s):
                r = self.juan_usa('cotizar_envio', lugar='David, Chiriquí')
            self.assertEqual(r['estado'], estado)
            self.assertEqual('menos en: COSA ZETA' in r['frase_para_el_cliente'], bool(sin_envio))

    def test_los_productos_sin_el_envio_se_nombran_si_son_pocos(self):
        Juan, Plantilla = self.env['brian.herramientas'], self.env['product.template'].sudo()
        Plantilla.search([('is_published', '=', True)]).is_published = False
        cosas = Plantilla.create([{'name': f'COSA {n}', 'list_price': 20, 'type': 'consu', 'is_published': True,
                                   'dcasa_envio_parte': 0 if n < 2 else 5} for n in range(8)])
        self.assertEqual(sorted(Juan._j_productos_sin_el_envio(self.sitio)), ['COSA 0', 'COSA 1'])
        cosas[2:5].dcasa_envio_parte = 0
        self.assertIsNone(Juan._j_productos_sin_el_envio(self.sitio))
        cosas.dcasa_envio_parte = 5
        self.sitio.dcasa_zonas_sin_diferencia = False
        self.assertIsNone(Juan._j_productos_sin_el_envio(self.sitio))

    def test_apagado_todo_sigue_como_antes(self):
        self.tarifa('propio', 'Chiriquí')
        self.sitio.dcasa_zonas_activo = False
        estado = self.juan_usa('cotizar_envio', lugar='David, Chiriquí')['estado']
        self.assertNotIn(estado, ('precio', 'falta_producto'))
        self.enlace()
        self.assertFalse(self.orden.dcasa_zona_del_chat)

    # --- El enlace de pago -------------------------------------------------------------------------------------------

    def test_marca_su_casa_y_puede_pagar(self):
        for provincia in self.provincias:
            self.tarifa('mensajeria', provincia)
        compra = self.enlace()
        self.assertTrue(self.orden.dcasa_zona_del_chat)
        r = self.escribe(compra, nombre='Rosa María Prueba', cedula='8 765 1234', correo='rosa.prueba@example.com')
        self.assertTrue(r['ok'], r['errores'])
        antes = self.orden.amount_total
        self.marcar(compra)
        estado = compra._como_lo_ve()
        self.assertTrue(estado['puede_pagar'], estado)
        self.assertEqual(estado['entrega']['precio'], 'Ya va en el precio')
        self.assertEqual(self.orden.amount_total, antes)
        self.assertTrue(self.orden.carrier_id.dcasa_zona_mensajeria)
        self.assertFalse(self.orden._dcasa_flete_bloqueo())
        self.assertTrue(compra._pagar({'huella': estado['huella']})['ok'])

    def test_con_diferencia_la_ve_antes_de_pagar_y_si_cambia_la_casa_se_calcula_otra_vez(self):
        self.sitio.write({'dcasa_zonas_sin_diferencia': False, 'dcasa_zonas_absorbe': 0,
                          'dcasa_zonas_absorbe_propio': 0})
        for provincia in self.provincias:
            self.tarifa('mensajeria', provincia)
        compra = self.enlace()
        self.escribe(compra, nombre='Rosa María Prueba', cedula='8 765 1234', correo='rosa.prueba@example.com')
        self.marcar(compra)
        self.assertEqual(self.lineas().price_unit, 4)
        self.assertTrue(compra._como_lo_ve()['puede_pagar'])
        # Cambió la tarifa: no paga con el envío viejo; al marcar otra vez, queda al día.
        self.Tarifa.search([]).write({'precio': 12})
        self.assertFalse(compra._como_lo_ve()['puede_pagar'])
        self.marcar(compra)
        self.assertEqual(self.lineas().price_unit, 7)
        self.assertTrue(compra._como_lo_ve()['puede_pagar'])

    def test_donde_no_hay_tarifa_no_paga_y_le_avisa_a_una_persona(self):
        compra = self.enlace()
        self.escribe(compra, nombre='Rosa María Prueba', cedula='8 765 1234', correo='rosa.prueba@example.com')
        self.marcar(compra)
        self.assertFalse(compra._como_lo_ve()['puede_pagar'])
        self.assertTrue(self.tareas())

    def test_si_la_sigue_una_persona_puede_cobrarla_como_siempre(self):
        self.tarifa('propio', 'Chiriquí')
        compra = self.enlace()
        self.assertIn('entrega', compra._faltan(), 'el enlace de Juan no deja pagar sin decir la entrega')
        self.assertFalse(self.orden._dcasa_flete_bloqueo())
        self.orden.with_user(self.vendedora).sudo().set_delivery_line(self.env['delivery.carrier'].sudo().search(
            [('dcasa_por_cotizar', '=', True)], limit=1), 0)
        self.assertTrue(self.lineas().dcasa_envio_a_mano)
        self.assertFalse(self.orden._dcasa_flete_bloqueo(), 'el envío de cortesía de una persona se respeta')

    def test_lo_que_cobra_una_persona_no_cambia(self):
        self.tarifa('propio', 'Chiriquí')
        otra = self.orden.copy()
        self.assertFalse(otra._dcasa_zona_sitio())
        self.assertFalse(otra._dcasa_zona_opciones())


@tagged('post_install', '-at_install')
class TestChatDeLaTiendaPorProvincia(ApiCase):
    """El chat de la web dice el envío igual que el carrito, por escrito y con «Usar mi ubicación»."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        importar(cls.env, new_test_user(
            cls.env, login='ger_zona_tienda', name='Gerencia Zona Tienda',
            groups='base.group_user,dcasa_base.group_gerencia'))
        cls.sitio = cls.env['website'].sudo().search([('company_id', '=', cls.env.company.id)], limit=1)
        cls.sitio.write({'dcasa_zonas_activo': True, 'dcasa_zonas_empresa': 'EMPRESA ZETA'})
        cls.env['dcasa.juan.ajustes'].sudo().obtener().cotizar_envios = True
        cls.env['dcasa.envio.zona.tarifa'].sudo().search([]).unlink()
        cls.panama = cls.env.ref('base.pa').sudo().state_ids.filtered(lambda e: e.name == 'Panamá')
        cls.env['dcasa.envio.zona.tarifa'].sudo().create(
            {'servicio': 'propio', 'state_id': cls.panama.id, 'precio': 8.0})
        cls.con, cls.sin = cls.env['product.product'].sudo().create([
            {'name': f'COSA {n}', 'list_price': 30, 'type': 'consu', 'is_published': True, 'dcasa_envio_parte': parte}
            for n, parte in (('CON', 8), ('SIN', 0))])
        cls.punto = cls.env['dcasa.envio.lugar'].sudo().search(
            [('dist', '=', 'San Miguelito'), ('lat', '!=', False)], limit=1)

    def cotizar(self, producto=None, **argumentos):
        r = self.post('herramienta', {
            'nombre': 'cotizar_envio', 'origen': 'tienda', 'argumentos': argumentos,
            **({'productos': [{'producto_id': producto.id, 'cantidad': 1}]} if producto else {})})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()['resultado']

    def test_por_escrito_y_con_la_ubicacion_dice_lo_del_carrito(self):
        self.assertTrue(self.punto)
        antes = self.env['sale.order'].search_count([])
        for argumentos in ({'lugar': 'San Miguelito'}, {'lat': self.punto.lat, 'lon': self.punto.lon}):
            con = self.cotizar(self.con, **argumentos)
            self.assertEqual(con['estado'], 'precio', con)
            self.assertIn('ya va incluido en el precio', con['frase_para_el_cliente'])
            self.assertIn('San Miguelito', con['frase_para_el_cliente'])
            self.assertNotIn('enlace_de_pago', con['instruccion'])
            sin = self.cotizar(self.sin, **argumentos)
            self.assertIn('cuesta $8.', sin['frase_para_el_cliente'])
            self.assertNotIn('vendedora', con['frase_para_el_cliente'] + sin['frase_para_el_cliente'])
        self.assertTrue(con['por_ubicacion'])
        self.assertNotIn(str(self.punto.lat), str(con))
        self.assertEqual(self.env['sale.order'].search_count([]), antes)

    def test_lo_que_mande_mal_la_pagina_se_ignora(self):
        for productos in ('x', [1, {'producto_id': True, 'cantidad': 1}, {'producto_id': 999999999, 'cantidad': 1}]):
            r = self.post('herramienta', {'nombre': 'cotizar_envio', 'origen': 'tienda', 'productos': productos,
                                          'argumentos': {'lugar': 'San Miguelito'}})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertIn(r.json()['resultado']['estado'], ('precio', 'falta_producto'))

    def test_apagado_sigue_como_antes(self):
        self.sitio.dcasa_zonas_activo = False
        r = self.cotizar(self.con, lat=self.punto.lat, lon=self.punto.lon)
        self.assertNotIn('ya va incluido', r['frase_para_el_cliente'])
