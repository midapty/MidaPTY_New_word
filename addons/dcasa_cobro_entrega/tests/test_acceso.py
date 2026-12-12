"""Quién puede cobrar y qué ve: apagado de fábrica, solo con la cookie del repartidor correcto, nunca datos de otro
pedido, y los POST solo desde la propia página."""
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.tests import HttpCase, tagged

from .common import TOTAL, HttpCobro, Pasarelas
from odoo.addons.website_dcasa.models.contra_entrega import monto_como_en_la_tienda


@tagged('post_install', '-at_install')
class TestAcceso(HttpCobro, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_cobro()

    # --- Apagado de fábrica ---------------------------------------------------------------------------------------

    def test_apagado_de_fabrica_no_hay_cookie_ni_botones_ni_rutas(self):
        orden = self.asignar()
        self.assertFalse(self.env['ir.config_parameter'].sudo().get_param('dcasa_cobro_entrega.activo'))
        pagina = self.como(self.uno)
        self.assertNotIn('dcasa_rep', self.opener.cookies.keys(), 'apagado: no se pone ninguna cookie')
        self.assertNotIn('dcasa_rep', pagina.headers.get('Set-Cookie', ''))
        qr = self.qr(orden)
        self.assertEqual(qr.status_code, 200)
        self.assertNotIn('o_dcasa_cobrar_aqui', qr.text)
        self.assertEqual(self.url_open(self.ruta(orden, 'yappy')).status_code, 404)
        self.assertEqual(self.url_open(self.ruta(orden, 'tarjeta')).status_code, 404)
        self.assertEqual(self.post(self.ruta(orden, 'nuevo'), {'metodo': 'yappy'}, csrf='x').status_code, 404)

    # --- Con el interruptor encendido -----------------------------------------------------------------------------

    def test_el_enlace_del_repartidor_pone_la_cookie_y_el_qr_ofrece_los_botones(self):
        self.encender()
        orden = self.asignar()
        pagina = self.como(self.uno)
        galleta = pagina.headers['Set-Cookie']
        self.assertIn('dcasa_rep=', galleta)
        for marca in ('HttpOnly', 'SameSite=Lax', 'Path=/entrega/'):
            self.assertIn(marca, galleta)
        qr = self.qr(orden)
        self.assertIn('o_dcasa_cobrar_yappy', qr.text)
        self.assertIn('o_dcasa_cobrar_tarjeta', qr.text)
        self.assertIn(f'/entrega/{self.entrega_de(orden).token}/cobro/yappy', qr.text)
        self.assertIn('Cobrar con Yappy', qr.text)
        self.assertIn('Cobrar con tarjeta', qr.text)
        self.assertIn('no cobres aquí', qr.text)

    def test_quien_trae_el_qr_impreso_no_ve_botones_ni_puede_abrir_cobros(self):
        self.encender()
        orden = self.asignar()
        self.sin_cookie()
        qr = self.qr(orden)
        self.assertNotIn('o_dcasa_cobrar_yappy', qr.text)
        self.assertNotIn('o_dcasa_cobrar_tarjeta', qr.text)
        self.assertNotIn('/cobro/', qr.text)
        for metodo in ('yappy', 'tarjeta'):
            self.assertEqual(self.url_open(self.ruta(orden, metodo)).status_code, 404)
        self.assertEqual(self.post(self.ruta(orden, 'nuevo'), {'metodo': 'tarjeta'}, csrf='x').status_code, 404)
        self.assertFalse(self.cobros(orden))

    def test_la_cookie_de_otro_repartidor_no_sirve_en_un_pedido_ajeno(self):
        self.encender()
        mia = self.asignar(self.uno)
        ajena = self.asignar(self.dos)
        self.como(self.uno)
        self.assertIn('o_dcasa_cobrar_yappy', self.qr(mia).text)
        qr_ajeno = self.qr(ajena)
        self.assertNotIn('o_dcasa_cobrar_yappy', qr_ajeno.text)
        self.assertNotIn('/cobro/', qr_ajeno.text)
        self.assertEqual(self.url_open(self.ruta(ajena, 'tarjeta')).status_code, 404)
        self.assertEqual(self.post(self.ruta(ajena, 'nuevo'), {'metodo': 'tarjeta'}, csrf='x').status_code, 404)
        self.assertFalse(self.cobros(ajena))

    def test_una_cookie_falsa_vieja_rotada_o_de_un_repartidor_archivado_no_sirve(self):
        self.encender()
        orden = self.asignar()
        self.como(self.uno)
        buena = self.opener.cookies.get('dcasa_rep')
        self.assertTrue(buena)
        for mala in ('1.9999999999.' + 'a' * 64, 'basura', buena[:-3] + 'xyz', '', '1..'):
            self.opener.cookies.clear()
            self.opener.cookies.set('dcasa_rep', mala, path='/entrega/')
            self.assertNotIn('o_dcasa_cobrar_yappy', self.qr(orden).text, mala)
            self.assertEqual(self.url_open(self.ruta(orden, 'tarjeta')).status_code, 404, mala)
        # Se vence a las 12 horas.
        self.opener.cookies.clear()
        self.opener.cookies.set('dcasa_rep', buena, path='/entrega/')
        self.assertIn('o_dcasa_cobrar_yappy', self.qr(orden).text)
        with freeze_time(fields.Datetime.now() + timedelta(hours=13)):
            self.assertNotIn('o_dcasa_cobrar_yappy', self.qr(orden).text)
        # Un enlace nuevo del repartidor (rotó su secreto) invalida lo anterior.
        self.uno.sudo().action_nuevo_enlace()
        self.env.flush_all()
        self.assertNotIn('o_dcasa_cobrar_yappy', self.qr(orden).text)
        self.assertEqual(self.url_open(self.ruta(orden, 'tarjeta')).status_code, 404)

    def test_un_repartidor_archivado_pierde_el_cobro(self):
        self.encender()
        orden = self.asignar()
        self.como(self.uno)
        self.uno.sudo().active = False
        self.env.flush_all()
        self.assertNotIn('o_dcasa_cobrar_yappy', self.qr(orden).text)
        self.assertEqual(self.url_open(self.ruta(orden, 'yappy')).status_code, 404)

    def test_pedido_que_no_es_contra_entrega_o_ya_pagado_no_ofrece_nada(self):
        self.encender()
        orden = self.asignar()
        self.como(self.uno)
        self.assertIn('o_dcasa_cobrar_yappy', self.qr(orden).text)
        # Se cobró en efectivo (Caja lo anotó): ya no hay nada por cobrar.
        orden.sudo().with_context(tracking_disable=True)
        # (el cobro por el libro del efectivo se prueba en test_efectivo_y_pedido; aquí, con el pedido cancelado)
        orden.sudo()._action_cancel()
        self.env.flush_all()
        self.assertNotIn('o_dcasa_cobrar_yappy', self.qr(orden).text)
        self.assertEqual(self.url_open(self.ruta(orden, 'yappy')).status_code, 404)

    def test_un_codigo_de_cobro_de_otro_pedido_o_inventado_da_el_mismo_404(self):
        self.encender()
        mia = self.asignar(self.uno)
        otra = self.asignar(self.uno)
        self.como(self.uno)
        with Pasarelas():
            cobro = self.abrir_cobro(mia, 'tarjeta')
        self.assertEqual(self.url_open(self.ruta(mia, cobro.codigo)).status_code, 200)
        for codigo in (cobro.codigo, 'x' * 22, '1', str(cobro.id), 'a' * 80):
            for resto in (codigo, f'{codigo}/estado'):
                respuesta = self.url_open(self.ruta(otra, resto))
                self.assertEqual(respuesta.status_code, 404, resto)
                self.assertNotIn(mia.name, respuesta.text)
        for resto in ('1', str(cobro.id), 'x' * 22):
            self.assertEqual(self.url_open(self.ruta(mia, resto)).status_code, 404)

    def test_el_codigo_de_un_cobro_de_otro_repartidor_no_se_ve(self):
        self.encender()
        orden = self.asignar(self.uno)
        self.como(self.uno)
        with Pasarelas():
            cobro = self.abrir_cobro(orden, 'tarjeta')
        # Reasignan la entrega a otro repartidor: el primero ya no ve ni su cobro.
        self.salida(orden).dcasa_transportista_id = self.dos
        self.env.flush_all()
        self.assertEqual(self.url_open(self.ruta(orden, cobro.codigo)).status_code, 404)
        self.assertEqual(self.url_open(self.ruta(orden, f'{cobro.codigo}/estado')).status_code, 404)

    # --- Los POST ---------------------------------------------------------------------------------------------------

    def test_el_post_exige_json_mismo_origen_y_csrf(self):
        self.encender()
        orden = self.asignar()
        self.como(self.uno)
        token = self.csrf(orden, 'tarjeta')
        url = self.ruta(orden, 'nuevo')
        with Pasarelas():
            sin_csrf = self.post(url, {'metodo': 'tarjeta'})
            csrf_malo = self.post(url, {'metodo': 'tarjeta'}, csrf=token[:-2] + 'zz')
            otro_sitio = self.post(url, {'metodo': 'tarjeta'}, csrf=token, cabeceras={'Sec-Fetch-Site': 'cross-site'})
            sin_sitio_ni_origen = self.post(url, {'metodo': 'tarjeta'}, csrf=token, cabeceras={'Sec-Fetch-Site': None})
            origen_ajeno = self.post(url, {'metodo': 'tarjeta'}, csrf=token,
                                     cabeceras={'Sec-Fetch-Site': None, 'Origin': 'https://malo.example'})
            formulario = self.post(url, csrf=token, crudo='metodo=tarjeta&csrf=' + token,
                                   cabeceras={'Content-Type': 'application/x-www-form-urlencoded'})
            enorme = self.post(url, {'metodo': 'tarjeta', 'basura': 'x' * 5000}, csrf=token)
            metodo_raro = self.post(url, {'metodo': 'efectivo'}, csrf=token)
            no_json = self.post(url, csrf=token, crudo='[1, 2')
        self.assertEqual(sin_csrf.status_code, 403)
        self.assertEqual(csrf_malo.status_code, 403)
        self.assertEqual(otro_sitio.status_code, 403)
        self.assertEqual(sin_sitio_ni_origen.status_code, 403)
        self.assertEqual(origen_ajeno.status_code, 403)
        self.assertEqual(formulario.status_code, 415)
        self.assertIn(enorme.status_code, (400, 413))
        self.assertEqual(metodo_raro.status_code, 400)
        self.assertEqual(no_json.status_code, 400)
        self.assertFalse(self.cobros(orden), 'nada de eso abrió un cobro')

    def test_el_csrf_de_un_pedido_no_sirve_en_otro_ni_con_otra_cookie(self):
        self.encender()
        uno = self.asignar(self.uno)
        otro = self.asignar(self.uno)
        self.como(self.uno)
        token = self.csrf(uno, 'tarjeta')
        with Pasarelas():
            respuesta = self.post(self.ruta(otro, 'nuevo'), {'metodo': 'tarjeta'}, csrf=token)
        self.assertEqual(respuesta.status_code, 403)
        self.assertFalse(self.cobros(otro))

    def test_las_paginas_llevan_su_politica_sin_cache_y_sin_datos_de_mas(self):
        self.encender()
        orden = self.asignar()
        self.como(self.uno)
        for metodo in ('yappy', 'tarjeta'):
            pagina = self.url_open(self.ruta(orden, metodo))
            self.assertEqual(pagina.status_code, 200)
            self.assertEqual(pagina.headers['Cache-Control'], 'no-store')
            self.assertIn('noindex', pagina.headers['X-Robots-Tag'])
            csp = pagina.headers['Content-Security-Policy']
            self.assertIn("frame-ancestors 'none'", csp)
            self.assertIn("default-src 'none'", csp)
            self.assertNotIn("'unsafe-eval'", csp)
            # Con nonce en style-src, 'unsafe-inline' se ignora y el navegador avisa: los estilos van con nonce o clase.
            estilos = [d for d in csp.split(';') if d.strip().startswith('style-src ')][0]
            self.assertNotIn('unsafe-inline', estilos, metodo)
            self.assertIn('nonce-', estilos, metodo)
            self.assertIn(monto_como_en_la_tienda(self.env, 219, self.env.company.currency_id), pagina.text)
            for prohibido in ('37.77', 'Crema de prueba', 'standard_price', 'Casa verde', 'Calle de prueba 7',
                              'cliente.ce@example.com', "D'CASA", 'DCASA', 'Baby Caleb'):
                self.assertNotIn(prohibido, pagina.text, metodo)
        self.assertNotIn('Repartidor Dos', pagina.text)
        # La tarjeta (cerrada) no deja entrar a ningún sitio de fuera.
        csp_tarjeta = self.url_open(self.ruta(orden, 'tarjeta')).headers['Content-Security-Policy']
        self.assertNotIn('https://', csp_tarjeta)

    def test_get_de_las_pantallas_no_escribe_nada(self):
        self.encender()
        orden = self.asignar()
        self.como(self.uno)
        antes = self.env['payment.transaction'].sudo().search_count([])
        for metodo in ('yappy', 'tarjeta', 'yappy', 'tarjeta'):
            self.url_open(self.ruta(orden, metodo))
        self.assertEqual(self.env['payment.transaction'].sudo().search_count([]), antes)
        self.assertFalse(self.cobros(orden))
