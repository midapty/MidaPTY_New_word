"""Tarjetas de la portada (v3, aprobada): «Quedan pocas» o «Agotado» sobre la foto, con la
misma regla y las mismas palabras que la ficha (``_dcasa_disponibilidad_ficha``), nunca el número. «Disponible» no se
pinta. La etiqueta va después del nombre en el HTML (el lector de pantalla dice primero qué es)."""
import base64
import io

from lxml import html as lhtml
from PIL import Image

from odoo.addons.website_dcasa.tests.vitrina_apagada import apagar_vitrina
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestDisponibilidadEnLaPortada(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        apagar_vitrina(cls.env)
        Plantilla = cls.env['product.template']
        base = {'type': 'consu', 'is_storable': True, 'sale_ok': True, 'is_published': True,
                'allow_out_of_stock_order': True, 'list_price': 89.99}
        # Primero en «Lo más buscado» (website_sequence más bajo que el catálogo).
        cls.muchas = Plantilla.create({**base, 'name': 'ZZPORTADA CON MUCHAS', 'website_sequence': -6000})
        cls.pocas = Plantilla.create({**base, 'name': 'ZZPORTADA CON POCAS', 'website_sequence': -5999})
        cls.agotada = Plantilla.create({**base, 'name': 'ZZPORTADA AGOTADA', 'website_sequence': -5998})
        ubicacion = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1).lot_stock_id
        for plantilla, cantidad in ((cls.muchas, 12), (cls.pocas, 2)):
            cls.env['stock.quant']._update_available_quantity(plantilla.product_variant_id, ubicacion, cantidad)

    def test_quedan_pocas_y_agotado_sobre_la_foto_y_nunca_el_numero(self):
        arbol = lhtml.fromstring(self.url_open('/').text)
        for plantilla, estado, texto in ((self.muchas, None, None),
                                         (self.pocas, 'pocas', 'Quedan pocas'),
                                         (self.agotada, 'agotado', 'Agotado')):
            with self.subTest(producto=plantilla.name):
                tarjetas = arbol.xpath(
                    f'//article[contains(@class, "o_dcasa_pcard")][.//h3/a[@href="{plantilla.website_url}"]]')
                self.assertTrue(tarjetas, f'la portada no trae la tarjeta de {plantilla.name}')
                etiquetas = tarjetas[0].xpath('.//p[contains(@class, "o_dcasa_pcard_estado")]')
                if estado is None:
                    self.assertFalse(etiquetas, '«Disponible» no se pinta')
                    continue
                self.assertEqual(len(etiquetas), 1)
                etiqueta = etiquetas[0]
                self.assertEqual(etiqueta.get('data-estado'), estado)
                self.assertEqual(etiqueta.text_content().strip(), texto)
                self.assertNotRegex(etiqueta.text_content(), r'\d', 'nunca el número de existencias')
                anterior = etiqueta.getprevious()
                self.assertEqual(anterior.tag, 'h3', 'va después del nombre')


