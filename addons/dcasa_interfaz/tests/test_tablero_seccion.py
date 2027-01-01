"""El tablero de entrada de una sección (Ventas, 2026-12-31) y el menú propio de su grupo en la barra.

Pedido del dueño: «un dashboard por sección con un botón a cada herramienta», pocos clics y sin perder ninguna
herramienta. Reglas que se comprueban aquí:

* nada se pierde: lo que el mapa saca de la barra (``en_el_tablero``) tiene su botón en el tablero;
* cada quien ve solo lo que puede abrir, y nadie ve el conteo de una lista que no puede leer;
* el conteo de «Espera por ti» es el de la lista que abre (el dominio de la acción y su filtro puesto).
"""
import json
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tools.misc import file_path

from .test_inicio_por_rol import crear_usuario


def leer(ruta):
    with open(file_path(ruta), encoding='utf-8') as archivo:
        return json.load(archivo)


@tagged('post_install', '-at_install')
class TestTableroSeccion(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendedora = crear_usuario(cls.env, 'vendedora_tablero', 'dcasa_base.group_vendedora')
        cls.gerencia = crear_usuario(cls.env, 'gerencia_tablero', 'dcasa_base.group_gerencia')
        cls.Tablero = cls.env['dcasa.tablero.seccion']

    def test_el_archivo_tiene_la_forma_que_lee_el_tablero(self):
        tableros = leer('dcasa_interfaz/data/tableros.json')['secciones']
        self.assertIn('ventas', tableros)
        for clave, seccion in tableros.items():
            self.assertTrue(seccion['titulo'], clave)
            if seccion.get('cifras'):
                self.assertTrue(hasattr(self.Tablero, f"_cifras_{seccion['cifras']}"), clave)
            claves = [e['clave'] for e in seccion['espera']]
            self.assertEqual(len(claves), len(set(claves)), 'claves repetidas en «espera»')
            for espera in seccion['espera']:
                self.assertTrue(espera['xmlid'] and espera['uno'] and espera['varios'] and espera['al_dia'], espera)
            botones = [i['xmlid'] for g in seccion['herramientas'] for i in g['items']]
            self.assertEqual(len(botones), len(set(botones)), 'una herramienta, un solo botón')
            for grupo in seccion['herramientas']:
                for item in grupo['items']:
                    self.assertTrue(item['titulo'] and item['detalle'] and item['icono'].startswith('fa-'), item)

    def test_nada_se_pierde_lo_que_sale_de_la_barra_esta_en_el_tablero(self):
        """Lo que el mapa quita de la barra de Ventas tiene su botón (o su pendiente) en el tablero."""
        ventas = leer('dcasa_interfaz/data/tableros.json')['secciones']['ventas']
        en_tablero = {e['xmlid'] for e in ventas['espera']} | {
            i['xmlid'] for g in ventas['herramientas'] for i in g['items']}
        grupo = next(g for g in leer('dcasa_interfaz/data/mapa_panel.json')['grupos'] if g['clave'] == 'pedidos')
        self.assertEqual(grupo['nombre'], 'Ventas')
        self.assertTrue(grupo['en_el_tablero'])
        self.assertFalse(set(grupo['en_el_tablero']) - en_tablero)
        self.assertEqual(grupo['secciones'][0]['xmlid'], 'dcasa_interfaz.menu_ventas_tablero')
        self.assertEqual(sum(1 for s in grupo['secciones'] if s.get('recoge_el_resto')), 1,
                         'una carpeta recoge lo que no se nombró: ninguna pantalla se queda sin lugar')

    def test_el_tablero_es_lo_primero_de_ventas(self):
        menu = self.env.ref('dcasa_interfaz.menu_ventas_tablero')
        raiz = self.env.ref('sale.sale_menu_root')
        self.assertEqual(menu.parent_id, raiz)
        primero = raiz.child_id.filtered('action').sorted(lambda m: (m.sequence, m.id))[:1]
        self.assertEqual(primero, menu, 'tocar «Ventas» abre el tablero')
        accion = menu.action
        self.assertEqual((accion._name, accion.tag), ('ir.actions.client', 'dcasa_tablero_seccion'))
        self.assertIn("'dcasa_seccion': 'ventas'", accion.context)
        self.assertEqual(raiz.with_context(lang='es_419').name, 'Ventas')

    def test_el_panel_manda_las_secciones_del_grupo(self):
        panel = self.env['dcasa.panel'].with_user(self.gerencia)._mapa_para_sesion()
        ventas = next(g for g in panel['grupos'] if g['clave'] == 'pedidos')
        self.assertEqual(ventas['nombre'], 'Ventas')
        self.assertEqual(ventas['secciones'][0]['xmlid'], 'dcasa_interfaz.menu_ventas_tablero')
        self.assertIn('dcasa_base.menu_dcasa_ventas_hoy', ventas['en_el_tablero'])
        for otro in panel['grupos']:
            if otro['clave'] not in ('pedidos', 'envios'):
                self.assertNotIn('secciones', otro, 'los demás grupos siguen con el menú de siempre')

    def test_gerencia_ve_cifras_pendientes_y_herramientas(self):
        datos = self.Tablero.with_user(self.gerencia).datos('ventas')
        self.assertEqual(datos['titulo'], 'Ventas')
        self.assertEqual(datos['seccion'], 'ventas')
        claves = [c['clave'] for c in datos['cifras']]
        self.assertEqual(claves[:2], ['ventas_hoy', 'cobrado_hoy'])
        self.assertIn('semana', claves)
        grupos = {g['titulo']: [i['xmlid'] for i in g['items']] for g in datos['herramientas']}
        # «Nueva venta» sale si su módulo está instalado; lo demás, en el orden del archivo.
        vender = [x for x in grupos['Vender'] if x != 'dcasa_venta_guiada.menu_venta_nueva']
        self.assertEqual(vender[:2], ['sale.menu_sale_order', 'sale.menu_sale_quotations'])
        self.assertIn('dcasa_base.menu_dcasa_cobros_hoy', grupos['El día'])
        self.assertIn('sale.menu_reporting_sales', grupos['Más'])
        self.assertIn('sin_factura', [e['clave'] for e in datos['espera']])
        for boton in [i for g in datos['herramientas'] for i in g['items']] + datos['espera']:
            self.assertTrue(self.env['ir.ui.menu'].browse(boton['menu_id']).exists())

    def test_la_vendedora_no_ve_cobros_ni_reportes(self):
        datos = self.Tablero.with_user(self.vendedora).datos('ventas')
        claves = [c['clave'] for c in datos['cifras']]
        self.assertIn('ventas_hoy', claves)
        for oculta in ('cobrado_hoy', 'por_cobrar', 'semana'):
            self.assertNotIn(oculta, claves)
        botones = {i['xmlid'] for g in datos['herramientas'] for i in g['items']}
        self.assertIn('sale.menu_sale_quotations', botones)
        # «Reportes de ventas» cuelga de una carpeta que la vendedora no ve: Odoo da por visible la pantalla (no tiene
        # grupos), pero el tablero no le pone un botón a lo que el menú no le muestra.
        for prohibida in ('sale.menu_reporting_sales', 'dcasa_base.menu_dcasa_permisos_vendedoras',
                          'dcasa_base.menu_dcasa_cobros_hoy'):
            self.assertNotIn(prohibida, botones)
        visibles = self.env['ir.ui.menu'].with_user(self.vendedora)._visible_menu_ids(False)
        for boton in [i for g in datos['herramientas'] for i in g['items']] + datos['espera']:
            rama = self.env['ir.ui.menu'].browse(boton['menu_id'])
            while rama:
                self.assertIn(rama.id, visibles, boton['xmlid'])
                rama = rama.parent_id

    def test_solo_para_el_equipo_y_solo_secciones_que_existen(self):
        portal = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Cliente del portal', 'login': 'portal_tablero',
            'group_ids': [Command.set([self.env.ref('base.group_portal').id])]})
        with self.assertRaises(AccessError):
            self.Tablero.with_user(portal).datos('ventas')
        self.assertFalse(self.Tablero.with_user(self.gerencia).datos('no_existe'))

    def test_el_conteo_es_el_de_la_lista_con_su_filtro(self):
        """Dominio de la acción + el filtro con que abre: lo mismo que verá la persona al tocar el pendiente."""
        Socio = self.env['res.partner']
        Socio.create([{'name': 'ZZTAB empresa uno', 'is_company': True},
                      {'name': 'ZZTAB empresa dos', 'is_company': True},
                      {'name': 'ZZTAB persona', 'is_company': False}])
        accion = self.env['ir.actions.act_window'].create({
            'name': 'Prueba del tablero', 'res_model': 'res.partner', 'view_mode': 'list',
            'domain': "[('name', '=like', 'ZZTAB%')]"})
        menu = self.env['ir.ui.menu'].create({
            'name': 'Prueba del tablero', 'action': f'ir.actions.act_window,{accion.id}'})
        Tablero = self.Tablero.with_user(self.gerencia)
        self.assertEqual(Tablero._contar(menu), 3)
        accion.context = "{'search_default_type_company': 1}"
        self.assertEqual(Tablero._contar(menu), 2, 'el filtro con que abre la lista también cuenta')
        accion.context = "{'search_default_filtro_que_no_existe': 1}"
        self.assertIsNone(Tablero._contar(menu), 'mejor sin conteo que con uno falso')
        accion.write({'context': '{}', 'domain': "[('campo_que_no_existe', '=', 1)]"})
        with self.assertLogs('odoo.addons.dcasa_interfaz.models.tablero_seccion', level='ERROR'):
            self.assertIsNone(Tablero._contar(menu))

    def test_sin_permiso_de_lectura_no_hay_conteo(self):
        accion = self.env['ir.actions.act_window'].create({
            'name': 'Parámetros', 'res_model': 'ir.config_parameter', 'view_mode': 'list'})
        menu = self.env['ir.ui.menu'].create({'name': 'Parámetros', 'action': f'ir.actions.act_window,{accion.id}'})
        self.assertIsNone(self.Tablero.with_user(self.vendedora)._contar(menu))
        cliente = self.env['ir.actions.client'].create({'name': 'No es lista', 'tag': 'reload'})
        menu.action = f'ir.actions.client,{cliente.id}'
        self.assertIsNone(self.Tablero.with_user(self.gerencia)._contar(menu))

    def test_una_cifra_que_falla_no_tumba_el_tablero(self):
        with patch.object(type(self.Tablero), '_cifras_ventas', side_effect=ValueError('roto')), \
                self.assertLogs('odoo.addons.dcasa_interfaz.models.tablero_seccion', level='ERROR'):
            datos = self.Tablero.with_user(self.gerencia).datos('ventas')
        self.assertEqual(datos['cifras'], [])
        self.assertTrue(datos['herramientas'])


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
    // 1. Tocar «Ventas» abre el tablero, no una lista.
    const ventas = await esperar(() => document.querySelector('.o_dcasa_barra_item[data-grupo="pedidos"]'), 'Ventas');
    ventas.querySelector('.o_dcasa_barra_app').click();
    const tablero = await esperar(() => document.querySelector('.o_dcasa_seccion[data-seccion="ventas"] h1'),
                                  'el tablero de ventas');
    if (tablero.textContent.trim() !== 'Ventas') { throw new Error('título del tablero: ' + tablero.textContent); }
    if (location.pathname !== '/odoo/tablero-de-ventas') { throw new Error('ruta: ' + location.pathname); }
    await esperar(() => document.querySelector('.o_dcasa_seccion .o_dcasa_kpi'), 'las cifras');
    const botones = [...document.querySelectorAll('.o_dcasa_seccion .o_dcasa_atajo')].map((b) => b.dataset.menuXmlid);
    for (const falta of ['sale.menu_sale_order', 'sale.menu_sale_quotations', 'dcasa_base.menu_dcasa_ventas_hoy']) {
        if (!botones.includes(falta)) { throw new Error('falta el botón de ' + falta + ': ' + botones); }
    }
    // Nada se desborda a lo ancho.
    const raiz = document.querySelector('.o_dcasa_seccion');
    if (raiz.scrollWidth > raiz.clientWidth + 1) { throw new Error('el tablero se desborda a lo ancho'); }

    // 2. La barra de Ventas: el tablero primero, y sin lo que ya vive en el tablero.
    await esperar(() => ventas.classList.contains('o_activa'), 'Ventas activo');
    const flecha = ventas.querySelector('.o_dcasa_barra_flecha');
    if (flecha.getAttribute('aria-expanded') !== 'true') { flecha.click(); }
    await esperar(() => ventas.querySelector('.o_dcasa_barra_secciones'), 'las secciones de Ventas');
    const menusDe = () => [...ventas.querySelectorAll('[data-menu-xmlid]')].map((el) => el.dataset.menuXmlid);
    const primeras = menusDe();
    if (primeras[0] !== 'dcasa_interfaz.menu_ventas_tablero') { throw new Error('lo primero: ' + primeras[0]); }
    const vistos = new Set(primeras);
    for (const boton of ventas.querySelectorAll('.o_dcasa_barra_grupo_btn[aria-expanded="false"]')) {
        boton.click();
        await new Promise((ok) => setTimeout(ok, 150));
        menusDe().forEach((x) => vistos.add(x));
    }
    for (const fuera of ['dcasa_base.menu_dcasa_ventas_hoy', 'sale.menu_sale_order_invoice']) {
        if (vistos.has(fuera)) { throw new Error('sigue en la barra lo que vive en el tablero: ' + fuera); }
    }
    for (const dentro of ['sale.menu_sale_order', 'sale.menu_sale_quotations', 'sale.menu_sale_general_settings']) {
        if (!vistos.has(dentro)) { throw new Error('la barra perdió ' + dentro + ': ' + [...vistos].join(' | ')); }
    }
    const lista = [...ventas.querySelectorAll('[data-menu-xmlid]')];
    if (new Set(lista.map((el) => el.dataset.menuXmlid)).size !== lista.length) {
        throw new Error('una pantalla repetida en la barra de Ventas');
    }

    // 3. Un botón del tablero abre su pantalla y la barra se queda en Ventas.
    document.querySelector('.o_dcasa_seccion .o_dcasa_atajo[data-menu-xmlid="sale.menu_sale_quotations"]').click();
    await esperar(() => !document.querySelector('.o_dcasa_seccion') && document.querySelector('.o_list_view'),
                  'la lista de cotizaciones');
    if (!ventas.classList.contains('o_activa')) { throw new Error('la barra salió de Ventas'); }
    if (document.querySelectorAll('.o_dcasa_barra_lista > .o_dcasa_barra_item.o_activa').length !== 1) {
        throw new Error('debe quedar un solo grupo activo');
    }
    console.log('test successful');
})().catch((e) => console.error(e.message || String(e)));"""


@tagged('post_install', '-at_install')
class TestTableroSeccionNavegador(HttpCase):
    browser_size = '1440x900'

    def test_ventas_abre_su_tablero_y_la_barra_queda_ordenada(self):
        self.browser_js('/odoo', CODIGO, login='admin', timeout=120)
