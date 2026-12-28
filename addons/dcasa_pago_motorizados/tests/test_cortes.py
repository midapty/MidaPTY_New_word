from datetime import date

from odoo.tests import BaseCase, tagged

from ..motor import cortes


@tagged('post_install', '-at_install')
class TestCortes(BaseCase):

    def test_ultimo_y_proximo(self):
        casos = [
            # hoy, cada, cierra, último, próximo (el 26-dic-2026 es sábado)
            (date(2026, 12, 26), 'dia', 6, date(2026, 12, 26), date(2026, 12, 26)),
            (date(2026, 12, 26), 'semana', 6, date(2026, 12, 20), date(2026, 12, 27)),
            (date(2026, 12, 26), 'semana', 5, date(2026, 12, 26), date(2026, 12, 26)),
            (date(2026, 12, 26), 'quincena', 6, date(2026, 12, 15), date(2026, 12, 31)),
            (date(2026, 12, 15), 'quincena', 6, date(2026, 12, 15), date(2026, 12, 15)),
            (date(2026, 12, 14), 'quincena', 6, date(2026, 11, 30), date(2026, 12, 15)),
            (date(2026, 12, 30), 'mes', 6, date(2026, 11, 30), date(2026, 12, 31)),
            (date(2027, 1, 1), 'mes', 6, date(2026, 12, 31), date(2027, 1, 31)),
            (date(2028, 2, 29), 'mes', 6, date(2028, 2, 29), date(2028, 2, 29)),
            (date(2028, 2, 28), 'quincena', 6, date(2028, 2, 15), date(2028, 2, 29)),
        ]
        for hoy, cada, cierra, ultimo, proximo in casos:
            with self.subTest(hoy=hoy, cada=cada, cierra=cierra):
                self.assertEqual(cortes.ultimo_corte(hoy, cada, cierra), ultimo)
                self.assertEqual(cortes.proximo_corte(hoy, cada, cierra), proximo)

    def test_frecuencia_desconocida(self):
        with self.assertRaises(ValueError):
            cortes.es_corte(date(2026, 12, 1), 'nunca')
