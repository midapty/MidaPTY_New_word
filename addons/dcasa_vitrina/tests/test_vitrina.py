"""La vitrina: la portada por categorías, la ficha con su descripción y los nombres sin referencia del proveedor."""
import re

from odoo.tests import HttpCase, tagged

PIXEL = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII='


@tagged('post_install', '-at_install')
class TestVitrina(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sitio = cls.env['website'].search([], limit=1)
        cls.belleza = cls.env.ref('website_dcasa.public_category_belleza')
        cls.producto = cls.env['product.template'].create({
            'name': 'CREMA HIDRATANTE DE PRUEBA REF ZZ-9001', 'list_price': 12.5, 'is_published': True,
            'website_id': cls.sitio.id, 'public_categ_ids': [(6, 0, cls.belleza.ids)], 'sale_ok': True,
            'image_1920': PIXEL,
            'description_ecommerce': '<h2>CREMA HIDRATANTE DE PRUEBA</h2><p>&nbsp;</p><p>Hidrata la piel.</p>'
                                     '<ul><li>Con aloe de prueba</li></ul><p>Disponible en bodega 300 unidades</p>',
        })
        cls.otro = cls.producto.copy({'name': 'CREMA DE NOCHE DE PRUEBA', 'is_published': True})

    def test_portada_por_categorias(self):
        html = self.url_open('/').text
        self.assertIn('o_vitrina_hero', html)
        self.assertIn('id="vitrina-belleza"', html, 'Cada categoría con productos tiene su sección.')
        self.assertIn('Novedades', html)
        self.assertIn('Crema Hidratante de Prueba', html)
        self.assertNotIn('ZZ-9001', html, 'La referencia del proveedor no se ve en la portada.')
        self.assertIn('id="visitanos"', html, 'El ancla de la cobertura sigue (la usa el asistente de la tienda).')

    def test_ficha_con_descripcion_ordenada(self):
        html = self.url_open(self.producto.website_url).text
        self.assertIn('o_vitrina_descripcion', html)
        self.assertIn('Hidrata la piel.', html)
        self.assertIn('Con aloe de prueba', html)
        self.assertNotIn('bodega 300', html, 'Las existencias del proveedor no salen.')
        titulo = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S).group(1)
        self.assertIn('Crema Hidratante de Prueba', titulo)
        self.assertNotIn('ZZ-9001', titulo, 'El título de la ficha va sin la referencia del proveedor.')
        self.assertIn('También te puede gustar', html)
        self.assertIn('Crema de Noche de Prueba', html, 'Los relacionados salen de la misma categoría.')

    def test_ficha_acordeon_entre_el_boton_y_la_entrega(self):
        """El orden que pidió el dueño: botón de comprar, luego Descripción y Detalles plegables, luego la entrega."""
        html = self.url_open(self.producto.website_url).text
        boton = html.index('id="add_to_cart"')
        acordeon = html.index('o_vitrina_acordeon')
        sellos = html.index('o_dcasa_sellos')
        self.assertLess(boton, acordeon)
        self.assertLess(acordeon, sellos)
        self.assertRegex(html, r'<details[^>]*o_vitrina_descripcion[^>]*open', 'La descripción va abierta.')
        self.assertRegex(html, r'<summary>\s*<span>Detalles</span>')
        self.assertIn('Hidrata la piel.', html[acordeon:sellos], 'La descripción va dentro del acordeón.')
        # Nada repetido: un solo botón de comprar en la ficha y la descripción una sola vez.
        self.assertEqual(html.count('id="add_to_cart"'), 1)
        self.assertEqual(html.count('Hidrata la piel.'), 1)
        self.assertNotIn('o_vitrina_puntos', html)
        self.assertNotIn('o_dcasa_ficha_descripcion', html, 'La descripción plegada de antes no sale.')

    def test_beneficios_sin_inventar(self):
        beneficios = self.sitio._vitrina_beneficios()
        titulos = [b['titulo'] for b in beneficios]
        self.assertIn('Entrega a domicilio', titulos)
        if not self.sitio._dcasa_whatsapp_numero():
            self.assertNotIn('Te ayudamos', titulos, 'Sin número de WhatsApp, no se ofrece.')

    def test_el_nombre_guardado_no_cambia(self):
        self.assertEqual(self.producto.name, 'CREMA HIDRATANTE DE PRUEBA REF ZZ-9001')
        self.assertIn('ZZ-9001', self.producto._dcasa_nombre_cliente(), 'Fuera del sitio sigue entera.')

    def test_apagada_vuelve_la_portada_de_antes(self):
        self.sitio.dcasa_vitrina_activa = False
        html = self.url_open('/').text
        self.assertNotIn('o_vitrina_hero', html)
        self.assertNotRegex(html, r'id="wrapwrap"[^>]*\bo_vitrina\b', 'Sin la marca, los estilos nuevos no se aplican.')
        self.assertIn('o_dcasa_home', html, 'La portada de antes, tal cual.')
        ficha = self.url_open(self.producto.website_url).text
        self.assertNotIn('o_vitrina_descripcion', ficha)

    def test_agregar_de_un_clic_desde_la_portada(self):
        """La tarjeta lleva el «Agregar» de un clic (el mismo formulario de antes) y el precio + ITBMS."""
        html = self.url_open('/').text
        self.assertIn('action="/dcasa/carrito/agregar"', html)
        self.assertIn(f'name="product_template_id" value="{self.producto.id}"', html)
