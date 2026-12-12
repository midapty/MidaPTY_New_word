"""Lo pendiente no se le muestra al cliente: sin zonas escritas por la dueña, la portada y /visitanos no dicen nada de
zonas (ni «PENDIENTE», ni «Delivery» en inglés). Con las zonas escritas, salen tal cual."""
import re
from html import unescape

from odoo.tests import HttpCase, tagged
from odoo.tools import file_open


@tagged('post_install', '-at_install')
class TestPendientesOcultos(HttpCase):

    def contenido(self, ruta):
        html = self.url_open(ruta).text
        principal = re.search(r'<main.*?</main>', html, re.S)
        return ' '.join(unescape(re.sub(r'<[^>]+>', ' ', (principal.group(0) if principal else html))).split())

    def test_sin_zonas_no_sale_ningun_pendiente_ni_delivery(self):
        sitio = self.env['website'].search([], limit=1)
        sitio.dcasa_zonas_entrega = False
        for ruta in ('/', '/visitanos'):
            texto = self.contenido(ruta)
            with self.subTest(ruta=ruta):
                self.assertNotIn('lo decide', texto)
                self.assertNotIn('PENDIENTE: zonas', texto)
                self.assertNotIn('Delivery', texto)
                self.assertNotIn('delivery', texto)
        self.assertIn('Entrega a domicilio', self.contenido('/'))

    def test_con_zonas_escritas_salen_tal_cual(self):
        sitio = self.env['website'].search([], limit=1)
        sitio.dcasa_zonas_entrega = 'Zona de prueba uno y zona de prueba dos.'
        self.env.flush_all()
        for ruta in ('/', '/visitanos'):
            with self.subTest(ruta=ruta):
                self.assertIn('Zona de prueba uno y zona de prueba dos.', self.contenido(ruta))

    def test_arreglos_de_estilo_de_la_tienda(self):
        """El «Mapa» seleccionado no queda marino sobre marino, el interruptor tiene perilla blanca y en el celular la
        cabecera del pago no ensancha la página."""
        with file_open('dcasa_ubicacion/static/src/scss/ubicacion.scss') as archivo:
            self.assertIn('color: #fff !important;', archivo.read())
        with file_open('website_dcasa/static/src/scss/dcasa.scss') as archivo:
            self.assertIn('#wrapwrap .form-switch .form-check-input:checked', archivo.read())
        with file_open('website_dcasa/static/src/scss/pago.scss') as archivo:
            pago = archivo.read()
        self.assertIn('@media (max-width: 459.98px)', pago)
        self.assertIn('o_dcasa_pago_seguro_txt', pago)
