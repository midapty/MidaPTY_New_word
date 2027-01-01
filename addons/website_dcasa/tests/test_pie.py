"""El pie de página (views/layout_templates.xml, models/website.py ``_dcasa_pie_contacto`` y ``_dcasa_metodos_pago``).

* Lo fijo (marca, lema, enlaces a Mi cuenta, Socios, pagos y envíos, términos y privacidad) sale siempre y con el nombre
  del sitio: nada del molde (D'CASA, DCASA, Baby Caleb, Tommalo).
* La franja de contacto (WhatsApp, correo, dirección y redes) solo sale con lo que la dueña configuró: sin nada, no
existe;
  nunca un dato inventado. Un enlace de red que no empieza con http(s) no sale.
* Las formas de pago son las habilitadas y publicadas; las apagadas o en prueba no salen.
"""
import re

from lxml import html as lhtml

from odoo.tests import HttpCase, tagged

MOLDE = ("D'CASA", "D&#39;CASA", 'DCASA', 'Baby Caleb', 'Tommalo', 'dcasapty')


@tagged('post_install', '-at_install')
class TestPie(HttpCase):

    def setUp(self):
        super().setUp()
        self.website = self.env.ref('website.default_website')
        self.empresa = self.website.company_id

    def _sin_contacto(self):
        self.website.write({'dcasa_whatsapp_number': False, 'social_instagram': False, 'social_facebook': False,
                            'social_tiktok': False, 'social_youtube': False, 'social_twitter': False})
        self.empresa.write({'phone': False, 'email': False, 'street': False, 'city': False})

    def _pie(self, ruta='/'):
        texto = self.url_open(ruta).text
        return texto, lhtml.fromstring(texto)

    def test_sin_configuracion_la_franja_de_contacto_no_existe_y_el_pie_sigue_completo(self):
        self._sin_contacto()
        self.assertFalse(self.website._dcasa_pie_contacto())
        for ruta in ('/', '/shop', '/privacidad'):
            with self.subTest(ruta=ruta):
                texto, arbol = self._pie(ruta)
                pie = re.search(r'<footer.*?</footer>', texto, re.S).group(0)
                self.assertNotIn('o_dcasa_pie_contacto"', texto, 'sin datos no hay franja de contacto')
                self.assertNotIn('mailto:', pie)
                self.assertNotIn('instagram', pie.lower())
                for fijo in ('href="/mi-cuenta"', 'href="/socios"', 'href="/terminos#pagos-y-entregas"',
                    'href="/terminos"',
                             'href="/privacidad"', 'href="/visitanos"', 'href="/whatsapp"',
                             'Tienda en línea de belleza, hogar y salud.'):
                    self.assertIn(fijo, pie)

    def test_con_configuracion_sale_solo_lo_configurado(self):
        self._sin_contacto()
        self.website.dcasa_whatsapp_number = '+507 6000-0002'
        self.empresa.email = 'hola@midapty.example'
        self.website.social_instagram = 'https://instagram.example/tienda'
        self.website.social_tiktok = 'javascript:alert(1)'   # no es un enlace web: no sale
        datos = self.website._dcasa_pie_contacto()
        self.assertEqual(datos['whatsapp'], '50760000002')
        self.assertEqual(datos['correo'], 'hola@midapty.example')
        self.assertEqual([r['nombre'] for r in datos['redes']], ['Instagram'])
        texto, arbol = self._pie()
        franja = arbol.xpath('//div[contains(@class, "o_dcasa_pie_contacto")]')
        self.assertTrue(franja, 'con datos, la franja sale')
        enlaces = franja[0].xpath('.//a/@href')
        self.assertTrue(any('50760000002' in h for h in enlaces), 'el botón de WhatsApp lleva el número configurado')
        self.assertIn('mailto:hola@midapty.example', enlaces)
        self.assertIn('https://instagram.example/tienda', enlaces)
        self.assertNotIn('javascript', texto.split('<footer', 1)[-1])
        self.assertFalse(arbol.xpath('//footer//a[contains(@aria-label, "Facebook")]'), 'lo que no se configuró '
            'no sale')

    def test_solo_el_whatsapp_basta_y_la_direccion_sale_si_la_empresa_la_tiene(self):
        self._sin_contacto()
        self.empresa.write({'street': 'Calle de prueba 1', 'city': 'Ciudad de prueba'})
        datos = self.website._dcasa_pie_contacto()
        self.assertEqual(datos['direccion'], 'Calle de prueba 1, Ciudad de prueba')
        self.assertIn('Calle de prueba 1, Ciudad de prueba', self.url_open('/').text)

    def test_el_nombre_sale_del_sitio_y_nada_del_molde(self):
        nombre = self.website.name
        self.website.name = 'Zeta Tienda'
        self.addCleanup(setattr, self.website, 'name', nombre)
        texto, arbol = self._pie()
        pie = re.search(r'<footer.*?</footer>', texto, re.S).group(0)
        self.assertIn('Zeta Tienda', pie)
        for molde in MOLDE:
            self.assertNotIn(molde, pie)

    def test_formas_de_pago_solo_las_habilitadas_y_publicadas(self):
        Proveedor = self.env['payment.provider'].sudo()
        proveedor = Proveedor.search([('code', '=', 'none'), ('company_id', '=', self.empresa.id)], limit=1)
        self.assertTrue(proveedor, 'hay un proveedor para probar')
        # El nombre se traduce: se escribe y se lee en el idioma en que la página lo muestra.
        idioma = self.website.default_lang_id.code
        proveedor = proveedor.with_context(lang=idioma)
        sitio = self.website.with_context(lang=idioma)
        proveedor.write({'name': 'ZZ Forma de prueba', 'state': 'disabled', 'is_published': True})
        self.assertNotIn('ZZ Forma de prueba', sitio._dcasa_metodos_pago())
        proveedor.state = 'test'
        self.assertNotIn('ZZ Forma de prueba', sitio._dcasa_metodos_pago(), 'en prueba no sale')
        proveedor.state = 'enabled'
        proveedor.is_published = False
        self.assertNotIn('ZZ Forma de prueba', sitio._dcasa_metodos_pago(), 'sin publicar no sale')
        proveedor.is_published = True
        self.assertIn('ZZ Forma de prueba', sitio._dcasa_metodos_pago())
        texto, arbol = self._pie()
        nombres = arbol.xpath('//span[@class="o_dcasa_pie_pago_nombre"]/text()')
        formas = self.website.with_context(lang=idioma)._dcasa_metodos_pago_pie()
        self.assertEqual(nombres, [f['nombre'] for f in formas], 'las mismas formas')
        self.assertEqual(len(nombres), len(set(nombres)), 'sin repetir')
        self.assertIn('ZZ Forma de prueba', nombres, 'una que no se reconoce sale igual, con ícono neutro')
        self.assertEqual(len(arbol.xpath('//span[@class="o_dcasa_pie_pago"]/i[contains(@class, "fa ")]')),
                         len(nombres), 'cada una con su ícono')

    def test_cada_forma_de_pago_con_su_icono_y_yappy_una_sola_vez(self):
        """El dueño (2026-12-31): contra entrega y transferencia con su ícono; Yappy y «Yappy directo», uno solo."""
        nombres = ['Pago contra entrega', 'Transferencia bancaria', 'Yappy', 'Yappy directo', 'Tarjeta de crédito']
        self.patch(self.env.registry['website'], '_dcasa_metodos_pago', lambda website: nombres)
        formas = self.website._dcasa_metodos_pago_pie()
        self.assertEqual([(f['nombre'], f['icono']) for f in formas], [
            ('Pago contra entrega', 'fa-money'), ('Transferencia bancaria', 'fa-university'),
            ('Yappy', 'fa-mobile'), ('Tarjeta de crédito', 'fa-credit-card')])

    def test_la_portada_dice_las_formas_de_pago_como_el_pie(self):
        """Recorrido del dueño (2027-01-01): la portada decía «Yappy, Yappy directo»."""
        nombres = ['Pago contra entrega', 'Yappy', 'Yappy directo']
        self.patch(self.env.registry['website'], '_dcasa_metodos_pago', lambda website: nombres)
        self.assertEqual(self.website._dcasa_metodos_pago_a_la_vista(), ['Pago contra entrega', 'Yappy'])
        self.assertNotIn('Yappy directo', self.url_open('/').text)

    def test_la_pagina_de_gracias_no_trae_los_datos_de_ejemplo_de_odoo(self):
        """Odoo la trae con «My Company», una dirección y un teléfono inventados: un cliente podría llamar ahí."""
        texto = self.url_open('/contactus-thank-you').text
        for falso in ('Fake Buena Vista', '555-555', 'yourcompany.example.com', 'My Company', 'Mi Empresa'):
            self.assertNotIn(falso, texto)
        self.assertIn('Recibimos tu mensaje', texto)

    def test_el_pie_no_lleva_horario_salvo_que_el_sitio_lo_pida(self):
        filas = [{'corto': 'Lun. a sáb. 9:00 a. m. a 6:00 p. m.'}]
        self.patch(self.env.registry['website'], '_dcasa_horario_tienda', lambda website: filas)
        self.website.dcasa_pie_con_horario = False
        self.assertNotIn('o_dcasa_pie_horario_fila', self.url_open('/').text)
        self.website.dcasa_pie_con_horario = True
        self.assertIn('o_dcasa_pie_horario_fila', self.url_open('/').text)

    def test_sin_formas_de_pago_la_franja_no_existe(self):
        self.env['payment.provider'].sudo().search([]).write({'state': 'disabled'})
        self.assertEqual(self.website._dcasa_metodos_pago(), [])
        self.assertNotIn('o_dcasa_pie_pagos"', self.url_open('/').text)

    def test_el_whatsapp_del_pie_es_un_dato_con_el_numero_a_la_vista_y_no_un_boton(self):
        """El dueño (2026-12-31): en el pie el WhatsApp es informativo. Se lee el número y no hay botón."""
        self._sin_contacto()
        self.website.dcasa_whatsapp_number = '6000-0002'
        self.assertEqual(self.website._dcasa_pie_contacto()['whatsapp_texto'], '+507 6000-0002')
        for ruta in ('/', '/shop'):
            with self.subTest(ruta=ruta):
                _texto, arbol = self._pie(ruta)
                franja, = arbol.xpath('//div[contains(@class, "o_dcasa_pie_franja_contacto")]')
                enlace, = franja.xpath('.//a[contains(@class, "o_dcasa_pie_wa")]')
                self.assertIn('+507 6000-0002', enlace.text_content(), 'el número se lee')
                self.assertIn('phone=50760000002', enlace.get('href'))
                self.assertNotIn('btn', (enlace.get('class') or '').split(), 'es un dato, no un botón')
                self.assertFalse(franja.xpath('.//a[contains(concat(" ", @class, " "), " btn ")]'), 'sin botones')
                self.assertNotIn('Escríbenos por WhatsApp', franja.text_content())

    def test_el_numero_a_la_vista(self):
        ver = self.website._dcasa_whatsapp_a_la_vista
        self.assertEqual(ver('50760000002'), '+507 6000-0002')
        self.assertEqual(ver('15550001111'), '+15550001111', 'otro país: los dígitos con su +')
        self.assertEqual(ver(''), '')

    def test_sin_numero_el_logo_de_whatsapp_lleva_al_formulario(self):
        self._sin_contacto()
        self.empresa.email = 'hola@midapty.example'
        _texto, arbol = self._pie()
        logo, = arbol.xpath('//a[contains(@class, "o_dcasa_pie_wa")]')
        self.assertEqual(logo.get('href'), '/contactus')
        self.assertNotIn('WhatsApp', logo.text_content())
        for flotante in arbol.xpath('//a[contains(@class, "o_dcasa_wa_float")]'):   # lo quita el chat de la tienda
            self.assertEqual((flotante.get('href'), flotante.get('title')), ('/contactus', 'Escríbenos'))
