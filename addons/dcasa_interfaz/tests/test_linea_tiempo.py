"""Línea de tiempo del pedido y de la factura: el historial va abajo, en una tarjeta, y se puede esconder."""
from pathlib import Path

from odoo.tests import TransactionCase, tagged

FUENTES = Path(__file__).resolve().parents[1] / 'static' / 'src'


@tagged('post_install', '-at_install')
class TestLineaTiempo(TransactionCase):

    def test_js_decide_linea_de_tiempo_para_pedido_y_factura(self):
        js = (FUENTES / 'js' / 'actividad.js').read_text()
        self.assertIn('CON_LINEA_DE_TIEMPO = ["sale.order", "account.move"]', js)
        self.assertIn('BOTTOM_CHATTER', js)
        self.assertIn('Línea de tiempo', js)

    def test_boton_usa_el_texto_del_modelo(self):
        xml = (FUENTES / 'xml' / 'actividad.xml').read_text()
        self.assertIn('dcasaTextoActividad', xml)
        self.assertIn('o_dcasa_actividad_boton', xml)

    def test_estilos_de_la_tarjeta(self):
        scss = (FUENTES / 'scss' / 'pantallas.scss').read_text()
        self.assertIn('Línea de tiempo', scss)
        self.assertIn('.o-mail-Form-chatter:not(.o-aside)', scss)

    def test_formulario_en_dos_columnas(self):
        arch = self.env['sale.order'].get_view(view_type='form')['arch']
        self.assertIn('o_dcasa_pedido_insignias', arch)
