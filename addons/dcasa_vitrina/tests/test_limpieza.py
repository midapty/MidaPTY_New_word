"""El nombre y la descripción ordenados (limpieza.py): solo se quita u ordena, nunca se agrega."""
from odoo.tests import BaseCase, tagged

from ..limpieza import frase_corta, nombre_sin_codigo, ordenar_descripcion


@tagged('post_install', '-at_install')
class TestLimpieza(BaseCase):

    def test_nombre_sin_referencia(self):
        casos = {
            'Set Pijama Short 2 Piezas  REF52408': 'Set Pijama Short 2 Piezas',
            'Body Talla Grande sin Mangas Ref JE-8761': 'Body Talla Grande sin Mangas',
            'Rosario Unisex Oro Laminado REF0159-60': 'Rosario Unisex Oro Laminado',
            'Cadena+medallon VIRGEN3D LSD0049-014-50': 'Cadena+medallon VIRGEN3D',
            'Esclava Corazon Oro Laminado 0211-19': 'Esclava Corazon Oro Laminado',
        }
        for antes, despues in casos.items():
            self.assertEqual(nombre_sin_codigo(antes), despues)

    def test_nombre_con_medidas_se_queda(self):
        for nombre in ('Acondicionador Karsell 16FL', 'Crema 2000ML', 'Toalla 70x140', 'Serum 30'):
            self.assertEqual(nombre_sin_codigo(nombre), nombre)
        self.assertEqual(nombre_sin_codigo('REF123'), 'REF123', 'Si no queda nada, vuelve el original.')
        self.assertFalse(nombre_sin_codigo(False))

    def test_descripcion_ordenada(self):
        html = ('<h2>CREMA REF A-1</h2><p>&nbsp;</p><h2>UNA CREMA MUY SUAVE PARA TODO EL DÍA</h2><p></p>'
                '<p style="color:red">Hidrata la piel.</p><p>disponible en bodega 500 unidades.</p>'
                '<p>Mira las fotos en https://drive.google.com/x</p>'
                '<ul><li>Con aloe</li><li>Sin perfume</li></ul>')
        texto, puntos = ordenar_descripcion(html, 'CREMA REF A-1')
        self.assertNotIn('&nbsp;', texto)
        self.assertNotIn('<p></p>', texto)
        self.assertNotIn('style=', texto)
        self.assertNotIn('bodega', texto, 'Las existencias del proveedor no son del cliente.')
        self.assertNotIn('drive.google', texto)
        self.assertNotIn('<h2', texto, 'Los títulos bajan a dos tamaños (h3 y h4).')
        self.assertIn('<h3>Una crema muy suave para todo el día</h3>', texto, 'Las MAYÚSCULAS van como frase.')
        self.assertNotIn('REF A-1', texto, 'El primer título repetía el nombre: sobra.')
        self.assertIn('Hidrata la piel.', texto)
        self.assertEqual(puntos, ['Con aloe', 'Sin perfume'])

    def test_descripcion_vacia(self):
        self.assertEqual(ordenar_descripcion(False), ('', []))
        self.assertEqual(ordenar_descripcion('<p>&nbsp;</p>')[1], [])

    def test_frase_corta_para_la_tarjeta_estrella(self):
        texto = '<p>Seca y alisa en un solo paso. Tiene tres temperaturas.</p><ul><li>2000 W</li></ul>'
        self.assertEqual(frase_corta(texto, 'Cepillo secador'), 'Seca y alisa en un solo paso.')
        # Si solo repite el nombre, no sirve.
        nombre = 'FAJA BODY ALTO CONTROL FUERTE BS064'
        self.assertEqual(frase_corta('<p>Faja body de control fuerte BS064</p>', nombre), '')
        # No se corta a medias: una frase muy larga no sale.
        self.assertEqual(frase_corta('<p>' + 'palabra ' * 40 + '</p>', 'Algo'), '')
        self.assertEqual(frase_corta('', 'Algo'), '')
        self.assertEqual(frase_corta('<ul><li>Solo viñetas</li></ul>', 'Algo'), '')
