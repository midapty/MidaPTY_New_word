"""«Hacer inventario»: las cabeceras y los nombres se leen enteros en el celular (se parten, no se cortan con «…»)."""
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestListaLegible(TransactionCase):

    def test_el_inventario_a_contar_y_sus_diferencias_envuelven(self):
        for xmlid in ('dcasa_existencias.conteo_linea_list', 'dcasa_existencias.conteo_aplicar_form'):
            self.assertIn('o_dcasa_lista_legible', self.env.ref(xmlid).arch, xmlid)
