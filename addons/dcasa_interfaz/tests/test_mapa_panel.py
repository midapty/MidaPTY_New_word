"""El mapa del panel (data/mapa_panel.json): la forma de lo que recibe la barra lateral, que cada xmlid exista, que cada
rol vea solo lo suyo y que arriba no haya más de 7 grupos."""
import json
import re

from odoo import Command
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged
from odoo.tools.misc import file_path

from ..models.panel import RUTA_MAPA, leer_mapa

ROLES = {
    'vendedor': ('dcasa_base.group_vendedora',),
    'caja': ('dcasa_base.group_caja',),
    'gerencia': ('dcasa_base.group_gerencia',),
    'administrador': ('base.group_system', 'sales_team.group_sale_manager', 'account.group_account_manager',
                      'stock.group_stock_manager'),
    'empleado': (),
}
GRUPOS_ESPERADOS = ['inicio', 'pedidos', 'envios', 'productos', 'clientes', 'conversaciones', 'marketing', 'analisis',
                    'descuentos', 'contenido', 'tienda', 'finanzas']
NOMBRES = {'Inicio', 'Ventas', 'Envíos', 'Productos', 'Clientes', 'Conversaciones', 'Marketing', 'Análisis',
           'Descuentos', 'Contenido', 'Tienda online', 'Finanzas'}


def _entradas(mapa):
    for grupo in mapa['grupos']:
        yield from grupo['apps']
    yield from mapa['fijos']


