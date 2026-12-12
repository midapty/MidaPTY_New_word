"""Mi cuenta con la marca provisional neutra de Tommalo: fondo claro, letra oscura, el acento de relleno con letra
oscura y el gris suave; Poppins; nada del azul, el amarillo, el Anton ni el Oswald de D'CASA, ni fotos de
otro negocio."""
import re
from pathlib import Path

from PIL import Image

from odoo.tests import HttpCase, tagged

MODULO = Path(__file__).resolve().parents[1]
# Lo de D'CASA que no puede quedar en las hojas de estilo (marca provisional neutra de Tommalo).
DE_DCASA = re.compile(r'#1340B1|#FED00F|#0E2A6B|#0F3591|#0B2A6F|#0B2160|rgba?\(\s*19,\s*64,\s*177|\bAnton\b'
                      r'|\bOswald\b|\bInter\b', re.I)
# El acento y el gris suave de Tommalo son RELLENO: nunca color de letra, borde ni aro.
RELLENO_COMO_LETRA = re.compile(r'(?<![-\w])(?:color|border(?:-[a-z]+)*|outline(?:-color)?)\s*:[^;{]*'
                                r'(?:#F3E3A6|#C9A227|var\(--o-dcbt-(?:accent|sage)\)|var\(--dcc-acento\)'
                                r'|\$[a-z]+-(?:accent|sage)\b(?!-))', re.I)


def sin_comentarios(scss):
    return re.sub(r'//[^\n]*', '', re.sub(r'/\*.*?\*/', '', scss, flags=re.S))


def revisar_hoja(caso, ruta, de_tommalo=('#F3E3A6', '#0f1e3d', 'Poppins')):
    """La hoja no trae nada de D'CASA, sí los colores y la letra de Tommalo, y no usa el relleno como letra."""
    texto = sin_comentarios((MODULO / ruta).read_text(encoding='utf-8'))
    caso.assertEqual(DE_DCASA.findall(texto), [], f'{ruta}: queda la marca de D’CASA')
    for valor in de_tommalo:
        caso.assertIn(valor.lower(), texto.lower(), f'{ruta}: falta {valor} de la marca Tommalo')
    caso.assertEqual(RELLENO_COMO_LETRA.findall(texto), [], f'{ruta}: el acento o el gris suave como letra o borde')


@tagged('post_install', '-at_install')
class TestMarcaMiCuenta(HttpCase):

    def test_la_hoja_de_mi_cuenta(self):
        revisar_hoja(self, 'static/src/scss/mi_cuenta.scss', ('#F3E3A6', '#0f1e3d', '#FFFFFF', '#C9A227', 'Poppins'))

    def test_la_cabecera_ya_no_lleva_la_foto_del_sofa(self):
        html = self.url_open('/mi-cuenta').text
        self.assertIn('o_dcasa_mc', html)
        self.assertNotIn('split-hoy', html, 'la foto de la sala (D’CASA) no sale en Mi cuenta')

    def test_el_nombre_del_modulo_no_es_el_de_la_plantilla_de_origen(self):
        modulo = self.env['ir.module.module'].search([('name', '=', MODULO.name)])
        self.assertTrue(modulo.shortdesc.startswith('Tommalo — '), modulo.shortdesc)
        self.assertNotIn("D'CASA", modulo.shortdesc + (modulo.summary or ''))

    def test_el_icono_del_modulo_con_los_colores_de_la_marca(self):
        icono = Image.open(MODULO / 'static/description/icon.png').convert('RGB')
        colores = {color for _n, color in icono.getcolors(2 ** 20)}
        self.assertIn((38, 38, 38), colores, 'el oscuro')
        self.assertIn((212, 212, 212), colores, 'el acento')
        self.assertFalse(colores & {(19, 64, 177), (254, 208, 15)}, 'ni el azul ni el amarillo de D’CASA')
