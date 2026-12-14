"""Títulos de pestaña, og:title y páginas de error en español (antes: «Page Not Found», «Login», «Shopping Cart»,
«Products», «Internal Server Error» y «Back»)."""
import re

from odoo.tests import HttpCase, tagged

from ..models.ir_http import STATUS_EN_ESPANOL

INGLES = ('Page Not Found', 'Login |', 'Shopping Cart', 'Products |', 'Internal Server Error', 'Not Found', 'Forbidden')


def titulo(html):
    return re.search(r'<title>([^<]*)</title>', html).group(1).strip()


def og_titulo(html):
    return re.search(r'<meta property="og:title" content="([^"]*)"', html).group(1)


@tagged('post_install', '-at_install')
class TestTitulosEnEspanol(HttpCase):

    def test_404(self):
        respuesta = self.url_open('/nopage404')
        self.assertEqual(respuesta.status_code, 404)
        self.assertTrue(titulo(respuesta.text).startswith('Página no encontrada |'), titulo(respuesta.text))
        for palabra in INGLES:
            self.assertNotIn(palabra, titulo(respuesta.text))

    def test_login(self):
        html = self.url_open('/web/login').text
        self.assertTrue(titulo(html).startswith('Entrar |'), titulo(html))

    def test_carrito(self):
        html = self.url_open('/shop/cart').text
        self.assertTrue(titulo(html).startswith('Carrito |'), titulo(html))

    def test_tienda_og_title(self):
        html = self.url_open('/shop').text
        # Ahora el título social es el mismo de la pestaña («Catálogo | <sitio>»), no el nombre interno de la vista.
        self.assertTrue(og_titulo(html).startswith('Catálogo |'), og_titulo(html))
        self.assertEqual(og_titulo(html), titulo(html))
        self.assertNotIn('Products', og_titulo(html))

    def test_pagina_de_error_500_en_espanol(self):
        html = str(self.env['ir.ui.view']._render_template(
            'http_routing.500', {'status_code': 500, 'status_message': STATUS_EN_ESPANOL[500]}))
        self.assertIn('<html lang="es"', html)
        self.assertIn('<title>Error del servidor</title>', html)
        self.assertIn('500: Error del servidor', html)
        self.assertIn('>Inicio<', html)
        self.assertIn('>Regresar<', html)
        for palabra in ('Internal Server Error', '>Home<', '>Back<'):
            self.assertNotIn(palabra, html)

    def test_el_nombre_del_error_sale_en_espanol(self):
        from unittest.mock import MagicMock, patch

        from werkzeug.exceptions import NotFound
        peticion = MagicMock()
        peticion.env.user.has_group.return_value = False
        peticion.env.user._is_internal.return_value = False
        with patch('odoo.addons.website.models.ir_http.request', peticion), \
                patch('odoo.addons.website_dcasa.models.ir_http.request', peticion):
            codigo, valores = self.env['ir.http']._get_exception_code_values(NotFound())
            self.assertEqual((codigo, valores['status_message']), (404, 'Página no encontrada'))
            codigo, valores = self.env['ir.http']._get_exception_code_values(RuntimeError('x'))
            self.assertEqual((codigo, valores['status_message']), (500, 'Error del servidor'))
