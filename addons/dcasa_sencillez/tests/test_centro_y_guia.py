# ruff: noqa: E501
"""«¿Qué quiero hacer?» y la Guía: cada tarjeta lleva a una pantalla que existe, cada quien ve solo lo que puede abrir y la
Guía encuentra las tareas de cada situación con las palabras de la dueña."""
import json

from odoo.addons.dcasa_base.tests.test_roles import crear_usuario
from odoo.addons.dcasa_guia.models import guia as G
from odoo.addons.dcasa_sencillez.models.centro import cargar_centro
from odoo.tests import BaseCase, TransactionCase, tagged

SITUACIONES = {
    'cotizacion': ('venta-nueva', ['cotizar a un cliente', 'hacer una cotizacion']),
    'venta': ('venta-nueva', ['hacer una venta', 'facturar y cobrar']),
    'cobro': ('cobrar-en-un-paso', ['cobrar un pedido', 'cobrar']),
    'abono': ('registrar-abono', ['abono']),
    'envio': ('choferes-asignar-entrega', ['entrega a domicilio', 'asignar chofer']),
    'devolver': ('devolver-producto', ['devolver un producto', 'el cliente devuelve', 'reembolso']),
    'cambiar': ('cambiar-producto', ['cambiar un producto', 'cambio de producto']),
    'anular': ('anular-corregir', ['anular una factura', 'me equivoque', 'corregir una factura']),
    'chofer': ('choferes-estado-de-cuenta-liquidar', ['pagarle al chofer', 'liquidar chofer']),
    'recibir': ('recibir-mercancia', ['recibir mercancia', 'llego mercancia']),
    'inventario': ('hacer-inventario', ['contar el inventario', 'hacer inventario']),
    'reglas': ('devolucion-reglas', ['reglas de devoluciones', 'plazo para devolver']),
}


@tagged('post_install', '-at_install')
class TestCatalogoCentro(BaseCase):

    def test_el_archivo_tiene_forma_y_ids_unicos(self):
        centro = cargar_centro()
        ids = [t['id'] for g in centro['grupos'] for t in g['tarjetas']]
        self.assertEqual(len(ids), len(set(ids)))
        claves = [g['clave'] for g in centro['grupos']]
        self.assertEqual(len(claves), len(set(claves)))
        tareas = {t['id'] for t in G.cargar_catalogo()['tareas']}
        for grupo in centro['grupos']:
            for tarjeta in grupo['tarjetas']:
                with self.subTest(tarjeta['id']):
                    self.assertTrue(tarjeta['titulo'].strip() and tarjeta['detalle'].strip().endswith('.'))
                    self.assertRegex(tarjeta['destino']['menu'], r'^[a-z0-9_]+\.[a-zA-Z0-9_]+$')
                    self.assertIn(tarjeta['guia'], tareas, 'la tarjeta apunta a una tarea de la Guía que existe')
                    texto = json.dumps(tarjeta, ensure_ascii=False).lower()
                    for jerga in ('asiento', 'albarán', 'reversión', 'conciliar'):
                        self.assertNotIn(jerga, texto, 'palabras de la dueña, no de contabilidad')

    def test_las_tareas_de_cada_situacion_estan_en_la_guia_con_ids_unicos(self):
        ids = [t['id'] for t in G.cargar_catalogo()['tareas']]
        self.assertEqual(len(ids), len(set(ids)), 'ids repetidos en guia.json')
        for situacion, (tarea, _consultas) in SITUACIONES.items():
            with self.subTest(situacion):
                self.assertIn(tarea, ids)

    def test_las_tareas_nuevas_tienen_paso_a_paso_y_no_inventan_politicas(self):
        for id_ in ('devolver-producto', 'cambiar-producto', 'anular-corregir', 'devolucion-reglas'):
            tarea = G.buscar_tarea(id_)
            with self.subTest(id_):
                self.assertGreaterEqual(len(tarea.get('pasos', [])), 3)
                self.assertTrue(tarea['destino']['menu'].startswith('dcasa_sencillez.'))
                texto = json.dumps(tarea, ensure_ascii=False).lower()
                self.assertNotIn('días de plazo', texto)


@tagged('post_install', '-at_install')
class TestCentro(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.gerencia = crear_usuario(cls.env, 'sx_gerencia', 'dcasa_base.group_gerencia')
        cls.vendedora = crear_usuario(cls.env, 'sx_vendedora', 'dcasa_base.group_vendedora')
        cls.caja = crear_usuario(cls.env, 'sx_caja', 'dcasa_base.group_caja')

    def tarjetas(self, usuario):
        datos = self.env['dcasa.centro'].with_user(usuario).obtener()
        return {t['id']: t for g in datos['grupos'] for t in g['tarjetas']}

    def test_gerencia_ve_las_tarjetas_de_corregir_y_las_reglas(self):
        t = self.tarjetas(self.gerencia)
        for clave in ('venta', 'cobrar', 'devolver', 'cambiar', 'anular', 'reglas', 'chofer', 'cuadre'):
            self.assertIn(clave, t)

    def test_cada_quien_ve_solo_lo_que_puede_abrir(self):
        vendedora, caja = self.tarjetas(self.vendedora), self.tarjetas(self.caja)
        self.assertIn('venta', vendedora)
        self.assertIn('devolver', vendedora)
        self.assertNotIn('reglas', vendedora, 'las reglas son de Gerencia')
        self.assertNotIn('chofer', vendedora)
        self.assertNotIn('cobrar', vendedora, 'cobrar es de Caja')
        self.assertIn('cobrar', caja)

    def test_cada_tarjeta_visible_lleva_a_un_menu_con_pantalla(self):
        for usuario in (self.gerencia, self.caja, self.vendedora):
            for tarjeta in self.tarjetas(usuario).values():
                with self.subTest(tarjeta['id']):
                    menu = self.env['ir.ui.menu'].browse(tarjeta['destino']['menu_id']).sudo()
                    self.assertTrue(menu.exists() and menu.action, 'el menú abre una pantalla')

    def test_la_guia_encuentra_cada_situacion_con_las_palabras_de_la_duena(self):
        guia = self.env['dcasa.guia'].with_user(self.gerencia)
        for situacion, (tarea, consultas) in SITUACIONES.items():
            for consulta in consultas:
                with self.subTest(f'{situacion}: {consulta}'):
                    ids = [t['id'] for t in guia.buscar(consulta)]
                    self.assertIn(tarea, ids)

    def test_la_guia_de_la_vendedora_trae_devolver_y_cambiar_pero_no_las_reglas(self):
        ids = {t['id'] for c in self.env['dcasa.guia'].with_user(self.vendedora).obtener()['categorias']
               for t in c['tareas']}
        self.assertTrue({'devolver-producto', 'cambiar-producto', 'anular-corregir'} <= ids)
        self.assertNotIn('devolucion-reglas', ids)

    def test_el_mapa_del_panel_lleva_el_menu_y_el_menu_existe(self):
        menu = self.env.ref('dcasa_sencillez.menu_que_quiero_hacer')
        self.assertTrue(menu.action)
        mapa = json.loads(open(__import__('odoo.tools.misc', fromlist=['file_path']).file_path(
            'dcasa_interfaz/data/mapa_panel.json'), encoding='utf-8').read())
        self.assertIn('dcasa_sencillez.menu_que_quiero_hacer', [f['xmlid'] for f in mapa['fijos']])
