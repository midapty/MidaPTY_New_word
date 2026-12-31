"""Conversaciones con su propio menú en la barra y su tablero de entrada (pedido del dueño, 2026-12-31: «no veo el
menú Conversaciones, lo sigo viendo dentro de Tienda online»; el chat interno, los canales y «Mail Marketing» van
ahí). No se mueve ningún menú de Odoo: solo cambia el mapa del panel."""
import json

from odoo.addons.dcasa_interfaz.tests.test_inicio_por_rol import crear_usuario
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tools.misc import file_path


def leer(ruta):
    with open(file_path(ruta), encoding='utf-8') as archivo:
        return json.load(archivo)


@tagged('post_install', '-at_install')
class TestTableroConversaciones(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendedora = crear_usuario(cls.env, 'vendedora_conv_tablero', 'dcasa_base.group_vendedora')
        cls.gerencia = crear_usuario(cls.env, 'gerencia_conv_tablero', 'dcasa_base.group_gerencia')

    def test_el_mapa_le_da_su_grupo_y_lo_saca_de_tienda_online(self):
        grupos = {g['clave']: g for g in leer('dcasa_interfaz/data/mapa_panel.json')['grupos']}
        conversaciones = grupos['conversaciones']
        self.assertEqual(conversaciones['nombre'], 'Conversaciones')
        xmlids = [a['xmlid'] for a in conversaciones['apps']]
        self.assertEqual(xmlids[:2], ['dcasa_conversaciones.menu_conversaciones_tablero',
                                      'dcasa_conversaciones.menu_dcasa_conversaciones_root'])
        self.assertIn('mail.menu_root_discuss', xmlids)
        nombres = {a['xmlid']: a.get('nombre') for a in conversaciones['apps']}
        self.assertEqual(nombres.get('dcasa_camila.menu_camila'), 'Mail Marketing')
        self.assertEqual(nombres['mail.menu_root_discuss'], 'Chat del equipo')
        for otro in ('tienda', 'mas', 'marketing', 'clientes'):
            self.assertFalse(set(xmlids) & {a['xmlid'] for a in grupos[otro]['apps']}, otro)
        orden = [g['clave'] for g in leer('dcasa_interfaz/data/mapa_panel.json')['grupos']]
        self.assertLess(orden.index('conversaciones'), 7, 'a la vista, no bajo «Ver más»')

    def test_el_panel_de_cada_quien(self):
        Panel = self.env['dcasa.panel']
        de_gerencia = {g['clave']: g for g in Panel.with_user(self.gerencia)._mapa_para_sesion()['grupos']}
        xmlids = [a['xmlid'] for a in de_gerencia['conversaciones']['apps']]
        self.assertEqual(xmlids[0], 'dcasa_conversaciones.menu_conversaciones_tablero')
        self.assertIn('mail.menu_root_discuss', xmlids)
        self.assertNotIn('dcasa_conversaciones.menu_dcasa_conversaciones_root',
                         [a['xmlid'] for a in de_gerencia.get('tienda', {}).get('apps', [])])
        de_vendedora = {g['clave']: g for g in Panel.with_user(self.vendedora)._mapa_para_sesion()['grupos']}
        xmlids = [a['xmlid'] for a in de_vendedora['conversaciones']['apps']]
        self.assertIn('dcasa_conversaciones.menu_dcasa_conversaciones_root', xmlids)
        self.assertNotIn('mail.menu_root_discuss', xmlids, 'el chat del equipo sigue siendo de Gerencia')

    def test_el_tablero_va_primero_y_abre_la_seccion(self):
        menu = self.env.ref('dcasa_conversaciones.menu_conversaciones_tablero')
        raiz = self.env.ref('dcasa_conversaciones.menu_dcasa_conversaciones_root')
        self.assertEqual(menu.parent_id, raiz)
        self.assertEqual(raiz.child_id.sorted(lambda m: (m.sequence, m.id))[:1], menu)
        self.assertEqual(menu.action.tag, 'dcasa_tablero_seccion')
        self.assertIn("'dcasa_seccion': 'conversaciones'", menu.action.context)

    def test_datos_del_tablero_por_rol(self):
        Tablero = self.env['dcasa.tablero.seccion']
        datos = Tablero.with_user(self.gerencia).datos('conversaciones')
        self.assertEqual(datos['titulo'], 'Conversaciones')
        self.assertEqual(datos['cifras'], [])
        self.assertTrue(datos['principal'])
        botones = {i['xmlid'] for g in datos['herramientas'] for i in g['items']}
        for hace_falta in ('dcasa_conversaciones.menu_dcasa_panel_conversaciones', 'mail.main_menu_discuss',
                           'mail.menu_channel', 'dcasa_conversaciones.menu_dcasa_panel_conexiones'):
            self.assertIn(hace_falta, botones)
        self.assertIn('abiertas', [e['clave'] for e in datos['espera']])
        de_vendedora = Tablero.with_user(self.vendedora).datos('conversaciones')
        botones = {i['xmlid'] for g in de_vendedora['herramientas'] for i in g['items']}
        self.assertIn('dcasa_conversaciones.menu_dcasa_panel_conversaciones', botones)
        for prohibido in ('mail.main_menu_discuss', 'mail.menu_channel',
                          'dcasa_conversaciones.menu_dcasa_panel_conexiones',
                          'dcasa_conversaciones.menu_dcasa_panel_costos'):
            self.assertNotIn(prohibido, botones)

    def test_el_conteo_de_la_bandeja_usa_su_filtro_de_abiertas(self):
        """La bandeja abre con «Abiertas» puesto: el pendiente cuenta lo mismo que se verá al tocarlo."""
        Tablero = self.env['dcasa.tablero.seccion'].with_user(self.gerencia)
        menu = self.env.ref('dcasa_conversaciones.menu_dcasa_bandeja')
        self.assertIn('search_default_abiertas', menu.action.context)
        cuenta = Tablero._contar(menu)
        self.assertIsInstance(cuenta, int)
        self.assertLessEqual(cuenta, self.env['dcasa.conversacion'].with_user(self.gerencia).search_count([]))


CODIGO = """(async () => {
    const esperar = async (fn, que) => {
        for (let i = 0; i < 150; i++) {
            const r = fn();
            if (r) { return r; }
            await new Promise((ok) => setTimeout(ok, 100));
        }
        throw new Error('No apareció: ' + que);
    };
    await esperar(() => document.querySelector('nav.o_dcasa_barra'), 'la barra');
    if (document.body.classList.contains('o_dcasa_barra_colapsada')) {
        document.querySelector('.o_dcasa_barra_colapsar').click();
        await esperar(() => !document.body.classList.contains('o_dcasa_barra_colapsada'), 'la barra abierta');
    }
    // 1. Conversaciones tiene su grupo, a la vista, y al tocarlo abre su tablero.
    const grupo = await esperar(() => document.querySelector('.o_dcasa_barra_item[data-grupo="conversaciones"]'),
                                'el grupo Conversaciones');
    grupo.querySelector('.o_dcasa_barra_app').click();
    await esperar(() => document.querySelector('.o_dcasa_seccion[data-seccion="conversaciones"] .o_dcasa_atajo'),
                  'el tablero de conversaciones');
    if (location.pathname !== '/odoo/tablero-de-conversaciones') { throw new Error('ruta: ' + location.pathname); }
    await esperar(() => grupo.classList.contains('o_activa'), 'Conversaciones activo');
    // 2. Tienda online ya no lo lleva adentro.
    const RAIZ = 'dcasa_conversaciones.menu_dcasa_conversaciones_root';
    const tienda = document.querySelector('.o_dcasa_barra_item[data-grupo="tienda"]');
    if (tienda) {
        const flecha = tienda.querySelector('.o_dcasa_barra_flecha');
        if (flecha && flecha.getAttribute('aria-expanded') !== 'true') { flecha.click(); }
        await new Promise((ok) => setTimeout(ok, 300));
        const sigue = tienda.querySelector(`[data-menu-xmlid^="dcasa_conversaciones."]`);
        if (sigue || tienda.textContent.includes('Conversaciones')) {
            throw new Error('Conversaciones sigue dentro de Tienda online');
        }
    }
    // 3. El botón de las conversaciones abre la pantalla de chats y la barra se queda en Conversaciones.
    grupo.querySelector('.o_dcasa_barra_app').click();
    const boton = await esperar(() => document.querySelector(
        '.o_dcasa_seccion .o_dcasa_atajo[data-menu-xmlid="dcasa_conversaciones.menu_dcasa_panel_conversaciones"]'),
        'el botón de Conversaciones');
    boton.click();
    await esperar(() => !document.querySelector('.o_dcasa_seccion'), 'salir del tablero');
    await esperar(() => grupo.classList.contains('o_activa'), 'la barra sigue en Conversaciones');
    if (document.querySelectorAll('.o_dcasa_barra_lista > .o_dcasa_barra_item.o_activa').length !== 1) {
        throw new Error('debe quedar un solo grupo activo');
    }
    console.log('test successful');
})().catch((e) => console.error(e.message || String(e)));"""


@tagged('post_install', '-at_install')
class TestTableroConversacionesNavegador(HttpCase):
    browser_size = '1440x900'

    def test_conversaciones_tiene_su_grupo_y_su_tablero(self):
        self.browser_js('/odoo', CODIGO, login='admin', timeout=120)
