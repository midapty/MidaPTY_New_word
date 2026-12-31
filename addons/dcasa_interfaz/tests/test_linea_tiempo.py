"""Línea de tiempo de la factura y panel de mensajes del pedido: el historial va abajo, en una tarjeta, y se puede
esconder.

La línea de tiempo del PEDIDO es la de dcasa_pedidos (una sola): aquí el pedido no arranca con el panel a la vista."""
from pathlib import Path

from odoo.tests import TransactionCase, tagged

FUENTES = Path(__file__).resolve().parents[1] / 'static' / 'src'


@tagged('post_install', '-at_install')
class TestLineaTiempo(TransactionCase):

    def test_js_decide_linea_de_tiempo_solo_para_la_factura(self):
        js = (FUENTES / 'js' / 'actividad.js').read_text()
        self.assertIn('CON_LINEA_DE_TIEMPO = ["account.move"]', js)
        # Desde el 2026-12-31 el panel abre a la DERECHA en pantallas anchas (ningún modelo lo fuerza abajo); abajo
        # queda para las pantallas angostas.
        self.assertIn('PANEL_ABAJO = []', js)
        self.assertIn('export function disposicionDelPanel(', js)
        self.assertIn('ANCHO_PANEL_AL_LADO = 1280', js)
        self.assertIn('BOTTOM_CHATTER', js)
        self.assertIn('Línea de tiempo', js)

    def test_boton_usa_el_texto_del_modelo(self):
        xml = (FUENTES / 'xml' / 'actividad.xml').read_text()
        self.assertIn('dcasaTextoActividad', xml)
        self.assertIn('o_dcasa_actividad_boton', xml)

    def test_estilos_de_la_tarjeta(self):
        scss = (FUENTES / 'scss' / 'pantallas.scss').read_text()
        self.assertIn('Línea de tiempo', scss)
        self.assertIn('Mensajes y notas', scss)
        self.assertIn('.o-mail-Form-chatter:not(.o-aside)', scss)

    def test_formulario_en_dos_columnas(self):
        arch = self.env['sale.order'].get_view(view_type='form')['arch']
        if 'dcasa_estado_simple' in arch:
            # Con dcasa_pedidos el estado simple reemplaza a las insignias de entrega y facturación.
            self.assertNotIn('o_dcasa_pedido_insignias', arch)
        else:
            self.assertIn('o_dcasa_pedido_insignias', arch)