@tagged('post_install', '-at_install')
class TestAgotadoEnLaListaDeLaTienda(HttpCase):
    """/shop: la tarjeta dice «Agotado» cuando no hay existencias (antes solo lo decía la ficha)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        apagar_vitrina(cls.env)

    def test_la_lista_de_la_tienda_dice_agotado_solo_en_lo_agotado(self):
        Plantilla = self.env['product.template']
        base = {'type': 'consu', 'is_storable': True, 'sale_ok': True, 'is_published': True, 'list_price': 25.0}
        hay = Plantilla.create({**base, 'name': 'ZZTIENDA CON EXISTENCIA', 'website_sequence': -7000})
        nada = Plantilla.create({**base, 'name': 'ZZTIENDA SIN EXISTENCIA', 'website_sequence': -6999})
        ubicacion = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1).lot_stock_id
        self.env['stock.quant']._update_available_quantity(hay.product_variant_id, ubicacion, 12)
        arbol = lhtml.fromstring(self.url_open('/shop?search=ZZTIENDA').text)

        def tarjeta(plantilla):
            return arbol.xpath(
                f'//form[contains(@class, "oe_product_cart")][.//a[@href="{plantilla.website_url}"]]')

        con, sin = tarjeta(nada), tarjeta(hay)
        self.assertTrue(con and sin, 'la lista de la tienda no trae las dos tarjetas')
        self.assertEqual(con[0].text_content().count('Agotado'), 1, 'lo agotado dice «Agotado»')
        self.assertEqual(sin[0].text_content().count('Agotado'), 0, 'lo que hay no lo dice')
        self.assertTrue(con[0].xpath('.//*[contains(@class, "o_dcasa_tienda_agotado")]'))
        self.assertFalse(sin[0].xpath('.//*[contains(@class, "o_dcasa_tienda_agotado")]'))


@tagged('post_install', '-at_install')
class TestNovedadesDelHeroConExistencias(HttpCase):
    """El carrusel del hero, cuando nadie eligió productos (website_dcasa, ``_dcasa_hero_automaticos``): las novedades
    con existencias van primero; lo agotado va después y, si todo está agotado, sale igual (la portada no se queda sin
    fotos). Lo que no controla inventario no se agota."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        apagar_vitrina(cls.env)
        cls.sitio = cls.env.ref('website.default_website')
        cls.env['dcasa.portada.diapositiva'].search([]).unlink()
        # Solo los productos de esta prueba: así el orden no depende de lo que traiga la base.
        cls.env['product.template'].search([('is_published', '=', True)]).write({'is_published': False})
        salida = io.BytesIO()
        Image.new('RGB', (600, 600), (200, 170, 60)).save(salida, 'PNG')
        base = {'type': 'consu', 'is_storable': True, 'sale_ok': True, 'is_published': True, 'list_price': 19.5,
                'allow_out_of_stock_order': True, 'image_1920': base64.b64encode(salida.getvalue())}
        Plantilla = cls.env['product.template']
        cls.vieja_con = Plantilla.create({**base, 'name': 'ZZHERO VIEJA CON EXISTENCIAS'})
        cls.agotada = Plantilla.create({**base, 'name': 'ZZHERO AGOTADA'})
        cls.sin_inventario = Plantilla.create({**base, 'name': 'ZZHERO SIN INVENTARIO', 'is_storable': False})
        cls.nueva_agotada = Plantilla.create({**base, 'name': 'ZZHERO NUEVA AGOTADA'})
        cls.ubicacion = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.env.company.id)], limit=1).lot_stock_id

    def _fotos(self):
        respuesta = self.url_open('/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn('PENDIENTE', respuesta.text)
        arbol = lhtml.fromstring(respuesta.text)
        return arbol.xpath('//div[contains(@class, "o_dcasa_vitrina_fotos")]/div'
                           '//a[contains(@class, "o_dcasa_vitrina_enlace")]/@href')

    def test_sin_existencias_salen_igual_las_mas_nuevas_primero(self):
        todas = self.nueva_agotada | self.sin_inventario | self.agotada | self.vieja_con
        todas.write({'is_storable': True})
        self.assertEqual(self.sitio._dcasa_hero_automaticos(), tuple(todas.ids))
        self.assertEqual(self._fotos(), todas.mapped('website_url'))

    def test_con_existencias_van_primero_y_lo_agotado_despues(self):
        self.env['stock.quant']._update_available_quantity(self.vieja_con.product_variant_id, self.ubicacion, 7)
        # La selección vive en memoria y los movimientos de existencias no la tiran: se pone al día sola en un par de
        # minutos (website_dcasa, SEGUNDOS_SELECCION). Aquí se tira a mano para no esperar.
        self.registry.clear_cache()
        orden = self.sin_inventario | self.vieja_con | self.nueva_agotada | self.agotada
        self.assertEqual(self.sitio._dcasa_hero_automaticos(), tuple(orden.ids))
        self.assertEqual(self._fotos(), orden.mapped('website_url'))
        precio = lhtml.fromstring(self.url_open('/').text).xpath(
            '//div[contains(@class, "o_dcasa_vitrina_foto")]//p[contains(@class, "o_dcasa_vitrina_precio")]')[0]
        self.assertIn('19.50', precio.text_content())
        self.assertIn('ITBMS', precio.text_content())
