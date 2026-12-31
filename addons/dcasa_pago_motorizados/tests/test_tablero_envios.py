"""El tablero de entrada de Envíos y su menú ordenado (pedido del dueño, 2026-12-31: «saber cuánto le tengo que pagar
a cada chofer» sin buscar entre tantas entradas). Los números son los de «Pago a los choferes»; el menú solo cambia
en el mapa del panel: ningún menú de Odoo se mueve."""
import json

from odoo.addons.dcasa_interfaz.tests.test_inicio_por_rol import crear_usuario
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tools.misc import file_path


def leer(ruta):
    with open(file_path(ruta), encoding='utf-8') as archivo:
        return json.load(archivo)


@tagged('post_install', '-at_install')
class TestTableroEnvios(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendedora = crear_usuario(cls.env, 'vendedora_envios_tablero', 'dcasa_base.group_vendedora')
        cls.gerencia = crear_usuario(cls.env, 'gerencia_envios_tablero', 'dcasa_base.group_gerencia')
        cls.Tablero = cls.env['dcasa.tablero.seccion']

    def test_el_tablero_va_primero_y_abre_la_seccion(self):
        menu = self.env.ref('dcasa_pago_motorizados.menu_envios_tablero')
        raiz = self.env.ref('dcasa_contabilidad.menu_envios_root')
        self.assertEqual(menu.parent_id, raiz)
        self.assertEqual(raiz.child_id.filtered('action').sorted(lambda m: (m.sequence, m.id))[:1], menu)
        self.assertEqual(menu.action.tag, 'dcasa_tablero_seccion')
        self.assertIn("'dcasa_seccion': 'envios'", menu.action.context)

    def test_ninguna_pantalla_de_envios_se_pierde(self):
        """Todo lo que cuelga de Envíos está nombrado en la barra, vive en el tablero o cae en la carpeta que recoge
        el resto; y lo que sale de la barra tiene su botón en el tablero."""
        grupo = next(g for g in leer('dcasa_interfaz/data/mapa_panel.json')['grupos'] if g['clave'] == 'envios')
        self.assertEqual(grupo['secciones'][0]['xmlid'], 'dcasa_pago_motorizados.menu_envios_tablero')
        self.assertEqual(sum(1 for s in grupo['secciones'] if s.get('recoge_el_resto')), 1)
        envios = leer('dcasa_interfaz/data/tableros.json')['secciones']['envios']
        en_tablero = {e['xmlid'] for e in envios['espera']} | {
            i['xmlid'] for g in envios['herramientas'] for i in g['items']}
        self.assertFalse(set(grupo['en_el_tablero']) - en_tablero)
        en_barra = set()
        for seccion in grupo['secciones']:
            en_barra |= {seccion['xmlid']} if seccion.get('xmlid') else {h['xmlid'] for h in seccion.get('hijos', [])}
        self.assertEqual(len(en_barra), sum(1 if s.get('xmlid') else len(s.get('hijos', []))
                                            for s in grupo['secciones']), 'una pantalla, un solo lugar')
        for xmlid in en_barra | en_tablero:
            self.assertTrue(self.env.ref(xmlid, raise_if_not_found=False), xmlid)

    def test_gerencia_ve_lo_que_se_debe_con_los_numeros_del_panel(self):
        datos = self.Tablero.with_user(self.gerencia).datos('envios')
        self.assertEqual(datos['titulo'], 'Envíos')
        self.assertEqual([c['clave'] for c in datos['cifras']], ['se_debe', 'costo', 'pagado', 'entregados'])
        panel = self.env['dcasa.chofer.panel'].with_user(self.gerencia).datos('mes')
        por_clave = {c['clave']: c['valor'] for c in datos['cifras']}
        for clave in ('se_debe', 'costo', 'pagado', 'entregados'):
            self.assertEqual(por_clave[clave], panel['total'][clave], clave)
        lista = datos['lista']
        self.assertEqual(lista['titulo'], 'Lo que se le debe a cada chofer')
        self.assertEqual(lista['menu_id'], self.env.ref('dcasa_envio_zonas.menu_motorizado').id)
        self.assertEqual([f['nombre'] for f in lista['filas']], [f['nombre'] for f in panel['choferes'][:8]])
        self.assertTrue(lista['vacio'])
        self.assertEqual(datos['principal']['menu_id'], self.env.ref('dcasa_envio_zonas.menu_motorizado').id)

    def test_la_lista_trae_a_cada_chofer_con_lo_suyo(self):
        chofer = self.env['dcasa.chofer'].create({'name': 'Chofer del tablero', 'celular': '60000991'})
        lista = self.Tablero.with_user(self.gerencia).datos('envios')['lista']
        fila = next(f for f in lista['filas'] if f['nombre'] == chofer.name)
        self.assertEqual(fila['valor'], 0.0)
        self.assertIn('0 entregas este mes', fila['detalle'])

    def test_la_vendedora_no_ve_el_dinero_de_los_choferes(self):
        datos = self.Tablero.with_user(self.vendedora).datos('envios')
        self.assertEqual(datos['cifras'], [])
        self.assertIsNone(datos['lista'])
        self.assertFalse(datos['principal'])
        botones = {i['xmlid'] for g in datos['herramientas'] for i in g['items']}
        self.assertIn('dcasa_envios.menu_envios_calculadora', botones)
        for prohibido in ('dcasa_envio_zonas.menu_motorizado', 'dcasa_pago_motorizados.menu_pagos',
                          'dcasa_choferes_auto.menu_envios_liquidaciones'):
            self.assertNotIn(prohibido, botones)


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
    const envios = await esperar(() => document.querySelector('.o_dcasa_barra_item[data-grupo="envios"]'), 'Envíos');
    envios.querySelector('.o_dcasa_barra_app').click();
    await esperar(() => document.querySelector('.o_dcasa_seccion[data-seccion="envios"] .o_dcasa_seccion_lista'),
                  'el tablero de envíos con lo que se le debe a cada chofer');
    if (location.pathname !== '/odoo/tablero-de-envios') { throw new Error('ruta: ' + location.pathname); }
    if (!document.querySelector('.o_dcasa_seccion .o_dcasa_kpi_se_debe')) { throw new Error('falta «se les debe»'); }
    const raiz = document.querySelector('.o_dcasa_seccion');
    if (raiz.scrollWidth > raiz.clientWidth + 1) { throw new Error('el tablero se desborda a lo ancho'); }
    // La barra: el tablero primero y, a la vista, pocas entradas.
    await esperar(() => envios.classList.contains('o_activa'), 'Envíos activo');
    const flecha = envios.querySelector('.o_dcasa_barra_flecha');
    if (flecha.getAttribute('aria-expanded') !== 'true') { flecha.click(); }
    await esperar(() => envios.querySelector('.o_dcasa_barra_secciones'), 'las secciones de Envíos');
    const arriba = [...envios.querySelectorAll('.o_dcasa_barra_secciones > li')];
    if (arriba.length > 8) { throw new Error('Envíos sigue con demasiadas entradas a la vista: ' + arriba.length); }
    const primero = envios.querySelector('[data-menu-xmlid]').dataset.menuXmlid;
    if (primero !== 'dcasa_pago_motorizados.menu_envios_tablero') { throw new Error('lo primero: ' + primero); }
    // «Ver todo y pagar» abre Pago a los choferes y la barra se queda en Envíos.
    document.querySelector('.o_dcasa_seccion_lista_ver').click();
    await esperar(() => !document.querySelector('.o_dcasa_seccion'), 'salir del tablero');
    await esperar(() => envios.classList.contains('o_activa'), 'la barra sigue en Envíos');
    console.log('test successful');
})().catch((e) => console.error(e.message || String(e)));"""


@tagged('post_install', '-at_install')
class TestTableroEnviosNavegador(HttpCase):
    browser_size = '1440x900'

    def test_envios_abre_su_tablero(self):
        self.browser_js('/odoo', CODIGO, login='admin', timeout=120)
