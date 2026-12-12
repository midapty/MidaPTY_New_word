"""La campana de la barra superior: cuenta lo pendiente, solo lectura y con los permisos de cada menú.

* El método que cuenta es privado (no queda abierto por RPC) y la ruta ``/dcasa/alertas`` contesta a quien entró.
* Cada alerta sale solo si la persona VE ese menú; se cuenta sin ``sudo()``; un portal no recibe nada.
* Un módulo que falta, un campo que no existe o un error al contar apaga ESA alerta y las demás siguen.
* El tope: con tantos o más, el servidor deja de contar.
"""
import json
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError
from odoo.service.model import get_public_method
from odoo.tests import HttpCase, TransactionCase, tagged

from ..models import alertas as modulo
from .test_inicio_por_rol import crear_usuario

MENU_PREGUNTAS = 'dcasa_conversaciones.menu_dcasa_preguntas_pendientes'


def una_alerta(clave, menu, modelo, dominio):
    return ((clave, menu, modelo, dominio),)


@tagged('post_install', '-at_install')
class TestAlertas(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendedora = crear_usuario(cls.env, 'vendedora_alertas', 'dcasa_base.group_vendedora')
        cls.gerencia = crear_usuario(cls.env, 'gerencia_alertas', 'dcasa_base.group_gerencia')
        cls.portal = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Portal Alertas', 'login': 'portal_alertas',
            'group_ids': [Command.set([cls.env.ref('base.group_portal').id])]})

    def contar(self, usuario):
        return self.env['dcasa.alertas'].with_user(usuario)._contar()

    def claves(self, usuario):
        return {i['clave'] for i in self.contar(usuario)['items']}

    def test_el_metodo_es_privado(self):
        with self.assertRaises(AccessError):
            get_public_method(self.env['dcasa.alertas'], '_contar')

    def test_cada_alerta_apunta_a_un_menu_que_existe(self):
        for clave, xmlid, modelo, dominio in modulo.ALERTAS:
            with self.subTest(clave=clave):
                menu = self.env.ref(xmlid, raise_if_not_found=False)
                if menu is None:
                    self.skipTest(f'el módulo de «{clave}» no está instalado')
                self.assertTrue(menu.action, 'el menú abre una pantalla')
                self.assertEqual(menu.action.res_model, modelo, 'cuenta lo mismo que el menú muestra')
                for campo, _operador, _valor in dominio:
                    self.assertIn(campo, self.env[modelo]._fields)

    def test_un_portal_no_recibe_nada(self):
        self.assertEqual(self.contar(self.portal), {'total': 0, 'items': []})

    def test_sin_pendientes_la_lista_va_vacia(self):
        with patch.object(modulo, 'ALERTAS', una_alerta('nada', 'base.menu_administration', 'res.partner',
                                                       [('id', '<', 0)])):
            self.assertEqual(self.contar(self.gerencia), {'total': 0, 'items': []})

    def test_cuenta_las_preguntas_sin_respuesta_de_la_vendedora(self):
        if not self.env.ref(MENU_PREGUNTAS, raise_if_not_found=False):
            self.skipTest('dcasa_conversaciones no está instalado')
        Pregunta = self.env['dcasa.pregunta_pendiente'].sudo()
        antes = next((i['cantidad'] for i in self.contar(self.vendedora)['items'] if i['clave'] == 'preguntas'), 0)
        Pregunta.create({'texto': '¿Hacen envíos? (alerta 1)', 'clave': 'alerta-1', 'estado': 'nueva'})
        Pregunta.create({'texto': '¿Aceptan Yappy? (alerta 2)', 'clave': 'alerta-2', 'estado': 'nueva'})
        Pregunta.create({'texto': 'Ya contestada (alerta 3)', 'clave': 'alerta-3', 'estado': 'atendida'})
        datos = self.contar(self.vendedora)
        item = next(i for i in datos['items'] if i['clave'] == 'preguntas')
        self.assertEqual(item['cantidad'], antes + 2, 'solo las nuevas')
        self.assertEqual(item['menu_xmlid'], MENU_PREGUNTAS)
        self.assertEqual(item['menu_id'], self.env.ref(MENU_PREGUNTAS).id)
        self.assertEqual(datos['total'], sum(i['cantidad'] for i in datos['items']))

    def test_la_alerta_sale_solo_a_quien_ve_el_menu(self):
        # Descuentos por autorizar es de Gerencia: la vendedora no ve el menú, así que tampoco la alerta.
        menu = self.env.ref('dcasa_base.menu_dcasa_descuentos_por_autorizar')
        falsa = una_alerta('descuentos', 'dcasa_base.menu_dcasa_descuentos_por_autorizar', 'res.partner',
                           [('id', '>', 0)])
        with patch.object(modulo, 'ALERTAS', falsa):
            self.assertIn(menu.id, self.env['ir.ui.menu'].with_user(self.gerencia)._visible_menu_ids())
            self.assertNotIn(menu.id, self.env['ir.ui.menu'].with_user(self.vendedora)._visible_menu_ids())
            self.assertEqual(self.claves(self.gerencia), {'descuentos'})
            self.assertEqual(self.claves(self.vendedora), set())

    def test_un_modulo_ausente_un_campo_o_un_error_apagan_solo_esa_alerta(self):
        buenas = ('buena', 'base.menu_administration', 'res.partner', [('id', '>', 0)])
        malas = (
            ('sin_menu', 'modulo_que_no_existe.menu_x', 'res.partner', [('id', '>', 0)]),
            ('sin_modelo', 'base.menu_administration', 'modelo.que_no_existe', [('id', '>', 0)]),
            ('sin_campo', 'base.menu_administration', 'res.partner', [('campo_que_no_existe', '=', 1)]),
            ('con_error', 'base.menu_administration', 'res.partner', [('id', 'operador_raro', 1)]),
        )
        todas = malas[:2] + (buenas,) + malas[2:]
        with patch.object(modulo, 'ALERTAS', todas), self.assertLogs(modulo._logger, 'ERROR'):
            self.assertEqual(self.claves(self.env.ref('base.user_admin')), {'buena'})

    def test_el_tope_deja_de_contar(self):
        falsa = una_alerta('muchas', 'base.menu_administration', 'res.partner', [('id', '>', 0)])
        with patch.object(modulo, 'ALERTAS', falsa), patch.object(modulo, 'TOPE', 3):
            datos = self.contar(self.env.ref('base.user_admin'))
        self.assertEqual(datos['items'][0]['cantidad'], 3)
        self.assertEqual(datos['items'][0]['tope'], 3)

    def test_solo_lectura(self):
        """Contar no escribe nada: ni en los registros contados ni en el registro de cambios."""
        Partner = self.env['res.partner']
        falsa = una_alerta('leer', 'base.menu_administration', 'res.partner', [('id', '>', 0)])
        antes = Partner.search([]).mapped('write_date')
        mensajes = self.env['mail.message'].search_count([])
        with patch.object(modulo, 'ALERTAS', falsa):
            self.contar(self.env.ref('base.user_admin'))
        self.assertEqual(Partner.search([]).mapped('write_date'), antes)
        self.assertEqual(self.env['mail.message'].search_count([]), mensajes)


@tagged('post_install', '-at_install')
class TestAlertasPorHttp(HttpCase):

    def pedir(self):
        respuesta = self.url_open('/dcasa/alertas', data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': {}}),
                                  headers={'Content-Type': 'application/json'})
        return respuesta.json()

    def test_contesta_a_quien_entro(self):
        self.authenticate('admin', 'admin')
        cuerpo = self.pedir()
        self.assertNotIn('error', cuerpo, cuerpo)
        self.assertEqual(set(cuerpo['result']), {'total', 'items'})
        self.assertEqual(cuerpo['result']['total'], sum(i['cantidad'] for i in cuerpo['result']['items']))

    def test_no_contesta_a_quien_no_entro(self):
        self.assertIn('error', self.pedir())
