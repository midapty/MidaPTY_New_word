"""La vitrina: la portada por categorías, la ficha con su descripción y los nombres sin referencia del proveedor."""
import base64
import io
import re

from PIL import Image, ImageDraw

from odoo.tests import HttpCase, tagged

PIXEL = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII='


def _foto_de_estudio():
    """Una foto con fondo blanco y el producto al centro, en base64."""
    imagen = Image.new('RGB', (200, 200), (255, 255, 255))
    ImageDraw.Draw(imagen).ellipse((60, 60, 140, 140), fill=(201, 162, 39))
    salida = io.BytesIO()
    imagen.save(salida, 'PNG')
    return base64.b64encode(salida.getvalue())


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

    def test_hero_con_una_sola_idea(self):
        """Arriba, un solo mensaje y un solo botón, con las categorías reales; sin el mosaico de productos sueltos."""
        estudio = self.producto.copy({
            'name': 'SERUM DE ESTUDIO', 'is_published': True, 'image_1920': _foto_de_estudio(),
            'website_sequence': 999999,   # queda detrás de las otras de su categoría
        })
        self.assertTrue(estudio.dcasa_foto_fondo_limpio)
        self.assertFalse(self.producto.dcasa_foto_fondo_limpio)
        html = self.url_open('/').text
        hero = re.search(r'<section[^>]*o_vitrina_hero.*?</section>', html, re.S).group(0)
        self.assertEqual(len(re.findall(r'<h1\b', html)), 1, 'Una sola idea: un solo título principal.')
        self.assertEqual(hero.count('class="btn'), 1, 'Un solo botón en el hero.')
        self.assertIn('Ver el catálogo', hero)
        self.assertIn('o_vitrina_hero_cat', hero)
        self.assertIn(self.belleza.name, hero)
        self.assertNotIn('o_vitrina_mosaico', html)
        self.assertNotIn('o_vitrina_burbujas', html, 'Las categorías ya van en el hero: no se repiten debajo.')
        # La foto de la categoría es la de fondo blanco, aunque haya otras antes.
        self.assertIn(f'/web/image/product.template/{estudio.id}/image_512', hero)
        self.assertIn('Date ese gusto', hero, 'El titular que eligió el dueño.')
        self.assertNotIn('WhatsApp', hero, 'WhatsApp vive en el pie y en el asistente, no en el hero.')

    def test_favoritos_solo_con_productos_estrella(self):
        """«Nuestros favoritos» sale solo con productos marcados como estrella, con su frase y viñetas reales."""
        # Cada visita con su propia dirección: la portada del visitante se guarda un rato en caché.
        self.assertNotIn('vitrina-favoritos', self.url_open('/?antes=1').text, 'Sin estrellas, la sección no sale.')
        self.producto.dcasa_estrella = True
        html = self.url_open('/?despues=1').text
        seccion = re.search(r'<section[^>]*vitrina-favoritos.*?</section>', html, re.S).group(0)
        self.assertIn('Nuestros favoritos', seccion)
        self.assertIn('Crema Hidratante de Prueba', seccion)
        self.assertIn('Hidrata la piel.', seccion, 'La primera frase de su descripción, tal cual.')
        self.assertIn('Con aloe de prueba', seccion, 'Sus viñetas, tal cual.')
        self.assertNotIn('Crema de Noche de Prueba', seccion, 'Solo los marcados.')

    def test_ficha_de_un_producto_estrella(self):
        normal = self.url_open(self.producto.website_url).text
        self.assertNotIn('o_vitrina_ficha_estrella', normal)
        self.producto.dcasa_estrella = True
        ficha = self.url_open(self.producto.website_url).text
        self.assertIn('o_vitrina_ficha_estrella', ficha)
        self.assertIn('o_vitrina_insignia_favorito', ficha)
        self.sitio.dcasa_vitrina_activa = False
        self.assertNotIn('o_vitrina_ficha_estrella', self.url_open(self.producto.website_url).text)

    def test_hero_lista_de_categorias(self):
        lista = self.env['website']._vitrina_hero_lista
        tres = [{'nombre': 'Belleza'}, {'nombre': 'Hogar'}, {'nombre': 'Salud'}]
        self.assertEqual(lista(tres), 'Belleza, hogar y salud')
        self.assertEqual(lista([{'nombre': 'Belleza'}]), 'Belleza')
        self.assertEqual(lista([]), '')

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
