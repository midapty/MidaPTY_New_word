"""Lo ya construido sale encendido (el dueño, 2026-12-31): ``dcasa_base.encendido.encender_lo_listo``.

En MidaPTY lo corre el arranque con ``DCASA_ENCENDER_LO_LISTO=1`` (``docker/negocio.env``). Aquí se comprueba con lo
que haya instalado: solo ``dcasa_base`` (las piezas de otros módulos «esperan») o todo (el CI: se encienden todas)."""
import json
from unittest.mock import patch

from odoo.addons.dcasa_base import encendido
from odoo.addons.dcasa_base.encendido import PARAMETRO_HECHO, PIEZAS, encender_lo_listo, piezas_pendientes
from odoo.tests import TransactionCase, tagged

MODELOS = {'impulso': 'dcasa.impulso', 'sitio': 'website', 'empresa': 'res.company', 'juan': 'dcasa.juan.ajustes',
           'zona': 'dcasa.za.ajustes'}
# Los módulos que ponen los interruptores de la lista.
MODULOS = ('website_dcasa', 'dcasa_impulso', 'dcasa_ficha_venta', 'dcasa_cierre_venta', 'dcasa_invoice',
           'dcasa_conversaciones', 'dcasa_zona_ataque', 'dcasa_cobro_entrega')


@tagged('post_install', '-at_install')
class TestEncendido(TransactionCase):

    def _valor(self, donde, campo):
        if donde == 'parametro':
            return str(self.env['ir.config_parameter'].sudo().get_param(campo) or '').lower() in encendido.SI
        return bool(encendido._registro(self.env, donde)[campo])

    def _todo_instalado(self):
        return self.env['ir.module.module'].sudo().search_count(
            [('name', 'in', MODULOS), ('state', '=', 'installed')]) == len(MODULOS)

    def test_las_claves_no_se_repiten_y_cada_campo_existe(self):
        claves = [clave for clave, _donde, _campo, _nombre in PIEZAS]
        self.assertEqual(len(claves), len(set(claves)), 'Una clave repetida haría que una pieza nunca se encendiera.')
        for clave, donde, campo, nombre in PIEZAS:
            self.assertTrue(nombre, clave)
            if donde == 'parametro':
                self.assertIn(campo, encendido.MODULO_DEL_PARAMETRO, clave)
            elif self._todo_instalado():
                # Con todo instalado (el CI), un campo mal escrito o renombrado se nota aquí y no en producción.
                campos = self.env[MODELOS[donde]]._fields
                self.assertIn(campo, campos, f'{clave}: «{MODELOS[donde]}» no tiene «{campo}»')
                self.assertEqual(campos[campo].type, 'boolean', f'{clave}: «{campo}» no es un interruptor')

    def test_con_todo_instalado_no_queda_ninguna_esperando(self):
        if not self._todo_instalado():
            self.skipTest('Faltan módulos: las piezas de esos módulos esperan.')
        resultado = encender_lo_listo(self.env)
        self.assertFalse(resultado['esperan'] or resultado['fallaron'], resultado)
        self.assertFalse(piezas_pendientes(self.env))

    def test_enciende_todo_lo_instalado_una_sola_vez(self):
        self.assertTrue(piezas_pendientes(self.env))
        resultado = encender_lo_listo(self.env)
        self.assertFalse(resultado['fallaron'])
        hechas = json.loads(self.env['ir.config_parameter'].sudo().get_param(PARAMETRO_HECHO))
        tocadas = resultado['encendidas'] + resultado['ya_estaban']
        self.assertEqual(len(hechas), len(tocadas))
        for clave, donde, campo, nombre in PIEZAS:
            if clave in hechas:
                self.assertTrue(self._valor(donde, campo), f'«{nombre}» quedó apagada')
            else:
                self.assertIn(nombre, resultado['esperan'])
        # La segunda vez no hay nada que hacer.
        otra = encender_lo_listo(self.env)
        self.assertFalse(otra['encendidas'] or otra['ya_estaban'] or otra['fallaron'])
        self.assertEqual(otra['esperan'], resultado['esperan'])

    def test_lo_que_gerencia_apaga_despues_no_se_vuelve_a_encender(self):
        encender_lo_listo(self.env)
        hechas = json.loads(self.env['ir.config_parameter'].sudo().get_param(PARAMETRO_HECHO))
        de_registro = [(d, c) for clave, d, c, _n in PIEZAS if clave in hechas and d != 'parametro']
        if not de_registro:
            self.skipTest('Sin ningún módulo con interruptores instalado.')
        donde, campo = de_registro[-1]
        encendido._registro(self.env, donde).write({campo: False})
        encender_lo_listo(self.env)
        self.assertFalse(self._valor(donde, campo), 'Se volvió a encender lo que Gerencia apagó.')

    def test_una_pieza_que_revienta_no_frena_a_las_demas_y_se_reintenta(self):
        original = encendido._encender

        def revienta_la_primera(env, donde, campo):
            if (donde, campo) == PIEZAS[0][1:3]:
                raise ValueError('pieza rota')
            return original(env, donde, campo)

        with patch.object(encendido, '_encender', revienta_la_primera), self.assertLogs(encendido._logger, 'ERROR'):
            resultado = encender_lo_listo(self.env)
        self.assertEqual(resultado['fallaron'], [PIEZAS[0][3]])
        self.assertIn(PIEZAS[0][0], piezas_pendientes(self.env))
        # Sin la falla, el siguiente arranque la toma.
        self.assertFalse(encender_lo_listo(self.env)['fallaron'])

    def test_una_pieza_sin_su_modulo_espera_y_no_se_anota(self):
        fantasma = (('pieza_fantasma', 'sitio', 'dcasa_campo_que_no_existe', 'Pieza fantasma'),)
        with patch.object(encendido, 'PIEZAS', fantasma):
            resultado = encender_lo_listo(self.env)
            self.assertEqual(resultado['esperan'], ['Pieza fantasma'])
            self.assertEqual(piezas_pendientes(self.env), ['pieza_fantasma'])

    def test_un_parametro_mal_guardado_no_rompe(self):
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_HECHO, 'esto no es una lista')
        self.assertFalse(encender_lo_listo(self.env)['fallaron'])
        self.assertIsInstance(json.loads(self.env['ir.config_parameter'].sudo().get_param(PARAMETRO_HECHO)), list)