@tagged('post_install', '-at_install')
class TestMapaPanel(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.mapa = leer_mapa()
        base = cls.env.ref('base.group_user')
        cls.usuarios = {}
        for rol, grupos in ROLES.items():
            cls.usuarios[rol] = cls.env['res.users'].with_context(no_reset_password=True).create({
                'name': f'Panel {rol}', 'login': f'panel_{rol}', 'lang': 'es_419',
                'group_ids': [Command.set((base | cls.env['res.groups'].browse(
                    [cls.env.ref(g).id for g in grupos])).ids)]})

    def panel(self, rol, depurando=False):
        return self.env['dcasa.panel'].with_user(self.usuarios[rol])._armar(self.mapa, depurando)

    # --- El archivo -----------------------------------------------------------------------------

    def test_el_archivo_tiene_los_grupos_pedidos_y_los_fijos(self):
        self.assertEqual(self.mapa['version'], 1)
        self.assertEqual(self.mapa['visibles_arriba'], 7)
        claves = [g['clave'] for g in self.mapa['grupos'] if not g.get('recoge_el_resto')]
        self.assertEqual(claves, GRUPOS_ESPERADOS)
        self.assertEqual({g['nombre'] for g in self.mapa['grupos'] if g['clave'] in GRUPOS_ESPERADOS}, NOMBRES)
        self.assertEqual([f['xmlid'] for f in self.mapa['fijos']],
                         ['dcasa_sencillez.menu_que_quiero_hacer', 'dcasa_guia.menu_guia',
                          'dcasa_brian.menu_brian_raiz', 'base.menu_administration'])
        self.assertEqual(sum(1 for g in self.mapa['grupos'] if g.get('recoge_el_resto')), 1)

    def test_cada_xmlid_de_un_modulo_instalado_existe_y_es_un_menu(self):
        """Un xmlid mal escrito (o de un menú que cambió de nombre en Odoo) no sale en la barra y nadie se entera:
        aquí se vigila. Los de módulos que no están instalados se saltan (el mapa los filtra)."""
        revisados = 0
        for entrada in _entradas(self.mapa):
            modulo = entrada['xmlid'].split('.')[0]
            if not self.env['ir.module.module'].search_count([('name', '=', modulo), ('state', '=', 'installed')]):
                continue
            menu = self.env.ref(entrada['xmlid'], raise_if_not_found=False)
            self.assertTrue(menu, f"{entrada['xmlid']}: el módulo está instalado pero el menú no existe")
            self.assertEqual(menu._name, 'ir.ui.menu', entrada['xmlid'])
            revisados += 1
        self.assertGreater(revisados, 8)

    def test_ningun_xmlid_se_repite_y_cada_icono_existe(self):
        vistos = set()
        for entrada in _entradas(self.mapa):
            self.assertNotIn(entrada['xmlid'], vistos, f"{entrada['xmlid']} está dos veces en el mapa")
            vistos.add(entrada['xmlid'])
        iconos = {e['icono'] for e in _entradas(self.mapa)} | {g['icono'] for g in self.mapa['grupos']}
        for icono in iconos:
            self.assertRegex(icono, r'^[a-z0-9-]+$')
            self.assertTrue(file_path(f'dcasa_interfaz/static/src/img/lucide/{icono}.svg'), icono)

    def test_los_iconos_de_lucide_son_autoalojados_con_su_licencia(self):
        licencia = open(file_path('dcasa_interfaz/static/src/img/lucide/LICENSE.txt'), encoding='utf-8').read()
        self.assertIn('ISC License', licencia)
        self.assertIn('Lucide Icons and Contributors', licencia)
        svg = open(file_path('dcasa_interfaz/static/src/img/lucide/house.svg'), encoding='utf-8').read()
        self.assertIn('stroke="currentColor"', svg)
        self.assertNotRegex(svg, r'https?://(?!www\.w3\.org)')

    def test_el_mapa_no_nombra_a_otro_negocio(self):
        texto = open(file_path(RUTA_MAPA), encoding='utf-8').read()
        self.assertFalse(re.search(r"(?i)d['’´`]\s?casa|d\s+casa|baby\s?caleb", texto))

    # --- Lo que recibe la barra -----------------------------------------------------------------

    def test_la_forma_es_la_del_contrato(self):
        panel = self.panel('administrador')
        self.assertEqual(set(panel), {'visibles_arriba', 'grupos', 'fijos'})
        self.assertEqual(panel['visibles_arriba'], 7)
        self.assertTrue(panel['grupos'])
        for grupo in panel['grupos']:
            self.assertEqual(set(grupo) - {'secciones', 'en_el_tablero'}, {'clave', 'nombre', 'icono', 'apps'})
            self.assertTrue(grupo['apps'], f"{grupo['clave']}: un grupo sin entradas no debe salir")
            for app in grupo['apps']:
                self.assertEqual(set(app), {'id', 'xmlid', 'nombre', 'icono'})
                self.assertIsInstance(app['id'], int)
                self.assertTrue(app['nombre'])
        for fijo in panel['fijos']:
            self.assertEqual(set(fijo), {'id', 'xmlid', 'nombre', 'icono'})
        json.dumps(panel)  # viaja como JSON en session_info

    def test_cada_persona_ve_solo_los_menus_que_odoo_le_deja_ver(self):
        Menu = self.env['ir.ui.menu']
        for rol, usuario in self.usuarios.items():
            for depurando in (False, True):
                visibles = Menu.with_user(usuario)._visible_menu_ids(depurando)
                panel = self.panel(rol, depurando)
                for app in [a for g in panel['grupos'] for a in g['apps']] + panel['fijos']:
                    self.assertIn(app['id'], visibles, f"{rol}: «{app['nombre']}» ({app['xmlid']}) no es de su menú")

    def test_el_empleado_sin_rol_no_ve_lo_de_gerencia_ni_lo_de_administracion(self):
        xmlids = {a['xmlid'] for g in self.panel('empleado')['grupos'] for a in g['apps']}
        xmlids |= {f['xmlid'] for f in self.panel('empleado')['fijos']}
        self.assertFalse(xmlids & {'dcasa_interfaz.menu_estadisticas', 'base.menu_administration',
                                   'mail.menu_root_discuss', 'base.menu_management'})
        admin = {f['xmlid'] for f in self.panel('administrador')['fijos']}
        self.assertIn('base.menu_administration', admin)

    def test_el_chat_interno_y_aplicaciones_solo_salen_para_quien_corresponde(self):
        def xmlids(rol, depurando):
            return {a['xmlid'] for g in self.panel(rol, depurando)['grupos'] for a in g['apps']}
        for depurando in (False, True):
            self.assertNotIn('mail.menu_root_discuss', xmlids('vendedor', depurando))
            self.assertNotIn('base.menu_management', xmlids('vendedor', depurando))
            self.assertIn('base.menu_management', xmlids('administrador', depurando))
            self.assertIn('mail.menu_root_discuss', xmlids('gerencia', depurando))

    def test_un_grupo_sin_entradas_no_sale_y_arriba_no_hay_mas_de_siete(self):
        for rol in ROLES:
            panel = self.panel(rol)
            claves = [g['clave'] for g in panel['grupos']]
            self.assertEqual(len(claves), len(set(claves)))
            arriba = panel['grupos'][:panel['visibles_arriba']]
            self.assertLessEqual(len(arriba), 7, rol)
        # Con todo visible hay más de 7: el resto va bajo «Ver más» (lo corta la barra con ``visibles_arriba``).
        self.assertGreater(len(self.panel('administrador')['grupos']), 7)

    def test_los_siete_de_arriba_son_los_que_propuso_la_duena(self):
        """Inicio, Ventas, Envíos, Productos, Clientes, Conversaciones (pedido del dueño, 2026-12-31: con su propio
        menú, fuera de Tienda online) y Marketing van a la vista; el resto, en «Ver más».
        (No todos los módulos están instalados en toda base de pruebas: se compara con lo que sí está.)"""
        panel = self.panel('administrador')
        claves = [g['clave'] for g in panel['grupos']]
        orden = [c for c in GRUPOS_ESPERADOS + ['mas'] if c in claves]
        self.assertEqual(claves, orden, 'los grupos salen en el orden del mapa')
        propuestos = ['inicio', 'pedidos', 'envios', 'productos', 'clientes', 'conversaciones', 'marketing']
        a_la_vista = [c for c in propuestos if c in claves]
        resto = [c for c in claves if c not in propuestos]
        self.assertEqual(claves[:7], a_la_vista + resto[:7 - len(a_la_vista)])

    def test_una_app_nueva_que_el_mapa_no_conoce_cae_en_mas_herramientas(self):
        accion = self.env['ir.actions.act_window'].create({'name': 'Prueba del mapa', 'res_model': 'res.partner'})
        raiz = self.env['ir.ui.menu'].create({'name': 'App de prueba del mapa', 'sequence': 900,
                                              'action': f'ir.actions.act_window,{accion.id}'})
        self.env['ir.model.data'].create({'name': 'menu_prueba_mapa', 'module': 'dcasa_interfaz', 'model': 'ir.ui.menu',
                                          'res_id': raiz.id})
        self.env.registry.clear_cache()
        panel = self.panel('administrador')
        recoge = [g for g in panel['grupos'] if g['clave'] == 'mas'][0]
        self.assertIn(raiz.id, [a['id'] for a in recoge['apps']])

    def test_los_nombres_de_los_menus_son_los_del_panel(self):
        self.assertEqual(self.env.ref('sale.sale_menu_root').with_context(lang='es_419').name, 'Ventas')
        self.assertEqual(self.env.ref('contacts.menu_contacts').with_context(lang='es_419').name, 'Clientes')
        self.assertEqual(self.env.ref('dcasa_interfaz.menu_estadisticas').with_context(lang='es_419').name, 'Análisis')

    def test_la_guia_sigue_encontrando_sus_menus_por_xmlid(self):
        """Renombrar un menú no cambia su xmlid: toda tarea de la Guía que abre un menú apunta a uno que existe."""
        if 'dcasa.guia' not in self.env and 'dcasa_guia.tarea' not in self.env:
            self.skipTest('dcasa_guia no está instalado')
        guia = json.load(open(file_path('dcasa_guia/data/guia.json'), encoding='utf-8'))
        xmlids = set(re.findall(r'"menu":\s*"([\w.]+)"', json.dumps(guia)))
        self.assertGreater(len(xmlids), 50)
        faltan = []
        for xmlid in sorted(xmlids):
            modulo = xmlid.split('.')[0]
            if not self.env['ir.module.module'].search_count([('name', '=', modulo), ('state', '=', 'installed')]):
                continue
            if not self.env.ref(xmlid, raise_if_not_found=False):
                faltan.append(xmlid)
        self.assertEqual(faltan, [], 'la Guía apunta a menús que ya no existen')


@tagged('post_install', '-at_install')
class TestMapaPanelEnLaSesion(HttpCase):
    """``session_info['dcasa_panel']``: lo que recibe el navegador al abrir el panel (por HTTP, como en producción)."""

    def info(self, login):
        self.authenticate(login, login)
        respuesta = self.url_open('/web/session/get_session_info', data=json.dumps(
            {'jsonrpc': '2.0', 'method': 'call', 'params': {}}), headers={'Content-Type': 'application/json'})
        return respuesta.json()['result']

    def test_el_personal_lo_recibe_con_la_forma_del_contrato(self):
        new_test_user(self.env, login='panel_sesion', name='Panel sesión', groups='base.group_user,base.group_system')
        panel = self.info('panel_sesion')['dcasa_panel']
        self.assertEqual(set(panel), {'visibles_arriba', 'grupos', 'fijos'})
        self.assertEqual(panel['visibles_arriba'], 7)
        self.assertEqual(panel['grupos'][0]['clave'], 'inicio')
        self.assertIn('base.menu_administration', [f['xmlid'] for f in panel['fijos']])
