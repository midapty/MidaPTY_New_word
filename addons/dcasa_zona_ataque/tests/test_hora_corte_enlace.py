"""El aviso de la hora de corte en el enlace de pago (2026-12-30; models/hora_corte.py y
website_dcasa/models/hora_corte.py).

Con una hora de Panamá FIJA: el mensaje con el enlace de pago lleva el aviso al final y la respuesta lo devuelve en
``aviso_hora_corte``; antes de la hora en futuro (o nada, si la dueña lo apagó), después en presente; con retiro
en tienda, nada. La mensajería lleva el de envío y la agencia (sucursal de la empresa de transporte) el suyo: «sale
hacia la agencia», sin prometer días de entrega."""
from datetime import datetime
from unittest.mock import patch

from freezegun import freeze_time

from odoo.tests import tagged

from .common import AHORA
from .test_compra_cliente import CompraCase
from .test_envio_ubicacion import EntregaCase

RELOJ = 'odoo.addons.website_dcasa.models.hora_corte.ahora_en_panama'
# Miércoles 30 de diciembre de 2026 (el jueves 31 hay envíos).
ANTES = datetime(2026, 12, 30, 9, 0)
DESPUES = datetime(2026, 12, 30, 15, 0)
AVISO = 'Como pagas después de la 1:00 p. m., lo más probable es que tu pedido salga mañana.'
AVISO_ANTES = 'Si pagas después de la 1:00 p. m., lo más probable es que tu pedido salga mañana.'
AVISO_AGENCIA = ('Como pagas después de la 1:00 p. m., lo más probable es que tu pedido salga hacia la agencia mañana. '
                 'Desde ahí, el tiempo de llegada depende de la agencia.')


