"""Tarjetas de la portada (v3, aprobada): «Quedan pocas» o «Agotado» sobre la foto, con la
misma regla y las mismas palabras que la ficha (``_dcasa_disponibilidad_ficha``), nunca el número. «Disponible» no se
pinta. La etiqueta va después del nombre en el HTML (el lector de pantalla dice primero qué es)."""
from lxml import html as lhtml

from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestDisponibilidadEnLaPortada(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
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
