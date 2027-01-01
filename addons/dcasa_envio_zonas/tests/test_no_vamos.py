"""«A dónde no vamos» (models/no_vamos.py): Darién y las islas, con cualquiera que reparta (dueño, 2026-12-31)."""
from unittest.mock import patch

from lxml import html

from odoo.addons.website_dcasa.tests.test_plazo_entrega import PlazoEnLaTienda
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from .test_envio_zonas import ZonasDatos


@tagged('post_install', '-at_install')
class TestNoVamos(ZonasDatos, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_plazo()
        cls.preparar_zonas()
        cls.NoVamos = cls.env['dcasa.envio.no.vamos']
        cls.NoVamos.with_context(active_test=False).search([]).unlink()
        for provincia, distrito in (('Darién', 'Meteti'), ('Bocas del Toro', 'Bocas del Toro'),
                                    ('Bocas del Toro', 'Almirante'), ('Colón', 'Isla Grande'), ('Panamá', 'Taboga'),
                                    ('Darién', 'Santa Fe'), ('Veraguas', 'Santa Fe'), ('Los Santos', 'San Miguel')):
            for servicio in ('mensajeria', 'agencia'):
                cls.Tarifa.create({'servicio': servicio, 'state_id': cls.provincias[provincia].id,
                                   'distrito': distrito, 'precio': 9})
        cls.reglas = cls.NoVamos._poner_los_de_la_tienda()

    def entregas(self, provincia, ciudad):
        orden = self.orden_web(cliente=self.cliente_de(provincia, ciudad))
        return orden, orden._get_delivery_methods().filtered(lambda m: m._dcasa_zona_servicio())

    def test_darien_y_las_islas_no_se_ofrecen_ni_se_pagan(self):
        for provincia, ciudad in (('Darién', 'Meteti'), ('Darién', 'Cualquier pueblo'), ('Colón', 'Isla Grande'),
                                  ('Bocas del Toro', 'Bocas del Toro'), ('Bocas del Toro', 'Isla Colón'),
                                  ('Panamá', 'Taboga'), ('Panamá', 'ISLA CONTADORA'), ('Panamá', 'Contadora'),
                                  ('Panamá', 'Islas de las Perlas'), ('Panamá', 'Darién'), ('Guna Yala', 'Cartí')):
            with self.subTest(ciudad=ciudad):
                orden, metodos = self.entregas(provincia, ciudad)
                self.assertFalse(metodos)
                self.assertTrue(orden._dcasa_zona_nadie_llega(orden._get_delivery_methods()))
                self.assertEqual(orden._dcasa_flete_bloqueo(), 'sin_envio')
                self.assertIn('por ahora no llegamos hasta', orden._dcasa_flete_mensaje('sin_envio'))
                for metodo in (self.domicilio, self.mensajeria, self.agencia):     # puesto a la fuerza
                    orden.set_delivery_line(metodo, 0)
                    self.assertEqual(orden._dcasa_flete_bloqueo(), 'sin_cobertura')
                    with self.assertRaises(ValidationError):
                        orden._check_cart_is_ready_to_be_paid()

    def test_lo_demas_sigue_igual(self):
        for provincia, ciudad in (('Panamá', 'Ciudad de prueba'), ('Chiriquí', 'Barú'), ('Veraguas', 'Santa Fe'),
                                  ('Bocas del Toro', 'Almirante'), ('Los Santos', 'San Miguel'),
                                  ('Panamá', 'San Miguelito')):
            with self.subTest(ciudad=ciudad):
                self.assertTrue(self.entregas(provincia, ciudad)[1])

    def test_el_lugar_mas_preciso_manda(self):
        """El distrito Bocas del Toro queda fuera por su isla, pero Almirante (con tarifa) no."""
        bocas = self.provincias['Bocas del Toro']
        self.assertEqual(self.NoVamos._veta(bocas, 'Almirante', 'Bocas del Toro'), '')
        self.assertEqual(self.NoVamos._veta(bocas, 'Bastimentos', 'Almirante'), 'Bastimentos')

    def test_pegar_otra_vez_la_lista_no_lo_vuelve_a_ofrecer(self):
        self.env['dcasa.envio.zona.cargar']._guardar('mensajeria', 'colon', 'Darién; Yaviza; 9.44; 3 días')
        self.assertFalse(self.entregas('Darién', 'Yaviza')[1])
        self.assertNotIn(('Yaviza', 'Darién'), self.Tarifa._lugares_de_mensajeria('colon'))
        self.assertIn(('Almirante', 'Bocas del Toro'), self.Tarifa._lugares_de_mensajeria('colon'))

    def test_archivar_la_regla_devuelve_la_entrega(self):
        self.reglas.filtered(lambda r: r.state_id.name == 'Darién').active = False
        self.assertEqual(self.entregas('Darién', 'Meteti')[1], self.domicilio | self.mensajeria)

    def test_la_lista_de_la_tienda_se_pone_una_sola_vez(self):
        self.assertIn('Todas las islas', self.reglas.mapped('name'))
        self.reglas.active = False
        self.assertFalse(self.NoVamos._poner_los_de_la_tienda())

    def test_sin_repetidos_y_solo_gerencia(self):
        colon = self.provincias['Colón'].id
        with self.assertRaises(ValidationError):
            self.NoVamos.create({'alcance': 'provincia'})
        with self.assertRaises(ValidationError):
            self.NoVamos.create({'alcance': 'lugar', 'state_id': colon, 'lugar': ' '})
        self.NoVamos.create({'alcance': 'lugar', 'state_id': colon, 'lugar': 'Portobelo'})
        with self.assertRaises(ValidationError):
            self.NoVamos.create({'alcance': 'lugar', 'state_id': colon, 'lugar': 'PORTOBELO'})
        with self.assertRaises(ValidationError):
            self.NoVamos.create({'alcance': 'islas'})
        with self.assertRaises(AccessError):
            self.NoVamos.with_user(new_test_user(self.env, 'nv_equipo', groups='base.group_user')).create(
                {'alcance': 'lugar', 'state_id': colon, 'lugar': 'Miramar'})

    def test_una_venta_sin_sitio_tampoco_se_paga(self):
        orden = self.orden_web(self.mensajeria, cliente=self.cliente_de('Darién', 'Meteti'), web=False)
        self.assertEqual(orden._dcasa_zona_sin_cobertura(), 'Darién')
        self.assertEqual(orden._dcasa_flete_bloqueo(), 'sin_cobertura')

    def test_juan_dice_que_no_con_educacion(self):
        for texto in ('Metetí, Darién', 'vivo en Darién', 'Meteti', 'la provincia de Darién', 'isla Contadora',
                      'Contadora', 'Isla Colón, Bocas del Toro', 'Bocas del Toro, Bocas del Toro', 'San Blas',
                      'Guna Yala'):
            with self.subTest(texto=texto):
                datos = self.env['brian.herramientas']._juan_cotizar_envio(lugar=texto)
                self.assertEqual(datos['estado'], 'no_vamos')
                self.assertIn('no llegamos hasta', datos['frase_para_el_cliente'])
        for texto in ('Santa Fe', 'Santa Fe, Veraguas', 'Almirante, Bocas del Toro', 'Bocas del Toro', 'David',
                      'San Miguelito', 'San Miguel, Los Santos', 'Colón', 'Isleta'):
            with self.subTest(texto=texto):
                self.assertEqual(self.NoVamos._por_texto(texto), '')

    def test_brian_lo_dice(self):
        gerencia = new_test_user(self.env, 'nv_gerencia', groups='base.group_user,dcasa_base.group_gerencia')
        datos = self.env['brian.herramientas'].with_user(gerencia)._h_ver_envio_por_provincia('Darién', 'Meteti')
        self.assertFalse(datos['quien_llega'])
        self.assertIn('A dónde no vamos', datos['no_vamos'])


@tagged('post_install', '-at_install')
class TestNoVamosEnLaTienda(ZonasDatos, PlazoEnLaTienda, HttpCase):

    def test_el_paso_de_entrega_y_el_pago_se_disculpan(self):
        self.preparar_pago()
        self.preparar_tienda()
        self.preparar_zonas()
        self.env['dcasa.envio.no.vamos'].with_context(active_test=False).search([]).unlink()
        self.env['dcasa.envio.no.vamos']._poner_los_de_la_tienda()
        self.retiro.is_published = False
        self.cliente.write({'state_id': self.provincias['Panamá'].id, 'city': 'Isla Contadora'})
        self.llenar_el_carrito()
        self.env.flush_all()
        self.assertIn('no llegamos hasta Isla Contadora', self.url_open('/shop/checkout').text)
        pago = self.url_open('/shop/payment').text
        self.assertIn('no llegamos hasta Isla Contadora', pago)
        self.assertNotIn('o_payment_radio', pago)

    def test_en_una_sola_pagina_lo_dice_una_vez_y_sin_contradecirse(self):
        """Lo que vio el dueño el 2026-12-31 con Metetí: la disculpa dos veces, «te cotizamos por WhatsApp» y «por
        cotizar» en el resumen, el aviso de Odoo y el título «Confirmar pedido» solo."""
        self.preparar_pago()
        self.preparar_tienda()
        self.preparar_zonas()
        self.env['dcasa.envio.no.vamos'].with_context(active_test=False).search([]).unlink()
        self.env['dcasa.envio.no.vamos']._poner_los_de_la_tienda()
        self.retiro.is_published = False
        self.cliente.write({'state_id': self.provincias['Panamá'].id, 'city': 'Ciudad de prueba'})
        orden = self.llenar_el_carrito()
        ajuste = self.env['dcasa.impulso'].search([('website_id', '=', self.website.id)]) \
            or self.env['dcasa.impulso'].create({'website_id': self.website.id})
        ajuste.write({'activo': True, 'usar_pago_una_pagina': True, 'usar_envio_carrito': True})
        orden._cierre_poner_entrega()          # la entrega que tenía antes de cambiar la dirección
        self.assertTrue(orden.carrier_id)
        self.assertFalse(orden._cierre_entrega_linea().get('sin_entrega'))
        self.cliente.write({'state_id': self.provincias['Darién'].id, 'city': 'Metetí'})
        self.assertTrue(orden._cierre_sin_entrega())
        self.assertEqual(orden._cierre_entrega_linea()['texto'], 'No llegamos a esa dirección')
        self.env.flush_all()
        texto = self.url_open('/shop/payment').text
        pagina = html.fromstring(texto)
        self.assertEqual(texto.count('no llegamos hasta Darién'), 1, 'la disculpa, una sola vez')
        self.assertNotIn('o_payment_radio', texto)
        self.assertFalse(pagina.xpath("//button[@name='o_payment_submit_button']"), 'no hay botón de pagar')
        self.assertFalse(pagina.xpath("//div[contains(@class, 'alert-danger')]"), 'sin el cuadro rojo que lo repetía')
        self.assertEqual(len(pagina.xpath("//form[@id='o_delivery_form']//div[contains(@class, 'alert-warning')]")), 1)
        self.assertFalse(pagina.xpath("//div[contains(@class, 'oe_cart')]//h4[@class='mb-3'][not(ancestor::form)]"),
                         'sin el título de confirmar suelto')
        fila = pagina.xpath("//tr[@name='o_order_delivery']")[0]
        self.assertIn('o_cierre_sin_entrega', fila.get('class') or '')
        self.assertIn('No llegamos a esa dirección', fila.text_content())
        self.assertNotIn('cotizamos por WhatsApp', fila.text_content())
        self.assertTrue(pagina.xpath("//div[@id='o_una_estado'][@data-sin-entrega='1']"))

    def test_sin_entrega_no_se_ofrece_abono_ni_se_sigue(self):
        self.preparar_pago()
        self.preparar_tienda()
        self.preparar_zonas()
        self.env['dcasa.envio.no.vamos'].with_context(active_test=False).search([]).unlink()
        self.env['dcasa.envio.no.vamos']._poner_los_de_la_tienda()
        self.retiro.is_published = False

        def boton(ruta):
            pagina = html.fromstring(self.url_open(ruta).text)
            return ['disabled' in (b.get('class') or '').split()
                    for b in pagina.xpath("//a[@name='website_sale_main_button']")]

        self.cliente.write({'state_id': self.provincias['Panamá'].id, 'city': 'Isla Contadora'})
        orden = self.llenar_el_carrito()
        self.assertTrue(orden._dcasa_zona_sin_entrega())
        ofrecido = dict(orden._dcasa_abono_estado(), ofrece=True, elegido=False)
        padre = type(self.env['sale.order']).mro()
        clase = next(c for c in padre if c.__module__.endswith('dcasa_abono_precio.models.sale_order'))
        with patch.object(clase, '_dcasa_abono_estado', lambda self: dict(ofrecido)):
            self.assertFalse(orden._dcasa_abono_estado()['ofrece'])
        self.env.flush_all()
        confirmar = boton('/shop/checkout')
        self.assertTrue(confirmar and all(confirmar))
        self.assertFalse(any(boton('/shop/cart')), 'del carrito sí se pasa a la dirección')

        self.cliente.write({'state_id': self.provincias['Chiriquí'].id, 'city': 'David'})
        self.env.flush_all()
        self.assertFalse(orden._dcasa_zona_sin_entrega())
        confirmar = boton('/shop/checkout')
        self.assertTrue(confirmar)
        self.assertFalse(any(confirmar))