def poner_hora_de_corte(env, hora=13.0):
    env['website'].sudo().search([]).write({'dcasa_hora_corte': hora, 'dcasa_hora_corte_texto': False})


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestHoraCorteEnElEnlace(EntregaCase):

    def setUp(self):
        super().setUp()
        poner_hora_de_corte(self.env)

    def orden_a_domicilio(self, nombre, celular):
        partner, _c, _l, caso = self.caso_de_persona(nombre, celular)
        orden = self.con_envio_escrito(caso)
        self.completar_datos(partner)
        return caso, orden

    def test_despues_de_la_hora_el_mensaje_con_el_enlace_lo_dice(self):
        caso, orden = self.orden_a_domicilio('Nayeli Corte', '61030091')
        with patch(RELOJ, return_value=DESPUES):
            web = self.za.za_enviar_pago(caso.id, orden.id, 'web')
        texto = self.envios()[-1]['texto']
        self.assertIn(web['enlace'], texto, 'el enlace sigue ahí')
        self.assertTrue(texto.rstrip().endswith(AVISO), texto)
        self.assertEqual(web['aviso_hora_corte'], AVISO)

    def test_antes_de_la_hora_lo_dice_en_futuro(self):
        caso, orden = self.orden_a_domicilio('Nayeli Temprano', '61030092')
        with patch(RELOJ, return_value=ANTES):
            web = self.za.za_enviar_pago(caso.id, orden.id, 'web')
        self.assertTrue(self.envios()[-1]['texto'].rstrip().endswith(AVISO_ANTES))
        self.assertEqual(web['aviso_hora_corte'], AVISO_ANTES)

    def test_antes_de_la_hora_apagado_no_dice_nada(self):
        self.env['website'].sudo().search([]).write({'dcasa_hora_corte_avisar_antes': False})
        caso, orden = self.orden_a_domicilio('Nayeli Callado', '61030098')
        with patch(RELOJ, return_value=ANTES):
            web = self.za.za_enviar_pago(caso.id, orden.id, 'web')
        self.assertNotIn('lo más probable', self.envios()[-1]['texto'])
        self.assertEqual(web['aviso_hora_corte'], '')

    def test_sin_hora_de_corte_no_dice_nada(self):
        poner_hora_de_corte(self.env, 0)
        caso, orden = self.orden_a_domicilio('Nayeli Sin Hora', '61030093')
        with patch(RELOJ, return_value=DESPUES):
            web = self.za.za_enviar_pago(caso.id, orden.id, 'web')
        self.assertNotIn('lo más probable', self.envios()[-1]['texto'])
        self.assertEqual(web['aviso_hora_corte'], '')

    def test_el_boton_enlace_de_pago_lo_devuelve(self):
        caso, orden = self.orden_a_domicilio('Nayeli Boton', '61030094')
        with patch(RELOJ, return_value=DESPUES):
            resultado = self.za.za_enlace_de_pago(caso.id, orden.id)
        self.assertTrue(resultado['listo'], resultado['faltan'])
        self.assertEqual(resultado['aviso_hora_corte'], AVISO)

    def test_el_abono_no_lo_lleva(self):
        caso, orden = self.orden_a_domicilio('Nayeli Abono', '61030095')
        with patch(RELOJ, return_value=DESPUES):
            abono = self.za.za_enviar_pago(caso.id, orden.id, 'abono')
        self.assertNotIn('lo más probable', self.envios()[-1]['texto'])
        self.assertEqual(abono['aviso_hora_corte'], '')

    def test_retiro_nunca_agencia_con_su_texto_y_mensajeria_si(self):
        _caso, orden = self.orden_a_domicilio('Nayeli Agencia', '61030096')
        Reglas = type(self.env['dcasa.enlace.pago'])
        for entrega, esperado in (('retiro', ''), ('transporte', AVISO_AGENCIA), ('mensajeria', AVISO),
                                  ('domicilio', AVISO)):
            with self.subTest(entrega=entrega), patch.object(Reglas, '_entrega', return_value=entrega):
                self.assertEqual(orden._dcasa_aviso_hora_corte_texto(DESPUES), esperado)

    def test_un_fallo_no_frena_el_enlace(self):
        caso, orden = self.orden_a_domicilio('Nayeli Fallo', '61030097')
        with patch(RELOJ, side_effect=ValueError('prueba')), \
                self.assertLogs('odoo.addons.website_dcasa.models.hora_corte', 'WARNING'):
            web = self.za.za_enviar_pago(caso.id, orden.id, 'web')
        self.assertIn(web['enlace'], self.envios()[-1]['texto'])
        self.assertEqual(web['aviso_hora_corte'], '')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestHoraCorteEnMiCompra(CompraCase):
    """La página ``/mi-compra``: el aviso llega en su estado, solo cuando ya se puede pagar."""

    def setUp(self):
        super().setUp()
        poner_hora_de_corte(self.env)

    def test_con_retiro_no_sale(self):
        compra = self.compra_lista()   # completa con «retiro»
        with patch(RELOJ, return_value=DESPUES):
            estado = compra._como_lo_ve()
        self.assertTrue(estado['puede_pagar'], estado['faltan'])
        self.assertEqual(estado['aviso_hora_corte'], '')

    def test_con_envio_llega_armado(self):
        compra = self.compra_lista()
        # Lo que cuenta como envío ya lo prueba TestHoraCorteEnElEnlace: aquí, que la página lo reciba armado.
        Orden = type(self.env['sale.order'])
        with patch(RELOJ, return_value=DESPUES), patch.object(Orden, '_dcasa_corte_como', return_value='envio'):
            estado = compra._como_lo_ve()
        self.assertTrue(estado['puede_pagar'], estado['faltan'])
        self.assertEqual(estado['aviso_hora_corte'], AVISO)

    def test_sin_poder_pagar_no_se_manda(self):
        self.vaciar()
        compra = self.compra()
        with patch(RELOJ, return_value=DESPUES):
            estado = compra._como_lo_ve()
        self.assertFalse(estado['puede_pagar'])
        self.assertNotIn('aviso_hora_corte', estado)
