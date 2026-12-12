"""Los menús nuevos de Envíos, la ficha y la Guía."""

from odoo.addons.dcasa_guia.models import guia as G
from odoo.tests import tagged

from .common import AutoComun

TAREAS = (
    'choferes-dar-de-alta',
    'choferes-asignar-sugerida',
    'choferes-enlace-del-chofer',
    'choferes-estado-de-cuenta-liquidar',
    'choferes-resumen',
    'choferes-alertas',
)


@tagged('post_install', '-at_install')
class TestMenusYGuia(AutoComun):
    def menus_de(self, usuario):
        menus = self.env['ir.ui.menu'].with_user(usuario).load_menus(False)
        return {m['xmlid'] for m in menus.values() if isinstance(m, dict) and m.get('xmlid')}

    def test_cada_quien_ve_sus_menus(self):
        asignar, resumen, liquidaciones = (
            'dcasa_choferes_auto.menu_envios_asignar',
            'dcasa_choferes_auto.menu_envios_resumen',
            'dcasa_choferes_auto.menu_envios_liquidaciones',
        )
        ger = self.menus_de(self.ger)
        self.assertLessEqual({asignar, resumen, liquidaciones}, ger)
        zona = self.menus_de(self.zona)
        self.assertIn(asignar, zona)
        self.assertNotIn(resumen, zona)
        self.assertNotIn(liquidaciones, zona)
        conta = self.menus_de(self.contadora)
        self.assertIn(resumen, conta)
        self.assertIn(liquidaciones, conta)
        self.assertNotIn(asignar, conta)
        vend = self.menus_de(self.vend)
        self.assertFalse({asignar, resumen, liquidaciones} & vend)

    def test_las_pantallas_cargan_en_todas_sus_vistas(self):
        for usuario in (self.ger, self.zona):
            for tipo in ('kanban', 'list', 'form', 'search'):
                vista = self.env['dcasa.chofer'].with_user(usuario).get_view(view_type=tipo)
                self.assertIn('<' + tipo, vista['arch'])
        for modelo in ('dcasa.chofer.alta', 'dcasa.chofer.sugerencia', 'dcasa.chofer.estado', 'dcasa.chofer.resumen'):
            self.assertIn('<form', self.env[modelo].with_user(self.ger).get_view(view_type='form')['arch'])

    def test_la_zona_no_ve_el_dinero_en_las_tarjetas(self):
        for tipo in ('kanban', 'form', 'list'):
            arch = self.env['dcasa.chofer'].with_user(self.zona).get_view(view_type=tipo)['arch']
            self.assertNotIn('efectivo_por_rendir', arch, tipo)
            self.assertNotIn('action_estado_cuenta', arch, tipo)

    def test_la_guia_explica_cada_pantalla_nueva(self):
        tareas = {t['id']: t for t in G.cargar_catalogo()['tareas']}
        for clave in TAREAS:
            with self.subTest(clave):
                self.assertIn(clave, tareas)
                texto = ' '.join((tareas[clave]['titulo'], tareas[clave]['logras'], tareas[clave].get('nota', '')))
                self.assertNotRegex(texto, r'\$\s?\d', 'la Guía no inventa cifras')
                for marca in ("D'CASA", 'DCASA', 'Baby Caleb', 'Tommalo'):
                    self.assertNotIn(marca.lower(), texto.lower())
        self.assertEqual(
            tareas['choferes-asignar-sugerida']['destino'], {'menu': 'dcasa_choferes_auto.menu_envios_asignar'}
        )
        self.assertEqual(
            tareas['choferes-estado-de-cuenta-liquidar']['destino'],
            {'menu': 'dcasa_choferes_auto.menu_envios_liquidaciones'},
        )
        if 'dcasa.guia' in self.env:
            Guia = self.env['dcasa.guia']
            self.assertIn(
                'choferes-estado-de-cuenta-liquidar',
                {t['id'] for t in Guia.with_user(self.ger).buscar('liquidar chofer')},
            )
            self.assertIn('choferes-alertas', {t['id'] for t in Guia.with_user(self.ger).buscar('alertas de choferes')})
            self.assertNotIn(
                'choferes-estado-de-cuenta-liquidar',
                {t['id'] for t in Guia.with_user(self.vend).buscar('liquidar chofer')},
            )
