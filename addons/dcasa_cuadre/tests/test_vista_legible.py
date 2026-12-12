"""El cuadre se lee entero en el celular: cabeceras que se parten (no «Qué se rev…») y título dentro de la hoja."""
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestVistaLegible(TransactionCase):

    def test_la_lista_del_cuadre_envuelve_y_la_hoja_trae_titulo(self):
        arch = self.env.ref('dcasa_cuadre.cuadre_revision_form').arch
        self.assertIn('o_dcasa_lista_legible', arch)
        self.assertIn('o_dcasa_titulo_visible', arch)
