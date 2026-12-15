"""El escáner «Cero D'CASA visible»: reconoce el nombre del molde, ignora los identificadores técnicos y respeta las
excepciones con motivo."""
import os
import subprocess
import sys
import tempfile
import unittest

ESCANER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'escaner_dcasa.py')
MOLDE = "D'" + "CASA"


def correr(raiz, *extra):
    r = subprocess.run([sys.executable, '-I', ESCANER, raiz, *extra], capture_output=True, text=True, check=False)
    return r.returncode, r.stdout


class EscanerTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.raiz = self.dir.name
        self.permitidos = os.path.join(self.raiz, 'permitidos.txt')
        open(self.permitidos, 'w').close()

    def tearDown(self):
        self.dir.cleanup()

    def escribir(self, nombre, texto):
        ruta = os.path.join(self.raiz, nombre)
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, 'w', encoding='utf-8') as f:
            f.write(texto)

    def test_encuentra_el_nombre_visible(self):
        self.escribir('addons/x/models/a.py', f'TEXTO = "Hola, somos {MOLDE}"\n')
        codigo, salida = correr(self.raiz, '--ejecucion', '--permitidos', self.permitidos)
        self.assertEqual(codigo, 1)
        self.assertIn('addons/x/models/a.py:1', salida)

    def test_encuentra_el_nombre_con_el_apostrofe_escapado_y_tommalo(self):
        escapado = MOLDE.replace("'", "\\'")
        self.escribir('addons/x/models/a.py', f"TEXTO = '{escapado}'\n")
        self.assertEqual(correr(self.raiz, '--ejecucion', '--permitidos', self.permitidos)[0], 1)
        self.escribir('addons/x/models/a.py', 'TEXTO = "Hola, somos ' + 'To' + 'mmalo"\n')
        self.assertEqual(correr(self.raiz, '--ejecucion', '--permitidos', self.permitidos)[0], 1)

    def test_ignora_identificadores_tecnicos_y_variables(self):
        self.escribir('addons/x/models/a.py',
                      "from odoo.addons.dcasa_base import x\nif casa.mismo_telefono(1):\n    y = 'X-Dcasa-Correo'\n")
        self.assertEqual(correr(self.raiz, '--ejecucion', '--permitidos', self.permitidos)[0], 0)

    def test_en_ejecucion_no_cuentan_comentarios_ni_pruebas(self):
        self.escribir('addons/x/models/a.py', f'# historia: {MOLDE}\n"""\nNo es de {MOLDE}\n"""\n')
        self.escribir('addons/x/tests/test_a.py', f'PROHIBIDO = "{MOLDE}"\n')
        self.escribir('addons/x/views/v.xml', f'<odoo>\n<!--\n  {MOLDE}\n-->\n</odoo>\n')
        self.assertEqual(correr(self.raiz, '--ejecucion', '--permitidos', self.permitidos)[0], 0)
        self.assertEqual(correr(self.raiz, '--permitidos', self.permitidos)[0], 1)   # sin --ejecucion sí cuentan

    def test_vigila_los_rastros_del_molde_que_una_persona_ve(self):
        """Nombres de archivo que baja el cliente, el nombre de un servidor MCP y la jerga de otro negocio: aunque el
        identificador técnico («dcasa») no cuente por sí solo, pegado a esos nombres sí es un rastro visible."""
        molde = 'dca' + 'sa'
        visibles = [
            f'NOMBRE = "cotizacion-{molde}.pdf"\n',
            f'NOMBRE = "mi-cuarto-{molde}.jpg"\n',
            f'AYUDA = "Sube el envios-{molde}.html"\n',
            f'NOMBRE = "brian-{molde}"\n',
            'MENU = "Zona de ' + 'Ataque"\n',
            'MENU = "Precios en combo (camas y colchones)"\n',
        ]
        for texto in visibles:
            with self.subTest(texto=texto):
                self.escribir('addons/x/models/a.py', texto)
                codigo, salida = correr(self.raiz, '--ejecucion', '--permitidos', self.permitidos)
                self.assertEqual(codigo, 1, texto)
                self.assertIn('addons/x/models/a.py:1', salida)

    def test_los_rastros_neutros_pasan(self):
        self.escribir('addons/x/models/a.py', 'NOMBRES = ["cotizacion.pdf", "mi-cuarto.jpg", "brian", "Seguimiento de '
                                              'ventas"]\n')
        self.assertEqual(correr(self.raiz, '--ejecucion', '--permitidos', self.permitidos)[0], 0)

    def test_excepcion_con_motivo(self):
        self.escribir('addons/x/models/a.py', f'TEXTO = "{MOLDE}"\n')
        with open(self.permitidos, 'w') as f:
            f.write('archivo: addons/x/models/a.py | motivo de prueba\n')
        self.assertEqual(correr(self.raiz, '--ejecucion', '--permitidos', self.permitidos)[0], 0)

    def test_excepcion_sin_motivo_es_error(self):
        with open(self.permitidos, 'w') as f:
            f.write('archivo: addons/x/models/a.py\n')
        self.assertNotIn(correr(self.raiz, '--permitidos', self.permitidos)[0], (0, 1))

    def test_el_repositorio_esta_limpio(self):
        raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        codigo, salida = correr(raiz, '--ejecucion')
        self.assertEqual(codigo, 0, salida[:2000])


if __name__ == '__main__':
    unittest.main()
