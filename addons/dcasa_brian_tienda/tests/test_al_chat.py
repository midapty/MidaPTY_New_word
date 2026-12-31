"""El chat de la tienda es la salida que vende (el dueño, 2026-12-31).

* Donde la página ofrecía «Escríbenos por WhatsApp» (búsqueda sin resultados, carrito vacío), con el chat encendido el
  botón abre el chat (``data-dcbt-abrir``); apagado, vuelve el de WhatsApp.
* La burbuja no se queda quieta: un movimiento corto cada tanto y un halo las primeras veces (sin el robot del molde).
"""
from pathlib import Path

from lxml import html as lhtml

from odoo.tests import HttpCase, tagged

from ..models.pase import PARAM_ACTIVO

ESTATICO = Path(__file__).resolve().parents[1] / 'static' / 'src'


@tagged('post_install', '-at_install')
class TestAlChat(HttpCase):

    def setUp(self):
        super().setUp()
        self.website = self.env.ref('website.default_website')
        self.website.dcasa_whatsapp_number = '+507 6000-0002'

    def _chat(self, encendido):
        self.env['ir.config_parameter'].sudo().set_param(PARAM_ACTIVO, 'True' if encendido else 'False')

    def _arbol(self, ruta):
        return lhtml.fromstring(self.url_open(ruta).text)

    def test_sin_resultados_el_boton_abre_el_chat_con_lo_buscado(self):
        self._chat(True)
        caja, = self._arbol('/shop?search=zzqqnoexiste').xpath('//div[contains(@class, "o_dcasa_sin_resultados")]')
        boton, = caja.xpath('.//a[@data-dcbt-abrir]')
        self.assertIn('Pregunta en el chat', boton.text_content())
        self.assertEqual(boton.get('data-dcbt-texto'), 'Busco: zzqqnoexiste')
        self.assertEqual(boton.get('href'), '/whatsapp', 'sin JavaScript sigue llevando a algún lado')
        self.assertNotIn('Escríbenos por WhatsApp', caja.text_content())

    def test_carrito_vacio_el_boton_abre_el_chat(self):
        self._chat(True)
        acciones, = self._arbol('/shop/cart').xpath('//p[contains(@class, "o_dcasa_carrito_vacio_acciones")]')
        self.assertTrue(acciones.xpath('.//a[@data-dcbt-abrir]'))
        self.assertTrue(acciones.xpath('.//a[@href="/shop"]'), '«Ver el catálogo» sigue primero')
        self.assertNotIn('WhatsApp', acciones.text_content())

    def test_con_el_chat_apagado_vuelve_whatsapp(self):
        self._chat(False)
        caja, = self._arbol('/shop?search=zzqqnoexiste').xpath('//div[contains(@class, "o_dcasa_sin_resultados")]')
        self.assertFalse(caja.xpath('.//a[@data-dcbt-abrir]'))
        self.assertIn('Escríbenos por WhatsApp', caja.text_content())
        acciones, = self._arbol('/shop/cart').xpath('//p[contains(@class, "o_dcasa_carrito_vacio_acciones")]')
        self.assertFalse(acciones.xpath('.//a[@data-dcbt-abrir]'))
        self.assertIn('Escríbenos por WhatsApp', acciones.text_content())

    def test_la_burbuja_tiene_vida_y_respeta_reducir_movimiento(self):
        js = (ESTATICO / 'js' / 'brian_tienda.js').read_text()
        scss = (ESTATICO / 'scss' / 'brian_tienda.scss').read_text()
        self.assertIn('darVidaALaBurbuja()', js)
        self.assertIn('[data-dcbt-abrir]', js)
        vida = js.split('darVidaALaBurbuja() {', 1)[1].split('}', 1)[0]
        self.assertIn('reducir()', vida, 'con «reducir movimiento» la burbuja se queda quieta')
        self.assertIn('@keyframes o_dcbt_halo', scss)
        self.assertNotIn('img/poses', js, 'sin el robot del molde')
