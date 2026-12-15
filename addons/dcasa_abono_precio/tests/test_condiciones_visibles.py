"""Las condiciones del abono solo se ven con el abono elegido (no estorban con «Pagar todo hoy»)."""
from lxml import etree

from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open


@tagged('post_install', '-at_install')
class TestCondicionesVisibles(TransactionCase):

    def test_la_regla_de_estilo_esconde_las_condiciones_sin_abono(self):
        with file_open('dcasa_abono_precio/static/src/scss/abono.scss') as archivo:
            scss = ' '.join(archivo.read().split())
        self.assertIn(':not(:has(input[name=forma][value=abono]:checked)) .o_dcasa_abono_condiciones { display: none; '
                      '}',
                      scss)

    def test_las_condiciones_siguen_en_la_pantalla_de_pago(self):
        """Siguen en el HTML (con su casilla de aceptar): es el estilo, y no el servidor, el que las muestra según la
        opción marcada, para que también sirva sin JavaScript."""
        arch = etree.tostring(self.env.ref('dcasa_abono_precio.pago_selector').arch_db and
                              etree.fromstring(self.env.ref('dcasa_abono_precio.pago_selector').arch_db),
                              encoding='unicode')
        self.assertIn('o_dcasa_abono_condiciones', arch)
        self.assertIn('o_dcasa_abono_acepta', arch)


@tagged('post_install', '-at_install')
class TestAvisoSinMetodoDePago(TransactionCase):

    def test_el_aviso_amable_se_arma_en_todos_los_idiomas(self):
        """La herencia no debe depender del texto en inglés (en español el original ya viene traducido)."""
        vista = self.env.ref('payment.no_pms_available_warning')
        for idioma in ('en_US', 'es_419'):
            with self.subTest(idioma):
                arch = vista.with_context(lang=idioma)._get_combined_arch()
                texto = etree.tostring(arch, encoding='unicode')
                self.assertIn('Escríbenos', texto)
                self.assertNotIn('contact the website administrator', texto)
