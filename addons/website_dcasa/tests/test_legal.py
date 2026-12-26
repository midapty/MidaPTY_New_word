"""Páginas legales: existen, están enlazadas en el pie y dicen lo que el sistema hace de verdad.

Texto provisional (lo revisa la asesoría legal del negocio): conserva la estructura. Lo que la dueña no escribió (RUC,
dirección, correo) NO se imprime: sin «PENDIENTE» frente al cliente y sin datos inventados."""
import importlib.util
import re

from odoo.tests import HttpCase, tagged
from odoo.tools.misc import file_path

EMPRESA = 'Mi negocio.'
# Lo de la tienda de origen que no puede quedar en ninguna de las dos páginas.
DE_LA_TIENDA_DE_ORIGEN = ("D'CASA", 'D&#39;CASA', 'La Chorrera', 'dcasapty')


@tagged('post_install', '-at_install')
class TestPaginasLegales(HttpCase):

    def test_privacidad(self):
        respuesta = self.url_open('/privacidad')
        self.assertEqual(respuesta.status_code, 200)
        html = respuesta.text
        self.assertIn('Política de privacidad', html)
        self.assertIn(EMPRESA, html)
        self.assertNotIn('PENDIENTE', html, 'nada sin escribir se muestra al cliente')
        self.assertNotIn('Correo:', html, 'sin correo escrito, no se inventa')
        self.assertNotIn('aviso solo para el equipo', html.lower(), 'el aviso es solo para el equipo')
        self.assertIn('Ley 81 de 2019', html)
        # Socios, con el nombre de la empresa; el proveedor de IA lo decide Tommalo (PENDIENTE), no el de otro negocio.
        self.assertIn('Si eres Socio Mi negocio', html)
        self.assertIn('nadie en Mi negocio puede leerlo', html)
        self.assertIn('del programa Socios Mi negocio', html)
        self.assertNotIn('Anthropic</strong>', html)
        self.assertNotIn('Muse Spark', html)
        # El nombre de la plantilla sale en og:title: sin la marca de otra empresa.
        # (el título social es el mismo de la pestaña: ya no sale el nombre interno de la plantilla).
        og = re.search(r'<meta property="og:title" content="([^"]*)"', html).group(1)
        self.assertEqual(og, re.search(r'<title>(.*?)</title>', html, re.S).group(1).strip())
        self.assertTrue(og.endswith('| Mi negocio'), og)
        self.assertNotIn('Página legal', og)
        for dato in DE_LA_TIENDA_DE_ORIGEN:
            self.assertNotIn(dato, html)
        # El uso de IA está dicho en claro.
        self.assertIn('id="inteligencia-artificial"', html)
        self.assertNotIn('Meta puede usar ese contenido para entrenar', html)
        # Juan (el asistente que contesta a los clientes) está nombrado: es comportamiento real del sistema.
        self.assertIn('te contesta primero <strong>Juan</strong>', html)
        self.assertRegex(html, r'notas de voz\s+y lee las fotos')
        self.assertIn('id="cookies"', html)

    def test_privacidad_dice_lo_de_meta_y_no_lo_contrario(self):
        """Anuncios y medición con Meta (2026-12-05): la sección existe (la compuerta de dcasa_meta_eventos la exige
        para encender el píxel y las ventas) y la política ya no dice que no hay cookies de publicidad."""
        html = ' '.join(self.url_open('/privacidad').text.split())
        self.assertIn('id="privacidad-meta"', html)
        self.assertIn('Anuncios y medición con Meta', html)
        self.assertIn('Si marcas la casilla', html)
        self.assertIn('Tu consentimiento, con fecha registrada', html)
        self.assertNotIn('No usamos cookies de publicidad', html)
        self.assertIn('Solo si las aceptas en el aviso de cookies', html)

    def test_terminos(self):
        respuesta = self.url_open('/terminos')
        self.assertEqual(respuesta.status_code, 200)
        html = respuesta.text
        self.assertIn('Términos y condiciones', html)
        self.assertIn(f'Este sitio es de {EMPRESA}', html)
        self.assertNotIn('PENDIENTE', html)
        self.assertIn('Programa Socios Mi negocio', html)
        self.assertIn('una persona de Mi negocio, vale lo que te confirmó la persona', html)
        self.assertIn('no incluyen el ITBMS', html)
        for dato in DE_LA_TIENDA_DE_ORIGEN:
            self.assertNotIn(dato, html)
        self.assertIn('href="/privacidad#inteligencia-artificial"', html)
        self.assertIn('href="/socios/terminos"', html)

    def test_pie_enlaza_paginas_legales_sin_ruc_inventado(self):
        """El pie enlaza las dos páginas. El RUC de Tommalo todavía no está: el pie no muestra ninguno."""
        html = self.url_open('/').text
        self.assertIn('href="/privacidad"', html)
        self.assertIn('href="/terminos"', html)
        self.assertNotIn('RUC ', html.split('id="footer"', 1)[-1].split('</footer>', 1)[0])


    def test_con_datos_de_la_empresa_se_imprimen_y_sin_ellos_se_omiten(self):
        empresa = self.env['website'].search([], limit=1).company_id
        empresa.write({'vat': '1234-56-789012', 'street': 'Calle de Prueba 1', 'city': 'Ciudad de Panamá',
                       'email': 'hola@midapty.example'})
        privacidad = ' '.join(self.url_open('/privacidad').text.split())
        self.assertIn('RUC 1234-56-789012', privacidad)
        self.assertIn('Calle de Prueba 1, Ciudad de Panamá', privacidad)
        self.assertIn('href="mailto:hola@midapty.example"', privacidad)
        self.assertNotIn('PENDIENTE', privacidad)
        terminos = ' '.join(self.url_open('/terminos').text.split())
        self.assertIn('RUC 1234-56-789012', terminos)
        self.assertNotIn('PENDIENTE', terminos)
        empresa.write({'vat': False, 'street': False, 'city': False, 'email': False})
        for ruta in ('/privacidad', '/terminos'):
            html = self.url_open(ruta).text
            self.assertNotIn('PENDIENTE', html)
            self.assertNotIn(', RUC', html)

    def test_el_aviso_de_lo_que_falta_es_solo_para_el_equipo(self):
        empresa = self.env['website'].search([], limit=1).company_id
        empresa.write({'vat': False, 'street': False, 'city': False, 'email': False})
        self.assertNotIn('Aviso solo para el equipo', self.url_open('/terminos').text)
        self.authenticate('admin', 'admin')
        html = ' '.join(self.url_open('/terminos').text.split())
        self.assertIn('Aviso solo para el equipo', html)
        self.assertIn('RUC, dirección, correo', html)
        self.assertNotIn('PENDIENTE', html)

    def test_garantia_y_cambios_son_los_de_la_factura(self):
        empresa = self.env['website'].search([], limit=1).company_id
        if 'dcasa_factura_garantia' not in empresa._fields:
            self.skipTest('Sin dcasa_invoice no hay textos que enseñar')
        empresa.write({'dcasa_factura_garantia': False, 'dcasa_factura_cambios': False})
        self.assertIn('Se acuerdan contigo al confirmar la compra', self.url_open('/terminos').text)
        empresa.write({'dcasa_factura_garantia': 'Garantía de prueba.', 'dcasa_factura_cambios': 'Cambios de prueba.'})
        html = self.url_open('/terminos').text
        self.assertIn('Garantía de prueba.', html)
        self.assertIn('Cambios de prueba.', html)
        self.assertNotIn('Se acuerdan contigo al confirmar la compra', html)

    def test_el_correo_sale_del_dominio_propio(self):
        spec = importlib.util.spec_from_file_location(
            'mig_correo', file_path('website_dcasa/migrations/19.0.1.28.0/post-migrate.py'))
        migracion = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migracion)
        empresa = self.env['website'].search([], limit=1).company_id
        parametros = self.env['ir.config_parameter'].sudo()
        for url, antes, esperado in (
                ('https://ensayo.tienda.example', False, False), ('http://localhost:8069', False, False),
                ('https://www.tienda.example', False, 'clientes@tienda.example'),
                ('https://tienda.example', 'ya@tienda.example', 'ya@tienda.example')):
            with self.subTest(url=url):
                empresa.email = antes
                parametros.set_param('web.base.url', url)
                migracion.migrate(self.env.cr, '19.0.1.27.0')
                self.assertEqual(empresa.email, esperado)
