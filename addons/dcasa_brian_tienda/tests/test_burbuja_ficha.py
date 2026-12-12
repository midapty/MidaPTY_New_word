"""En la ficha del celular la burbuja del asistente sube sobre la barra fija de «Agregar al carrito»."""
from pathlib import Path

from odoo.tests import TransactionCase, tagged

SCSS = Path(__file__).resolve().parents[1] / 'static' / 'src' / 'scss' / 'brian_tienda.scss'


@tagged('post_install', '-at_install')
class TestBurbujaFicha(TransactionCase):

    def test_la_burbuja_sube_en_la_ficha_del_celular(self):
        fuente = SCSS.read_text()
        self.assertIn('body:has(#product_detail) .o_dcbt_burbuja', fuente)
        self.assertIn('5.75rem', fuente)
