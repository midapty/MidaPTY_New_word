"""Los datos de envío OBLIGATORIOS para las vendedoras (el dueño, 2026-12-23): el arranque lo enciende una sola vez
(``DCASA_ENVIO_OBLIGATORIO``), vale también en un negocio sin tienda física (sin «Retiro en tienda») y, mientras no haya
tarifa de envíos, una persona le pone el precio al envío a domicilio."""
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from .test_envio_conversaciones import CERCA, EnvioChatCase


class VendedoraCase(EnvioChatCase):

    def setUp(self):
        super().setUp()
        # Un negocio sin tienda: no hay método de retiro que escoger.
        vacio = self.env['delivery.carrier'].sudo()
        parche = patch.object(type(self.env['dcasa.za.caso']), '_za_metodo_retiro', return_value=vacio)
        parche.start()
        self.addCleanup(parche.stop)
        self.env['ir.config_parameter'].sudo().set_param('dcasa_zona_ataque.envio_obligatorio_puesto', False)
        self.za_ajustes.sudo().write({'envio_obligatorio_ventas': False, 'envio_obligatorio_juan': False})
        self.za_ajustes._dcasa_aplicar_envio_obligatorio()

    def poner(self, opcion, **extra):
        return self.panel().envio_poner_entrega(self.conv.id, self.orden.id, opcion, **extra)

    def confirmar(self):
        self.orden.with_user(self.vendedora).action_confirm()

    def tarifa_aprobada(self, si):
        estado = {**self.env['dcasa.envio.tarifa'].sudo()._estado_publico(), 'aprobada': si}
        parche = patch.object(type(self.env['dcasa.envio.tarifa']), '_estado_publico', return_value=estado)
        parche.start()
        self.addCleanup(parche.stop)


@tagged('post_install', '-at_install')
class TestDatosDeEnvioObligatorios(VendedoraCase):

    def test_el_arranque_lo_enciende_una_sola_vez(self):
        campos = ('envio_obligatorio_zona', 'envio_obligatorio_ventas', 'envio_obligatorio_juan', 'envio_vendedoras',
                  'pagos_inicio_activo')
        for campo in campos:
            self.assertTrue(self.za_ajustes[campo], campo)
        self.za_ajustes.with_user(self.gerente).write({'envio_obligatorio_ventas': False})
        self.assertFalse(self.za_ajustes._dcasa_aplicar_envio_obligatorio())
        self.assertFalse(self.za_ajustes.envio_obligatorio_ventas, 'lo que cambia Gerencia no se pisa')

    def test_sin_tienda_fisica_tambien_se_exige_y_no_se_ofrece_el_retiro(self):
        with self.assertRaisesRegex(UserError, 'di cómo se entrega') as error:
            self.confirmar()
        self.assertIn('a domicilio', str(error.exception))
        self.assertIn('mensajería', str(error.exception))
        self.assertNotIn('retira en la tienda', str(error.exception))
        self.assertEqual(self.orden.state, 'draft')

    def test_mensajeria_pide_precio_direccion_y_celular(self):
        self.poner('mensajeria')
        with self.assertRaisesRegex(UserError, 'no tiene precio'):
            self.confirmar()
        self.poner('mensajeria', monto=6.0)
        calle, celular = self.cliente.street, self.cliente.phone
        self.cliente.sudo().street = False
        with self.assertRaisesRegex(UserError, 'falta a dónde se lleva'):
            self.confirmar()
        self.cliente.sudo().write({'street': calle, 'phone': False})
        with self.assertRaisesRegex(UserError, 'falta el celular'):
            self.confirmar()
        self.cliente.sudo().phone = celular
        self.confirmar()
        self.assertEqual(self.orden.state, 'sale')

    def test_a_domicilio_sin_tarifa_la_persona_pone_el_precio(self):
        self.tarifa_aprobada(False)
        r = self.poner('domicilio')
        self.assertTrue(r['orden']['a_mano'])
        with self.assertRaisesRegex(UserError, 'ni el precio del envío'):
            self.confirmar()
        for malo in (0, -8, True, 5000, 'ocho'):
            with self.subTest(malo=malo), self.assertRaises(UserError), self.env.cr.savepoint():
                self.poner('domicilio', monto=malo)
        r = self.poner('domicilio', monto=8.0)
        self.assertFalse(r['orden']['falta'])
        self.assertFalse(r['orden']['a_mano'])
        self.assertEqual(self.lineas_de_envio().mapped('price_unit'), [8.0])
        self.assertTrue(any('le puso el precio' in (m.body or '') for m in self.orden.message_ids))
        # Con la dirección escrita basta para una vendedora; sin dirección ni punto, no.
        calle = self.cliente.street
        self.cliente.sudo().street = False
        with self.assertRaisesRegex(UserError, 'falta a dónde se lleva'):
            self.confirmar()
        self.cliente.sudo().street = calle
        self.confirmar()
        self.assertEqual(self.orden.state, 'sale')

    def test_con_precio_en_la_tabla_nadie_lo_pone_a_mano(self):
        self.cliente.sudo()._dcasa_poner_ubicacion(*CERCA, 'pin', confirmada=True)
        r = self.poner('domicilio', lugar_id=self.cliente.dcasa_ubic_lugar_id.id)
        self.assertTrue(r['envio']['agregado'], r)
        self.assertFalse(r['orden']['a_mano'])
        antes = self.lineas_de_envio().price_unit
        with self.assertRaisesRegex(UserError, 'tiene precio en la tabla'):
            self.poner('domicilio', monto=1.0)
        self.assertEqual(self.lineas_de_envio().price_unit, antes)
        self.confirmar()
        self.assertEqual(self.orden.state, 'sale')

    def test_la_zona_sigue_pidiendo_la_ubicacion_exacta(self):
        self.tarifa_aprobada(False)
        self.poner('domicilio', monto=12.0)
        self.assertEqual(self.orden._dcasa_como_se_entrega('ventas')['falta'], '')
        self.assertEqual(self.orden._dcasa_como_se_entrega()['falta'], 'sin_punto')
