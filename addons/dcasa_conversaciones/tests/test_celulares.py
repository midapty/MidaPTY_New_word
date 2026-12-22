"""El celular es la llave del cliente: Panamá se normaliza a 8 dígitos; otro país no se confunde con Panamá."""
from odoo.tests import BaseCase, tagged

from ..models import celulares as C


@tagged('post_install', '-at_install')
class TestCelulares(BaseCase):

    def test_panama_con_y_sin_prefijo(self):
        for texto in ('50760000001', '+507 6000-0001', '6000-0001', '60000001', '507-6000-0001', ' 6000 0001 '):
            with self.subTest(texto=texto):
                self.assertEqual(C.interpretar(texto), ('pa', '60000001'))

    def test_otro_pais_no_se_corta_a_ocho_digitos(self):
        # Socios se quedaría con los últimos 8 dígitos y lo confundiría con un celular de Panamá.
        self.assertEqual(C.interpretar('13055550123'), ('intl', '13055550123'))
        self.assertEqual(C.interpretar('+57 300 123 4567'), ('intl', '573001234567'))
        self.assertNotEqual(C.interpretar('13055557831'), C.interpretar('78315556'))

    def test_lo_que_no_es_un_numero(self):
        for texto in ('', None, 'hola', '123', '1234567890123456', '+++', '0000'):
            with self.subTest(texto=texto):
                self.assertEqual(C.interpretar(texto), (None, ''))

    def test_el_identificador_de_quien_no_muestra_su_celular_no_es_un_numero(self):
        # Las cifras del segundo y el tercero serían un celular de Panamá: el mensaje le llegaría a otra persona.
        for texto in ('PA.13491208655302741918', 'PA.50760000001', 'PA.6000abc0001', 'US.ENT.13055550123'):
            with self.subTest(texto=texto):
                self.assertTrue(C.es_id_sin_celular(texto))
                self.assertEqual(C.interpretar(texto), (None, ''))
        for texto in ('50760000001', '+507 6000-0001', 'Cel. 6000-0001', 'PA.', 'PA.1\n', '', None):
            with self.subTest(texto=texto):
                self.assertFalse(C.es_id_sin_celular(texto))

    def test_mismo_numero(self):
        self.assertTrue(C.mismo_numero('50760000001', '6000-0001'))
        self.assertTrue(C.mismo_numero('+507 6000-0001', '60000001'))
        self.assertFalse(C.mismo_numero('50760000001', '50778311920'))
        self.assertFalse(C.mismo_numero('hola', 'hola'))
        self.assertFalse(C.mismo_numero('13055550123', '50760000001'))

    def test_para_mostrar(self):
        self.assertEqual(C.para_mostrar('pa', '60000001'), '+507 6000-0001')
        self.assertEqual(C.para_mostrar('intl', '13055550123'), '+13055550123')
        self.assertEqual(C.para_mostrar(None, ''), '')
