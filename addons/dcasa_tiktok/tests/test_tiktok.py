"""El píxel de TikTok: apagado de fábrica, solo con permiso y nunca con datos de la persona. Nada sale a TikTok."""
import json
import os
from types import SimpleNamespace
from unittest.mock import patch

from werkzeug.datastructures import MultiDict

from odoo.addons.dcasa_tiktok.models.website import pagina_sin_tiktok
from odoo.addons.website_dcasa.models.analitica_eventos import id_de_item
from odoo.addons.website_dcasa.tests import test_analitica_navegador as navegador
from odoo.addons.website_dcasa.tests.ajustes_navegador import GuardarAjustesComoElNavegador
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged

ID = 'C4ABCDEFGH1234567890'
ESPERAR = """
    const esperar = (ms) => new Promise((ok) => setTimeout(ok, ms));
    for (let i = 0; i < 200 && document.body.getAttribute('is-ready') !== 'true'; i++) { await esperar(50); }
    await esperar(400);
    const llamadas = () => Array.from(window.ttq || []);
    const scripts = () => [...document.scripts].filter((s) => (s.src || '').includes('tiktok')).length;
"""


class _Produccion:

    def setUp(self):
        super().setUp()
        parche = patch.dict(os.environ, {'DCASA_ENTORNO': 'produccion'})
        parche.start()
        self.addCleanup(parche.stop)
        self.website = self.env.ref('website.default_website')


@tagged('post_install', '-at_install')
class TestTiktok(_Produccion, TransactionCase):

    def test_nace_apagado(self):
        nuevo = self.env['website'].create({'name': 'Otro'})
        self.assertFalse(nuevo.tiktok_pixel_id or nuevo.tiktok_pixel_activo or nuevo._tiktok_html())

    def test_un_id_raro_o_vacio_no_se_enciende(self):
        for malo in ('123', 'C4ABCDEFGH12345678"><', 'G-ABC123XYZ4', ''):
            with self.subTest(malo), self.assertRaises(ValidationError):
                self.website._tiktok_guardar(malo, True)

    def test_encenderlo_enciende_el_aviso_de_cookies(self):
        self.website.cookies_bar = False
        self.website._tiktok_guardar(f' {ID.lower()} ', True)
        self.assertEqual((self.website.tiktok_pixel_id, self.website.cookies_bar), (ID, True))
        self.assertEqual(self.website._tiktok_html(), ID)
        with patch.dict(os.environ, {'DCASA_ENTORNO': 'staging'}):
            self.assertIsNone(self.website._tiktok_html())
        self.website._tiktok_guardar(ID, False)
        self.assertIsNone(self.website._tiktok_html())


@tagged('post_install', '-at_install')
class TestTiktokPaginas(_Produccion, HttpCase):

    def test_solo_sale_encendido_y_en_paginas_sin_datos_de_la_persona(self):
        for ruta in ('/', '/privacidad'):
            self.assertNotIn('tiktok', self.url_open(ruta).text.lower().replace('dcasa_tiktok', ''), ruta)
        self.website._tiktok_guardar(ID, True)
        self.assertIn(f'data-tiktok-pixel="{ID}"', self.url_open('/').text)
        self.assertIn('las de TikTok', self.url_open('/').text)
        self.assertIn('id="privacidad-tiktok"', self.url_open('/privacidad').text)
        for ruta in ('/shop/checkout', '/shop/payment', '/es_PA/shop/confirmation', '/shop/extra_info'):
            self.assertTrue(pagina_sin_tiktok(SimpleNamespace(path=ruta, args=MultiDict())), ruta)
        self.assertFalse(pagina_sin_tiktok(SimpleNamespace(path='/shop/cart', args=MultiDict())))
        for ruta in ('/shop?search=6000-1234', '/mi-cuenta'):
            html = self.url_open(ruta).text
            self.assertNotIn('data-tiktok-pixel', html, ruta)
            self.assertIn('content="origin"', html, ruta)


@tagged('post_install', '-at_install')
class TestTiktokAjustes(GuardarAjustesComoElNavegador):

    def test_se_enciende_y_se_apaga_desde_la_pantalla(self):
        sitio = self.env.ref('website.default_website')
        self.guardar_ajustes('ajustes_duena', {'tiktok_pixel_id': ID, 'tiktok_pixel_activo': True})
        sitio.invalidate_recordset()
        self.assertEqual((sitio.tiktok_pixel_id, sitio.tiktok_pixel_activo), (ID, True))
        self.guardar_ajustes('ajustes_duena')
        sitio.invalidate_recordset()
        self.assertTrue(sitio.tiktok_pixel_activo)
        self.guardar_ajustes('ajustes_duena', {'tiktok_pixel_activo': False})
        sitio.invalidate_recordset()
        self.assertEqual((sitio.tiktok_pixel_id, sitio.tiktok_pixel_activo), (ID, False))


