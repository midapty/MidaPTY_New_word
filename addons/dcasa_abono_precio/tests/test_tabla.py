"""La tabla de rangos: nace vacía, versiones inmutables, solo hacia adelante, solo Gerencia."""
import json
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

from .comun import TABLA

CONFIG_DIAS = 'dcasa_abono_precio.dias_de_despacho'


@tagged('post_install', '-at_install')
class TestTabla(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Reglas = cls.env['dcasa.abono.reglas']
        cls.gerencia = new_test_user(cls.env, login='abono_gerencia',
                                   groups='base.group_user,dcasa_base.group_gerencia')
        cls.vendedor = new_test_user(cls.env, login='abono_vend',
                                 groups='base.group_user,sales_team.group_sale_salesman')

    def test_el_titulo_de_la_pantalla_de_ajustes_no_es_el_nombre_tecnico(self):
        """Salía «dcasa.abono.ajustes,NewId_0x…» arriba de la pantalla."""
        pantalla = self.env['dcasa.abono.ajustes'].with_user(self.gerencia).new({})
        self.assertEqual(pantalla.display_name, 'Abono mínimo por precio')
        self.assertNotIn('NewId', pantalla.display_name)

    def test_la_fabrica_nace_vacia_sin_cifras(self):
        datos = json.load(open(__import__('odoo.addons.dcasa_abono_precio.models.abono_reglas',
                                           fromlist=['x']).RUTA_FABRICA))
        self.assertIsNone(datos['rangos'])
        self.assertIsNone(datos['abonoActivo'])
        vigente = self.Reglas._vigentes()
        self.assertFalse(vigente['activo'])
        self.assertEqual(vigente['rangos'], [])

    def test_gerencia_guarda_y_queda_una_version(self):
        antes = self.Reglas.search_count([])
        version = self.Reglas.with_user(self.gerencia)._guardar_desde_pantalla(True, TABLA, 'prueba')
        self.assertEqual(self.Reglas.search_count([]), antes + 1)
        vigente = self.Reglas._vigentes()
        self.assertTrue(vigente['activo'])
        self.assertEqual(vigente['rangos'], sorted(TABLA))
        self.assertIn('abono_gerencia', version.autor)

    def test_guardar_lo_mismo_no_crea_version(self):
        self.Reglas._guardar_desde_pantalla(True, TABLA, 'a')
        n = self.Reglas.search_count([])
        self.assertFalse(self.Reglas._guardar_desde_pantalla(True, TABLA, 'b'))
        self.assertEqual(self.Reglas.search_count([]), n)

    def test_un_vendedor_no_ve_ni_guarda(self):
        with self.assertRaises(AccessError):
            self.Reglas.with_user(self.vendedor)._guardar_desde_pantalla(True, TABLA, 'x')
        with self.assertRaises(AccessError):
            self.Reglas.with_user(self.vendedor).search([])

    def test_rangos_malos_no_guardan_nada(self):
        n = self.Reglas.search_count([])
        with self.assertRaises(UserError) as cm:
            self.Reglas._guardar_desde_pantalla(True, [(25, 50, 10), (25, 70, 15)], 'x')
        self.assertIn('se cruzan', str(cm.exception))
        with self.assertRaises(UserError):
            self.Reglas._guardar_desde_pantalla(True, [(25, 50, 30)], 'x')
        with self.assertRaises(UserError):
            self.Reglas._guardar_desde_pantalla(True, [], 'encender sin rangos')
        self.assertEqual(self.Reglas.search_count([]), n)

    def test_las_versiones_no_se_editan_ni_se_borran(self):
        version = self.Reglas._guardar_desde_pantalla(True, TABLA, 'x')
        with self.assertRaises(UserError):
            version.write({'motivo': 'otro'})
        with self.assertRaises(UserError):
            version.unlink()
        with self.assertRaises(UserError):
            version.rango_ids[:1].write({'abono_min': 1.0})
        with self.assertRaises(UserError):
            version.rango_ids[:1].unlink()

    def test_volver_a_sin_abono_es_una_version_y_conserva_el_historial(self):
        self.Reglas._guardar_desde_pantalla(True, TABLA, 'x')
        n = self.Reglas.search_count([])
        self.Reglas._volver_a_sin_abono('apagar')
        self.assertEqual(self.Reglas.search_count([]), n + 1)
        self.assertFalse(self.Reglas._vigentes()['activo'])
        with self.assertRaises(UserError):
            self.Reglas._volver_a_sin_abono('otra vez')

    def test_la_version_vista_evita_pisar_un_cambio_ajeno(self):
        self.Reglas._guardar_desde_pantalla(True, TABLA, 'x')
        vista = self.Reglas._vigentes()['version']
        self.Reglas._guardar_desde_pantalla(True, [(25, 50, 11)], 'otro', version_vista=vista)
        with self.assertRaises(UserError):
            self.Reglas._guardar_desde_pantalla(True, TABLA, 'viejo', version_vista=vista)

    def test_solo_hacia_adelante_una_version_futura_no_rige_todavia(self):
        self.Reglas._guardar_desde_pantalla(True, TABLA, 'x')
        manana = fields.Datetime.now() + timedelta(days=1)
        self.Reglas._guardar_desde_pantalla(True, [(25, 50, 11)], 'futura', vigente_desde=manana)
        self.assertEqual(self.Reglas._vigentes()['rangos'], sorted(TABLA))
        self.assertEqual(self.Reglas._vigentes(ahora=manana + timedelta(hours=1))['rangos'], [(25.0, 50.0, 11.0)])

    def test_una_version_danada_se_salta(self):
        self.Reglas._guardar_desde_pantalla(True, TABLA, 'buena')
        with self.assertLogs('odoo.addons.dcasa_abono_precio.models.abono_reglas', 'ERROR') as registro:
            mala = self.Reglas._registrar('ajuste', True, [(25, 50, 10), (25, 70, 15)], 'dañada')
            self.assertTrue(mala)
            self.assertEqual(self.Reglas._vigentes()['rangos'], sorted(TABLA))
        self.assertIn('se cruzan', registro.output[0])

    def test_dias_de_despacho_vacio_no_muestra_frase(self):
        from odoo.addons.dcasa_abono_precio.models.ajustes import frase_de_despacho
        param = self.env['ir.config_parameter'].sudo()
        param.set_param(CONFIG_DIAS, '')
        self.assertFalse(frase_de_despacho(self.env))
        param.set_param(CONFIG_DIAS, '3')
        self.assertEqual(frase_de_despacho(self.env), 'Tu pedido se despacha en 3 días hábiles.')
        param.set_param(CONFIG_DIAS, '1')
        self.assertIn('1 día hábil', frase_de_despacho(self.env))
        param.set_param(CONFIG_DIAS, '-2')
        self.assertFalse(frase_de_despacho(self.env))

    def test_los_tramos_aprobados_se_ponen_con_un_boton_y_no_rigen_solos(self):
        pantalla = self.env['dcasa.abono.ajustes'].with_user(self.gerencia).create({})
        self.assertEqual((pantalla.modo, pantalla.activo, len(pantalla.tramo_ids)), ('precio', False, 0))
        pantalla.action_poner_propuesta()
        self.assertEqual((pantalla.modo, pantalla.piso, pantalla.activo), ('total', 34, False))
        self.assertEqual(sorted(pantalla.tramo_ids.mapped(lambda t: (t.hasta, t.porcentaje))),
                         [(0, 35), (40, 45), (80, 40)])
        self.assertFalse(self.Reglas._vigentes()['version'])
        pantalla.activo = True
        pantalla.action_guardar()
        vigente = self.Reglas._vigentes()
        self.assertEqual((vigente['activo'], vigente['modo'], vigente['piso']), (True, 'total', 34))
        version = self.Reglas.search([], limit=1)
        self.assertIn('siempre más del 34 %', version.resumen)
        for registro in (version, version.tramo_ids[:1]):
            with self.assertRaises(UserError):
                registro.write({'piso' if registro == version else 'porcentaje': 1})
        with self.assertRaises(UserError):
            version.tramo_ids.unlink()
        with self.assertRaises(UserError):
            self.env['dcasa.abono.tramo'].create({'reglas_id': version.id, 'hasta': 1, 'porcentaje': 1})
        with self.assertRaises(UserError):
            self.Reglas._guardar_desde_pantalla(True, TABLA, 'sin tramos', modo='total')
        # Volver a sin abono también limpia los tramos.
        self.Reglas._volver_a_sin_abono('apagar')
        self.assertEqual(self.Reglas._vigentes()['tramos'], [])
