"""Brian con el envío por provincia: ver, cargar tarifas y encender. Las cifras de aquí son DE PRUEBA."""
from odoo import Command
from odoo.addons.dcasa_abono_precio.models.ajustes import PARAMETRO_EXIGIDO
from odoo.addons.dcasa_brian.models.registro import BrianError
from odoo.addons.website_dcasa.tests.test_plazo_entrega import PlazoDatos
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged

from ..models.herramientas_zonas import BLOQUEADAS_A_AGENTES

LISTA_PROPIO = 'Colón; 8.00; pago 4.50\nColón; Portobelo; sin cobertura\nChiriquí; sin cobertura'
LISTA_MENSAJERIA = 'Colón; Portobelo; 7.00; 5 días\nChiriquí; David; 9.50; 2 días'


@tagged('post_install', '-at_install')
class TestHerramientasZonas(PlazoDatos, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_plazo()
        cls.website = cls.env['website'].search([('company_id', '=', cls.env.company.id)], limit=1)
        cls.website.write({'dcasa_envio_gratis': False, 'dcasa_flete_activo': False})
        cls.pago = cls.env.ref('payment.payment_provider_transfer').sudo()
        cls.pago.write({'state': 'enabled', 'is_published': True})
        cls.gerencia = new_test_user(cls.env, login='zonas_gerencia', groups='dcasa_base.group_gerencia')
        cls.equipo = new_test_user(cls.env, login='zonas_equipo', groups='base.group_user')
        cls.producto = cls.mueble.product_tmpl_id
        cls.producto.write({'is_published': True, 'list_price': 60.0})
        cls.barato = cls.producto.copy({'name': 'Muestra barata', 'list_price': 5.0, 'is_published': True})
        cls.Herramientas = cls.env['brian.herramientas'].with_user(cls.gerencia)

    def cargar(self):
        for servicio, lista in (('propio', LISTA_PROPIO), ('mensajeria', LISTA_MENSAJERIA)):
            respuesta = self.Herramientas.ejecutar('cargar_tarifas_de_envio', {'servicio': servicio, 'lista': lista})
            self.assertTrue(respuesta['ok'], respuesta)
        return respuesta

    def encender(self, **argumentos):
        datos = {'empresa': 'Mensajería Zeta', 'envio_en_el_precio': 8, 'con_abono': True, **argumentos}
        return self.Herramientas.ejecutar('encender_envio_por_provincia', datos)

    def test_cargar_dos_veces_no_repite_y_se_ve_quien_llega(self):
        self.assertEqual(self.cargar()['datos']['nuevas'], 2)
        self.assertEqual(self.cargar()['datos'], {'mensaje': 'Tarifas nuevas: 0. Actualizadas: 2.', 'nuevas': 0,
                                                  'actualizadas': 2})
        ver = self.Herramientas.ejecutar('ver_envio_por_provincia', {'provincia': 'colon', 'lugar': 'Portobelo'})
        quien = {q['quien']: q for q in ver['datos']['quien_llega']}
        self.assertEqual(quien['Reparto propio']['estado'], 'Sin cobertura')
        self.assertEqual((quien['Mensajería a domicilio']['estado'], quien['Mensajería a domicilio']['dias']),
                         ('Se ofrece', 5))
        self.assertFalse(ver['datos']['encendido'])
        self.assertFalse(ver['datos']['falta_para_encender'])

    def test_un_renglon_malo_no_carga_nada(self):
        respuesta = self.Herramientas.ejecutar('cargar_tarifas_de_envio', {
            'servicio': 'propio', 'lista': 'Colón; 8.00\nNarnia; 3.00'})
        self.assertFalse(respuesta['ok'])
        self.assertFalse(self.env['dcasa.envio.zona.tarifa'].search_count([]))

    def test_sin_tarifas_o_sin_el_envio_del_precio_no_enciende(self):
        self.assertIn('las tarifas del reparto propio', str(self.encender()))
        self.cargar()
        self.assertIn('lo paga dos veces', str(self.encender(envio_en_el_precio=None)))
        self.website.dcasa_envio_gratis = True
        self.assertIn('Envío gratis en todo Panamá', str(self.encender()))
        self.website.dcasa_envio_gratis = False
        self.env['payment.provider'].search([]).is_published = False
        self.assertIn('pagar por adelantado', str(self.encender()))
        self.assertFalse(self.website.dcasa_zonas_activo)

    def test_no_enciende_con_la_entrega_a_domicilio_apagada(self):
        self.cargar()
        self.env['delivery.carrier'].search([('dcasa_por_cotizar', '=', True)]).is_published = False
        with self.assertRaisesRegex(BrianError, 'métodos de envío'):
            self.Herramientas._h_encender_envio_por_provincia(empresa='Zeta', envio_en_el_precio=8)

    def test_las_condiciones_se_leen_en_el_permiso_y_quedan_escritas(self):
        self.cargar()
        self.Herramientas.ejecutar('ajustar_envio_por_provincia', {
            'condiciones_del_abono': 'Pagas lo que falta al recibir.\nLo ves antes de pagar.', 'hora_de_corte': 15,
            'pago_si_no_entrego': 2})
        accion = self.env['brian.accion'].search([('herramienta', '=', 'ajustar_envio_por_provincia')])
        self.assertEqual(accion.estado, 'por_confirmar')
        resumen = accion.with_user(self.gerencia).resumen
        self.assertIn('Pagas lo que falta al recibir.', resumen)
        self.assertIn('15:00', resumen)
        self.assertFalse(self.env.company._dcasa_abono_condiciones_lista())
        respuesta = self.Herramientas.confirmar(accion.id)
        self.assertTrue(respuesta['ok'], respuesta)
        self.assertEqual(len(self.env.company._dcasa_abono_condiciones_lista()), 2)
        self.assertEqual((self.website.dcasa_zonas_corte, self.website.dcasa_zonas_pago_intento), (15, 2))
        self.assertFalse(self.website.dcasa_zonas_activo)
        # Con las condiciones ya escritas, el permiso para encender no dice que faltan.
        self.encender()
        accion = self.env['brian.accion'].search([('herramienta', '=', 'encender_envio_por_provincia')])
        self.assertNotIn('Faltan las condiciones', accion.with_user(self.gerencia).resumen)

    def test_un_ajuste_malo_o_vacio_no_guarda_nada(self):
        for datos in ({}, {'hora_de_corte': 24}, {'pago_si_no_entrego': -1}):
            respuesta = self.Herramientas.ejecutar('ajustar_envio_por_provincia', datos)
            if respuesta['ok']:
                accion = self.env['brian.accion'].search([('herramienta', '=', 'ajustar_envio_por_provincia')])
                respuesta = self.Herramientas.confirmar(accion.id)
            self.assertFalse(respuesta['ok'], datos)
        self.assertFalse(self.website.dcasa_zonas_corte)

    def test_un_kit_tambien_dice_que_trae_el_envio(self):
        combo = self.env['product.combo'].create({
            'name': 'Pieza', 'combo_item_ids': [Command.create({'product_id': self.mueble.id})]})
        kit = self.env['product.template'].create({
            'name': 'Kit de prueba', 'type': 'combo', 'list_price': 50, 'is_published': True, 'sale_ok': True,
            'combo_ids': [Command.set(combo.ids)]})
        self.cargar()
        self.Herramientas._h_encender_envio_por_provincia(empresa='Zeta', envio_en_el_precio=8)
        self.assertEqual(kit.dcasa_envio_parte, 8)

    def test_encender_espera_a_una_persona_y_deja_todo_puesto(self):
        self.cargar()
        self.encender()
        accion = self.env['brian.accion'].search([('herramienta', '=', 'encender_envio_por_provincia')])
        self.assertEqual(accion.estado, 'por_confirmar')
        self.assertFalse(self.website.dcasa_zonas_activo)
        self.assertIn('MUESTRA BARATA', accion.with_user(self.gerencia).resumen.upper())
        self.assertIn('Faltan las condiciones del abono', accion.with_user(self.gerencia).resumen)
        respuesta = self.Herramientas.confirmar(accion.id)
        self.assertTrue(respuesta['ok'], respuesta)
        self.assertTrue(self.website._dcasa_zonas_rige())
        self.assertEqual(self.website.dcasa_zonas_empresa, 'Mensajería Zeta')
        self.assertEqual((self.producto.dcasa_envio_parte, self.producto.list_price), (8, 60))
        self.assertFalse(self.barato.dcasa_envio_parte)
        reglas = self.env['dcasa.abono.reglas']._vigentes()
        self.assertEqual((reglas['activo'], reglas['modo'], len(reglas['tramos'])), (True, 'total', 3))
        self.assertTrue(self.env['ir.config_parameter'].get_param(PARAMETRO_EXIGIDO))
        # Encendido, una lista nueva ya no entra por aquí; y apagarlo no borra nada.
        respuesta = self.Herramientas.ejecutar('cargar_tarifas_de_envio', {'servicio': 'propio', 'lista': 'Colón; 1'})
        self.assertFalse(respuesta['ok'])
        self.Herramientas._h_encender_envio_por_provincia(encendido=False)
        self.assertFalse(self.website.dcasa_zonas_activo)
        self.assertEqual(self.env['dcasa.envio.zona.tarifa'].search_count([]), 5)

    def test_solo_gerencia_y_nunca_un_agente(self):
        nombres = {*BLOQUEADAS_A_AGENTES, 'ver_envio_por_provincia'}
        equipo = {h['name'] for h in self.env['brian.herramientas'].with_user(self.equipo).catalogo()}
        self.assertFalse(nombres & equipo)
        self.assertLessEqual(nombres, {h['name'] for h in self.Herramientas.catalogo()})
        especificaciones = self.env['brian.herramientas']._todas()
        for nombre in BLOQUEADAS_A_AGENTES:
            self.assertTrue(self.env['brian.agentes'].motivo_bloqueo(especificaciones[nombre]))
        self.assertFalse(especificaciones['ver_envio_por_provincia']['agentes'])
        with self.assertRaises(AccessError):
            self.env['dcasa.envio.zona.cargar'].with_user(self.equipo)._guardar('propio', 'colon', LISTA_PROPIO)