@tagged('post_install', '-at_install')
class TestTiktokNavegador(_Produccion, HttpCase):

    _chrome = navegador.TestAnaliticaNavegador._chrome
    _abrir = navegador.TestAnaliticaNavegador._abrir
    _evaluar = navegador.TestAnaliticaNavegador._evaluar
    _errores = navegador.TestAnaliticaNavegador._errores

    def setUp(self):
        super().setUp()
        self.externas = []
        self.website._tiktok_guardar(ID, True)
        self.producto = self.env['product.template'].create({
            'name': 'Crema </script> de prueba', 'list_price': 25, 'type': 'consu', 'is_published': True,
            'taxes_id': [(5, 0, 0)]})

    def fetch_proxy(self, url):
        self.externas.append(url)
        if 'tiktok.com' in url:
            return self.make_fetch_proxy_response('/* events.js de prueba */')
        return super().fetch_proxy(url)

    def pedidas(self):
        return [url for url in self.externas if 'tiktok' in url]

    def test_sin_aceptar_no_se_pide_nada(self):
        with self._chrome() as browser:
            self._abrir(browser, '/')
            r = self._evaluar(browser, '(async () => {' + ESPERAR + """
                const antes = [typeof window.ttq, scripts()];
                document.querySelector('#cookies-consent-essential').click();
                await esperar(400);
                return [antes, [typeof window.ttq, scripts()]];
            })()""")
            self.assertEqual(self._errores(browser), [])
        self.assertEqual(r, [['undefined', 0], ['undefined', 0]])
        self.assertEqual(self.pedidas(), [])

    def test_al_aceptar_mide_la_visita_el_producto_y_el_carrito(self):
        with self._chrome() as browser:
            self._abrir(browser, self.producto.website_url)
            r = self._evaluar(browser, '(async () => {' + ESPERAR + """
                document.querySelector('#cookies-consent-all').click();
                await esperar(400);
                document.dispatchEvent(new Event('optionalCookiesAccepted'));
                document.querySelector('#add_to_cart').click();
                for (let i = 0; i < 60 && llamadas().length < 3; i++) { await esperar(100); }
                return [scripts(), llamadas()];
            })()""")
            self.assertEqual(self._errores(browser), [])
        veces, llamadas = r
        self.assertEqual(veces, 1)
        self.assertEqual(self.pedidas(), [f'https://analytics.tiktok.com/i18n/pixel/events.js?sdkid={ID}&lib=ttq'])
        self.assertEqual([llamada[:2] for llamada in llamadas],
                         [['page'], ['track', 'ViewContent'], ['track', 'AddToCart']])
        for _metodo, evento, datos in llamadas[1:]:
            with self.subTest(evento):
                self.assertEqual((datos['value'], datos['currency']), (25, self.website.currency_id.name))
                self.assertEqual(datos['contents'][0]['content_id'], id_de_item(self.producto))
                self.assertEqual(set(datos['contents'][0]),
                                 {'content_id', 'content_type', 'content_name', 'quantity', 'price'})

    def test_el_inicio_del_pago_se_cuenta_en_el_boton(self):
        aceptadas = json.dumps({'required': True, 'optional': True}, separators=(',', ':'))
        with self._chrome(cookie=aceptadas) as browser:
            self._abrir(browser, '/')
            r = self._evaluar(browser, '(async () => {' + ESPERAR + """
                const enlace = document.createElement('a');
                enlace.href = '/shop/checkout?try_skip_step=true';
                enlace.addEventListener('click', (ev) => ev.preventDefault());
                document.body.append(enlace);
                enlace.click();
                return llamadas().at(-1).slice(0, 2);
            })()""")
        self.assertEqual(r, ['track', 'InitiateCheckout'])

    def test_el_clic_del_anuncio_se_guarda_solo_con_permiso(self):
        with self._chrome() as browser:
            self._abrir(browser, '/?ttclid=E.C.P.prueba')
            r = self._evaluar(browser, '(async () => {' + ESPERAR + """
                const guardado = () => document.cookie.includes('ttclid=E.C.P.prueba');
                const antes = guardado();
                document.querySelector('#cookies-consent-all').click();
                await esperar(400);
                const despues = guardado();
                document.dispatchEvent(new Event('optionalCookiesDenied'));
                return [antes, despues, guardado()];
            })()""")
        self.assertEqual(r, [False, True, False])

    def test_arrepentirse_borra_las_cookies(self):
        aceptadas = json.dumps({'required': True, 'optional': True}, separators=(',', ':'))
        with self._chrome(cookie=aceptadas) as browser:
            self._abrir(browser, '/')
            r = self._evaluar(browser, '(async () => {' + ESPERAR + """
                document.cookie = '_ttp=abc; path=/';
                document.dispatchEvent(new Event('optionalCookiesDenied'));
                await esperar(100);
                return [document.cookie.includes('_ttp'), llamadas().at(-1)];
            })()""")
        self.assertEqual(r, [False, ['revokeConsent']])
