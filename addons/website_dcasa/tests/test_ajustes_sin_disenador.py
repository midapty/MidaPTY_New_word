"""Guardar Ajustes sin el grupo «Editor y diseñador» del sitio (models/res_config_settings.py).

En producción nadie tiene ese grupo (el sitio se edita por código: dcasa_interfaz, ``dcasa.sitio._sitio_por_codigo``).
«Google Merchant Center» (``group_gmc_feed``, de website_sale) llegaba como valor por defecto al crear los Ajustes y se
escribía en el sitio como el usuario: una administradora no podía guardar ninguna pantalla de Ajustes («No tienes
permiso para modificar registros "Sitio web"»). Se prueba por las mismas llamadas que hace el navegador al pulsar
«Guardar».
"""
from unittest.mock import patch

from odoo.tests import tagged

from .ajustes_navegador import GRUPOS_EDITOR, GuardarAjustesComoElNavegador


@tagged('post_install', '-at_install')
class TestAjustesSinDisenador(GuardarAjustesComoElNavegador):

    def test_la_duena_es_administradora_sin_disenador(self):
        self.assertTrue(self.duena.has_group('base.group_system'))
        for xmlid in GRUPOS_EDITOR:
            self.assertFalse(self.duena.has_group(xmlid), xmlid)

    def test_guardar_ajustes_no_escribe_en_el_sitio_como_la_duena(self):
        sitio = self.env['website'].get_current_website()
        Website = type(sitio)
        original = Website.write
        escrituras = []

        def espia(registros, valores):
            escrituras.append((registros.env.su, sorted(valores)))
            return original(registros, valores)

        with patch.object(Website, 'write', espia):
            self.guardar_ajustes('ajustes_duena')   # sin el arreglo: «No tienes permiso … "Sitio web"»
        # Solo website_sale.set_values copia el interruptor a todos los sitios, y lo hace con sudo().
        self.assertEqual([e for e in escrituras if not e[0]], [])
        sitio.invalidate_recordset()
        self.assertFalse(sitio.enabled_gmc_src)

    def test_google_merchant_center_se_sigue_encendiendo(self):
        """Si sí cambia, se escribe como en Odoo (en el sitio y en el grupo); y después se sigue pudiendo guardar."""
        sitio = self.env['website'].get_current_website()
        feed = self.env.ref('website_sale.group_product_feed')
        self.assertFalse(sitio.enabled_gmc_src)
        self.env['res.config.settings'].create({'group_gmc_feed': True}).execute()
        self.assertTrue(sitio.enabled_gmc_src)
        self.assertIn(feed, self.env.ref('base.group_user').all_implied_ids)
        self.guardar_ajustes('ajustes_duena')
        sitio.invalidate_recordset()
        self.assertTrue(sitio.enabled_gmc_src)
        self.assertIn(feed, self.env.ref('base.group_user').all_implied_ids)

    def test_la_duena_ve_y_guarda_el_whatsapp_de_ventas(self):
        """2027-01-01: «WhatsApp de ventas» vivía en la sección «Sitio web» de Ajustes, que es de «Editor y diseñador»:
        nadie lo veía y «Sitio web › Configuración › Ajustes» abría en blanco. Ahora va en «Tienda en línea»."""
        sitio = self.env['website'].get_current_website()
        ajustes_id = self.guardar_ajustes('ajustes_duena', {
            'dcasa_whatsapp_number': '+507 6000-0002', 'dcasa_pie_con_horario': True,
            'dcasa_red_instagram': 'https://www.instagram.com/tienda_de_prueba'})
        sitio.invalidate_recordset()
        self.assertEqual(sitio.dcasa_whatsapp_number, '+507 6000-0002')
        self.assertTrue(sitio.dcasa_pie_con_horario)
        self.assertEqual(sitio.social_instagram, 'https://www.instagram.com/tienda_de_prueba')
        self.assertEqual(sitio._dcasa_whatsapp_numero(), '50760000002')
        ajustes = self.env['res.config.settings'].browse(ajustes_id)
        self.assertEqual(ajustes.dcasa_whatsapp_number, '+507 6000-0002', 'la pantalla lee lo guardado')
        # Borrarlo también se guarda, y lo que no se tocó se queda.
        self.guardar_ajustes('ajustes_duena', {'dcasa_whatsapp_number': False})
        sitio.invalidate_recordset()
        self.assertFalse(sitio.dcasa_whatsapp_number)
        self.assertTrue(sitio.dcasa_pie_con_horario)

    def test_el_menu_de_ajustes_del_sitio_abre_la_tienda_en_linea(self):
        menu = self.env.ref('website.menu_website_website_settings')
        self.assertEqual(menu.action, self.env.ref('website_dcasa.action_dcasa_tienda_ajustes'))
        self.assertIn("'module': 'website_sale'", menu.action.context)
        vista = self.env['res.config.settings'].with_user(self.duena).get_views([(False, 'form')])['views']['form']
        self.assertIn('name="website_sale"', vista['arch'])
        for campo in ('dcasa_whatsapp_number', 'dcasa_envio_gratis', 'dcasa_itbms'):
            self.assertIn(f'name="{campo}"', vista['arch'], campo)

    def test_un_numero_mal_escrito_avisa_y_no_se_guarda(self):
        with self.assertRaises(AssertionError) as error, self.assertLogs('odoo.http', 'WARNING'):
            self.guardar_ajustes('ajustes_duena', {'dcasa_whatsapp_number': 'llámame'})
        self.assertIn('WhatsApp de ventas', str(error.exception))
        self.assertFalse(self.env['website'].get_current_website().dcasa_whatsapp_number)
