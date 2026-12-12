"""«Asignar entregas» no frena al cerrar la pestaña con el aviso del navegador."""
from pathlib import Path

from odoo.tests import TransactionCase, tagged

JS = Path(__file__).resolve().parents[1] / 'static' / 'src' / 'js' / 'asignar_sin_aviso.js'


@tagged('post_install', '-at_install')
class TestAsignarSinAviso(TransactionCase):

    def test_la_vista_usa_el_controlador_sin_aviso(self):
        arch = self.env.ref('dcasa_choferes_auto.vista_sugerencia_form').arch
        self.assertIn('js_class="dcasa_asignar_form"', arch)

    def test_el_controlador_no_pide_confirmar_la_salida(self):
        fuente = JS.read_text()
        self.assertIn('async beforeUnload()', fuente)
        self.assertNotIn('preventDefault', fuente)
        self.assertNotIn('returnValue', fuente)
