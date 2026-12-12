"""Los números del panel salen con el formato de la tienda (el idioma de la persona), no fijos en inglés.

Antes, Inicio y las pantallas de métricas escribían «$2,650.00» mientras las listas escribían «$ 2.650,00».
Todo formateador pasa por ``formatoTienda`` (cifras_que_suben.js), que toma la coma/punto decimal y el separador de
miles de ``localization``.
"""
from pathlib import Path

from odoo.tests import TransactionCase, tagged

JS = Path(__file__).resolve().parents[1] / 'static' / 'src' / 'js'


@tagged('post_install', '-at_install')
class TestFormatoTienda(TransactionCase):

    def test_ningun_numero_queda_fijo_en_ingles(self):
        sueltos = [f.name for f in sorted(JS.glob('*.js'))
                   if f.name != 'cifras_que_suben.js' and 'Intl.NumberFormat("en-US"' in f.read_text()]
        self.assertFalse(sueltos, 'Usa formatoTienda(): estos archivos formatean en inglés: %s' % sueltos)

    def test_el_formateador_usa_la_separacion_de_la_tienda(self):
        fuente = (JS / 'cifras_que_suben.js').read_text()
        self.assertIn('export function formatoTienda', fuente)
        self.assertIn('localization.decimalPoint', fuente)
        self.assertIn('localization.thousandsSep', fuente)

    def test_el_dinero_lleva_el_espacio_fino_como_las_listas(self):
        for nombre in ('inicio.js', 'por_dia.js'):
            self.assertIn('\\u00a0', (JS / nombre).read_text(), nombre)
