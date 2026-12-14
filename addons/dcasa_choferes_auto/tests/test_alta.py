"""El alta simple: cinco datos y sale el enlace, el contacto y el PIN; suspender corta el enlace."""

from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, tagged
from odoo.tools.misc import mute_logger

from .common import AutoComun


@tagged('post_install', '-at_install')
class TestAlta(AutoComun, HttpCase):
    def alta(self, **datos):
        base = {
            'name': 'Pedro Inventado',
            'celular': '6000-3333',
            'zonas': 'La Chorrera, Arraiján',
            'tarifa_entrega': 4.5,
            'forma_pago': 'yappy',
            'pago_dato': '6000-3333',
        }
        base.update(datos)
        asistente = self.env['dcasa.chofer.alta'].with_user(self.ger).create(base)
        accion = asistente.action_crear()
        self.assertEqual((accion['res_model'], accion['res_id']), ('dcasa.chofer.alta', asistente.id))
        return asistente

    def test_el_alta_deja_todo_listo(self):
        asistente = self.alta()
        chofer = asistente.chofer_id.sudo()
        self.assertEqual(asistente.paso, 'listo')
        self.assertTrue(chofer.transportista_id, 'su enlace de repartidor')
        self.assertEqual(chofer.transportista_id.name, 'Pedro Inventado')
        self.assertEqual(chofer.transportista_id.celular, '60003333')
        self.assertTrue(chofer.contacto_pago_id and chofer.contacto_auto, 'su contacto para pagarle')
        self.assertEqual(chofer.contacto_pago_id.name, 'Pedro Inventado')
        self.assertTrue(chofer.tiene_pin and chofer.pin_temporal, 'PIN temporal')
        self.assertRegex(asistente.sudo().pin, r'^\d{6}$')
        self.assertEqual(
            (chofer.zonas, chofer.tarifa_entrega, chofer.forma_pago), ('La Chorrera, Arraiján', 4.5, 'yappy')
        )
        self.assertIn('/repartidor/' + chofer.transportista_id.token, chofer.enlace)
        self.assertTrue(chofer.enlace_qr, 'el QR del enlace')
        self.assertIn('Pedro Inventado', chofer.tarjeta)

    def test_el_enlace_del_chofer_nuevo_abre(self):
        chofer = self.alta().chofer_id.sudo()
        respuesta = self.url_open(f'/repartidor/{chofer.transportista_id.token}')
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('Pedro Inventado', respuesta.text)

    def test_solo_gerencia_da_de_alta(self):
        for usuario in (self.zona, self.vend, self.contadora):
            with self.assertRaises(AccessError):
                self.env['dcasa.chofer.alta'].with_user(usuario).create({'name': 'X', 'celular': '6000-4444'})
        asistente = self.env['dcasa.chofer.alta'].with_user(self.ger).create({'name': 'X', 'celular': '6000-4444'})
        asistente.sudo().write({'paso': 'datos'})
        with self.assertRaises(AccessError):
            self.env['dcasa.chofer'].with_user(self.zona).create({'name': 'Y', 'celular': '6000-4445'})

    def test_datos_malos_dicen_que_pasa(self):
        sin_nombre = self.env['dcasa.chofer.alta'].with_user(self.ger).create({'celular': '6000-4444'})
        with self.assertRaises(UserError):
            sin_nombre.action_crear()
        sin_celular = self.env['dcasa.chofer.alta'].with_user(self.ger).create({'name': 'X'})
        with self.assertRaises(UserError):
            sin_celular.action_crear()
        malo = self.env['dcasa.chofer.alta'].with_user(self.ger).create({'name': 'X', 'celular': '123'})
        with self.assertRaises(ValidationError):
            malo.action_crear()
        repetido = (
            self.env['dcasa.chofer.alta'].with_user(self.ger).create({'name': 'Otro Luis', 'celular': '6000-1111'})
        )
        with self.assertRaises(UserError):
            repetido.action_crear()

    def test_los_choferes_de_antes_reciben_su_enlace_y_contacto(self):
        crudo = self.env['dcasa.chofer'].sudo().create({'name': 'Antiguo', 'celular': '6000-5555'})
        crudo.sudo().write({'transportista_id': False, 'contacto_pago_id': False, 'contacto_auto': False})
        self.assertFalse(crudo.transportista_id)
        crudo.with_user(self.ger).action_preparar()
        self.assertTrue(crudo.transportista_id and crudo.contacto_pago_id)
        token = crudo.transportista_id.token
        cuantos = self.env['dcasa.transportista'].sudo().with_context(active_test=False).search_count([])
        crudo.with_user(self.ger).action_preparar()
        self.assertEqual(crudo.transportista_id.token, token, 'repetir no cambia nada')
        self.assertEqual(
            self.env['dcasa.transportista'].sudo().with_context(active_test=False).search_count([]), cuantos
        )

    def test_el_contacto_ligado_a_mano_no_se_toca(self):
        propio = self.env['res.partner'].create({'name': 'Contacto Propio'})
        chofer = (
            self.env['dcasa.chofer']
            .with_user(self.ger)
            .create({'name': 'Con Contacto', 'celular': '6000-6666', 'contacto_pago_id': propio.id})
        )
        self.assertEqual(chofer.sudo().contacto_pago_id, propio)
        self.assertFalse(chofer.sudo().contacto_auto)

    def test_el_enlace_y_el_contacto_no_se_escriben_a_mano(self):
        otro = self.luis.transportista_id
        for valores in ({'transportista_id': otro.id}, {'contacto_auto': True}):
            with self.assertRaises(AccessError):
                self.mario.with_user(self.ger).write(valores)
        with self.assertRaises(AccessError):
            self.env['dcasa.chofer'].with_user(self.ger).create(
                {'name': 'Ladrón', 'celular': '6000-7777', 'transportista_id': otro.id}
            )

    @mute_logger('odoo.sql_db')
    def test_un_enlace_es_de_un_solo_chofer(self):
        with self.assertRaises(IntegrityError), self.env.cr.savepoint():
            self.mario.sudo().write({'transportista_id': self.luis.transportista_id.id})

    def test_el_nombre_y_el_celular_se_siguen(self):
        chofer = self.alta().chofer_id
        chofer.with_user(self.ger).write({'name': 'Pedro Cambiado', 'celular': '6000-3334'})
        self.assertEqual(
            (chofer.sudo().transportista_id.name, chofer.sudo().transportista_id.celular),
            ('Pedro Cambiado', '60003334'),
        )
        self.assertEqual(chofer.sudo().contacto_pago_id.name, 'Pedro Cambiado')

    def test_suspender_corta_el_enlace_y_reactivar_lo_devuelve(self):
        chofer = self.alta().chofer_id
        token = chofer.sudo().transportista_id.token
        self.assertEqual(self.url_open(f'/repartidor/{token}').status_code, 200)
        chofer.with_user(self.ger).action_suspender()
        self.assertFalse(chofer.sudo().transportista_id.active)
        self.assertEqual(self.url_open(f'/repartidor/{token}').status_code, 404, 'el enlace se corta al suspender')
        chofer.with_user(self.ger).action_activar()
        self.assertEqual(self.url_open(f'/repartidor/{token}').status_code, 200, 'el mismo enlace vuelve')
        chofer.with_user(self.ger).write({'active': False})
        self.assertEqual(self.url_open(f'/repartidor/{token}').status_code, 404, 'archivarlo también lo corta')

    def test_un_enlace_nuevo_deja_sin_efecto_el_anterior(self):
        chofer = self.alta().chofer_id
        viejo = chofer.sudo().transportista_id.token
        chofer.with_user(self.ger).action_nuevo_enlace()
        nuevo = chofer.sudo().transportista_id.token
        self.assertNotEqual(viejo, nuevo)
        self.assertEqual(self.url_open(f'/repartidor/{viejo}').status_code, 404)
        self.assertEqual(self.url_open(f'/repartidor/{nuevo}').status_code, 200)
        self.assertIn(nuevo, chofer.sudo().enlace)
        with self.assertRaises(AccessError):
            chofer.with_user(self.zona).action_nuevo_enlace()

    def test_el_dinero_de_la_ficha_solo_lo_ven_gerencia_contabilidad_y_caja(self):
        for usuario in (self.ger, self.contadora, self.cajera):
            self.assertIn('Efectivo', self.luis.with_user(usuario).tarjeta)
        for usuario in (self.zona, self.vend):
            with self.assertRaises(AccessError):
                self.luis.with_user(usuario).efectivo_por_rendir  # noqa: B018
            with self.assertRaises(AccessError):
                self.luis.with_user(usuario).tarjeta  # noqa: B018

    def test_mandar_el_enlace_arma_el_whatsapp_sin_el_pin(self):
        chofer = self.alta().chofer_id
        accion = chofer.with_user(self.ger).action_mandar_enlace()
        self.assertEqual(accion['type'], 'ir.actions.act_url')
        self.assertIn('whatsapp', accion['url'])
        self.assertIn('repartidor', accion['url'].replace('%2F', '/'))
        self.assertNotIn(chofer.sudo().pin_hash or 'x', accion['url'])

    def test_sin_la_clave_del_pin_el_aviso_es_claro_y_no_se_crea_nada(self):
        from unittest.mock import patch

        from odoo.addons.dcasa_socios.models import reglas as R

        alta = self.env['dcasa.chofer.alta'].with_user(self.ger).create({'name': 'Sin Clave', 'celular': '6000-8899'})
        faltan = R.FaltaConfigurar('DCASA_PIN_PEPPER', 'Falta la pimienta del PIN (variable DCASA_PIN_PEPPER).')
        # La variable de verdad vacía: lo que ve la persona es el mensaje amable, no el de la excepción.
        with (
            patch.object(type(self.env['dcasa.chofer']), '_guardar_pin', side_effect=faltan),
            self.assertRaises(UserError) as error,
        ):
            alta.action_crear()
        mensaje = str(error.exception)
        self.assertIn('falta una configuración del servidor', mensaje)
        self.assertIn('quien administra el sistema', mensaje)
        self.assertNotIn('PEPPER', mensaje)
        self.assertNotIn('DCASA', mensaje.upper())
        self.assertNotIn('Traceback', str(error.exception))

    def test_la_tarjeta_lleva_el_qr_aunque_la_pantalla_pida_los_binarios_por_tamano(self):
        """La pantalla lee con ``bin_size``: antes el QR salía como el texto «8.08 Kb» y la imagen no se veía."""
        chofer = self.env['dcasa.chofer'].with_user(self.ger).create({'name': 'Con QR', 'celular': '6000-8877'})
        tarjeta = chofer.with_context(bin_size=True).tarjeta
        self.assertIn('src="data:image/png;base64,iVBOR', str(tarjeta))

    def test_sin_la_clave_del_pin_dar_un_pin_nuevo_tampoco_muestra_jerga(self):
        import os
        from unittest.mock import patch

        chofer = self.env['dcasa.chofer'].with_user(self.ger).create({'name': 'Sin Clave 2', 'celular': '6000-8898'})
        with patch.dict(os.environ, {'DCASA_PIN_PEPPER': ''}), self.assertRaises(UserError) as error:
            chofer.action_reiniciar_pin()
        self.assertNotIn('PEPPER', str(error.exception))
        self.assertIn('quien administra el sistema', str(error.exception))
