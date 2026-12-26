"""Fotos parejas: la portada distingue la foto de estudio (fondo blanco y liso) de la que trae su propio fondo."""
import io

from PIL import Image, ImageDraw

from odoo.tests import BaseCase, tagged

from ..fotos import fondo_limpio


def _png(fondo, figura=(200, 30, 30), modo='RGB'):
    imagen = Image.new(modo, (100, 100), fondo)
    ImageDraw.Draw(imagen).rectangle((30, 30, 70, 70), fill=figura)
    salida = io.BytesIO()
    imagen.save(salida, 'PNG')
    return salida.getvalue()


@tagged('post_install', '-at_install')
class TestFondoLimpio(BaseCase):

    def test_fondo_blanco_con_el_producto_al_centro(self):
        self.assertTrue(fondo_limpio(_png((255, 255, 255))))

    def test_casi_blanco_tambien_cuenta(self):
        self.assertTrue(fondo_limpio(_png((246, 246, 244))))

    def test_fondo_de_color_o_foto_con_ambiente(self):
        self.assertFalse(fondo_limpio(_png((230, 200, 180))))
        self.assertFalse(fondo_limpio(_png((20, 30, 60))))

    def test_esquina_con_otra_cosa(self):
        imagen = Image.new('RGB', (100, 100), (255, 255, 255))
        ImageDraw.Draw(imagen).rectangle((0, 0, 15, 15), fill=(0, 0, 0))
        salida = io.BytesIO()
        imagen.save(salida, 'PNG')
        self.assertFalse(fondo_limpio(salida.getvalue()))

    def test_transparente_cuenta_como_blanco(self):
        self.assertTrue(fondo_limpio(_png((0, 0, 0, 0), figura=(200, 30, 30, 255), modo='RGBA')))

    def test_vacia_o_rota(self):
        self.assertFalse(fondo_limpio(b''))
        self.assertFalse(fondo_limpio(None))
        self.assertFalse(fondo_limpio(b'no es una foto'))
