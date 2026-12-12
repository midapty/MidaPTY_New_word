"""El nombre del negocio sale de ``website.name``: con otro nombre, las páginas dicen ese y no uno escrito a mano."""
from odoo.tests import HttpCase, tagged

NOMBRE = 'Zeta Prueba'


@tagged('post_install', '-at_install')
class TestNombreDelSitio(HttpCase):

    def test_las_paginas_dicen_el_nombre_del_sitio(self):
        sitio = self.env['website'].search([], limit=1)
        viejo = sitio.name
        sitio.name = NOMBRE
        self.addCleanup(sitio.write, {'name': viejo})
        for ruta in ('/', '/privacidad', '/terminos', '/visitanos', '/contactus'):
            with self.subTest(ruta=ruta):
                respuesta = self.url_open(ruta)
                self.assertEqual(respuesta.status_code, 200, ruta)
                self.assertIn(NOMBRE, respuesta.text, ruta)
                if viejo and viejo != NOMBRE:
                    self.assertNotIn(f'>{viejo}<', respuesta.text, f'{ruta}: queda el nombre fijo')
        privacidad = self.url_open('/privacidad').text
        self.assertIn(f'Si eres Socio {NOMBRE}', privacidad)
        self.assertIn(f'nadie en {NOMBRE} puede leerlo', privacidad)
