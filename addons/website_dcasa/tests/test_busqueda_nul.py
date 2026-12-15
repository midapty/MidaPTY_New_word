"""Un carácter nulo (%00) en una búsqueda ya no da error 500 (antes: ``GET /shop?search=%00``)."""
from odoo.tests import HttpCase, tagged

from ..models.ir_http import sin_nul

OPCIONES = {'displayDescription': False, 'displayDetail': False, 'displayExtraLink': False, 'displayImage': False}


@tagged('post_install', '-at_install')
class TestBusquedaConNul(HttpCase):

    def test_sin_nul_limpia_textos_listas_y_diccionarios(self):
        self.assertEqual(sin_nul('a\x00b'), 'ab')
        self.assertEqual(sin_nul(['\x00', {'x\x00': ('1', 'y\x00')}]), ['', {'x': ('1', 'y')}])
        self.assertEqual(sin_nul(5), 5)
        self.assertIsNone(sin_nul(None))

    def test_tienda_con_nul_responde_200(self):
        for ruta in ('/shop?search=%00', '/shop?search=cre%00ma', '/shop/category/todo?search=%00',
                     '/website/search?search=%00', '/shop?search=%00&order=%00', '/shop?search=%00&ppg=%00',
                     '/shop/page/1?search=%00', '/shop?category=%00'):
            with self.subTest(ruta=ruta):
                respuesta = self.url_open(ruta, allow_redirects=True)
                self.assertLess(respuesta.status_code, 500, ruta)

    def test_autocompletar_con_nul_no_da_500(self):
        for ruta, datos in (
            ('/website/snippet/autocomplete', {'search_type': 'products', 'term': '\x00', 'order': 'name asc',
                                               'limit': 5, 'max_nb_chars': 100, 'options': OPCIONES}),
            ('/website/snippet/autocomplete', {'search_type': 'products', 'term': 'a\x00b', 'order': 'name asc',
                                               'limit': 5, 'max_nb_chars': 100, 'options': OPCIONES}),
        ):
            with self.subTest(ruta=ruta):
                respuesta = self.url_open(ruta, data=__import__('json').dumps({'jsonrpc': '2.0', 'method': 'call',
                                                                              'params': datos}),
                                          headers={'Content-Type': 'application/json'})
                self.assertEqual(respuesta.status_code, 200, ruta)
                self.assertNotIn('NUL', respuesta.text)
