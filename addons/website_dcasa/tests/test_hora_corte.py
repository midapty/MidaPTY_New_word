"""El aviso de la hora de corte (pedido de la dueña, 2026-12-30; models/hora_corte.py).

Se prueba con una hora de Panamá FIJA (nunca la del reloj):

* sin hora de corte (de fábrica) no sale nada; antes de la hora, nada; a la hora y después (hasta la medianoche), sale
  con la hora bien escrita en 12 h;
* solo con envío: «Retiro en tienda» nunca;
* el texto lo cambia la dueña en Ajustes (``{hora}`` se pone sola) y vacío vuelve la frase de fábrica;
* un fallo nunca lanza un error (devuelve ``''``);
* las páginas de verdad: el paso de pago (``/shop/payment``) y la ventana «Pagar» del pedido a la que lleva el enlace de
  pago (``/my/orders/<id>``).
"""
from datetime import datetime
from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger

from ..models.hora_corte import TEXTO_DE_FABRICA, armar_aviso
from .test_pago_visual import PagoVisualComun
from .test_plazo_entrega import PlazoDatos, PlazoEnLaTienda

LOGGER = 'odoo.addons.website_dcasa.models.hora_corte'
RELOJ = 'odoo.addons.website_dcasa.models.hora_corte.ahora_en_panama'
UNA_PM = 13.0
ANTES = datetime(2026, 12, 30, 12, 59, 59)
JUSTO = datetime(2026, 12, 30, 13, 0, 0)
DESPUES = datetime(2026, 12, 30, 21, 15, 0)
CASI_MEDIANOCHE = datetime(2026, 12, 30, 23, 59, 0)
MADRUGADA = datetime(2026, 12, 31, 0, 30, 0)
AVISO_UNA_PM = 'Si pagas después de las 1:00 p. m., lo más probable es que tu pedido salga al día siguiente.'


@tagged('post_install', '-at_install')
class TestArmarAviso(TransactionCase):
    """La regla sola, sin base de datos."""

    def test_sin_hora_no_sale_nunca(self):
        for hora in (0, 0.0, None, False):
            self.assertEqual(armar_aviso(hora, TEXTO_DE_FABRICA, DESPUES), '')
            self.assertEqual(armar_aviso(hora, TEXTO_DE_FABRICA, CASI_MEDIANOCHE), '')

    def test_antes_de_la_hora_no_sale(self):
        self.assertEqual(armar_aviso(UNA_PM, TEXTO_DE_FABRICA, ANTES), '')
        self.assertEqual(armar_aviso(UNA_PM, TEXTO_DE_FABRICA, MADRUGADA), '', 'pasada la medianoche es otro día')

    def test_a_la_hora_y_despues_sale_con_la_hora_en_12_horas(self):
        for ahora in (JUSTO, DESPUES, CASI_MEDIANOCHE):
            self.assertEqual(armar_aviso(UNA_PM, TEXTO_DE_FABRICA, ahora), AVISO_UNA_PM)

    def test_minutos_y_horas_de_la_manana(self):
        self.assertIn('las 3:30 p. m.', armar_aviso(15.5, TEXTO_DE_FABRICA, DESPUES))
        self.assertIn('las 11:45 a. m.', armar_aviso(11.75, TEXTO_DE_FABRICA, JUSTO))
        self.assertIn('las 12:00 p. m.', armar_aviso(12.0, TEXTO_DE_FABRICA, JUSTO))

    def test_texto_propio_y_vacio(self):
        self.assertEqual(armar_aviso(UNA_PM, 'Desde las {hora} sale mañana.', DESPUES),
                         'Desde las 1:00 p. m. sale mañana.')
        self.assertEqual(armar_aviso(UNA_PM, 'Hoy ya no sale.', DESPUES), 'Hoy ya no sale.', 'sin {hora} va tal cual')
        self.assertEqual(armar_aviso(UNA_PM, '   ', DESPUES), AVISO_UNA_PM, 'vacío = la frase de fábrica')
        self.assertEqual(armar_aviso(UNA_PM, 'Llaves {otra} {hora}', DESPUES), 'Llaves {otra} 1:00 p. m.',
                         'otras llaves no rompen nada')

    def test_la_frase_de_fabrica_no_promete_nada(self):
        self.assertNotRegex(TEXTO_DE_FABRICA, r'\d', 'sin días ni horas inventados')
        self.assertIn('lo más probable', TEXTO_DE_FABRICA)
        self.assertIn('pagas', TEXTO_DE_FABRICA, 'tuteo')
        self.assertNotRegex(TEXTO_DE_FABRICA, r'(?i)remate|corre|¡¡|garantiza')


@tagged('post_install', '-at_install')
class TestHoraCorteEnLaOrden(PlazoDatos, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_plazo()

    def poner_corte(self, hora, texto=None):
        valores = {'dcasa_hora_corte': hora}
        if texto is not None:
            valores['dcasa_hora_corte_texto'] = texto
        self.website.sudo().write(valores)

    def test_de_fabrica_no_hay_hora_y_no_sale(self):
        nuevo = self.env['website'].create({'name': 'Sitio sin hora de corte'})
        self.assertFalse(nuevo.dcasa_hora_corte)
        self.assertEqual(nuevo.dcasa_hora_corte_texto, TEXTO_DE_FABRICA)
        self.assertEqual(nuevo._dcasa_aviso_hora_corte(DESPUES), '')
        self.assertEqual(self.orden_web(self.domicilio)._dcasa_aviso_hora_corte_texto(DESPUES), '')

    def test_antes_de_la_hora_no_sale(self):
        self.poner_corte(UNA_PM)
        self.assertEqual(self.orden_web(self.domicilio)._dcasa_aviso_hora_corte_texto(ANTES), '')

    def test_despues_de_la_hora_sale_con_domicilio(self):
        self.poner_corte(UNA_PM)
        orden = self.orden_web(self.domicilio)
        self.assertEqual(orden._dcasa_aviso_hora_corte_texto(JUSTO), AVISO_UNA_PM)
        self.assertEqual(orden._dcasa_aviso_hora_corte_texto(DESPUES), AVISO_UNA_PM)

    def test_usa_la_hora_de_panama_del_reloj(self):
        self.poner_corte(UNA_PM)
        orden = self.orden_web(self.domicilio)
        with patch(RELOJ, return_value=DESPUES):
            self.assertEqual(orden._dcasa_aviso_hora_corte_texto(), AVISO_UNA_PM)
        with patch(RELOJ, return_value=ANTES):
            self.assertEqual(orden._dcasa_aviso_hora_corte_texto(), '')

    def test_retiro_en_tienda_nunca(self):
        self.poner_corte(UNA_PM)
        self.assertEqual(self.orden_web(self.retiro)._dcasa_aviso_hora_corte_texto(DESPUES), '')

    def test_venta_sin_sitio_usa_el_sitio_de_su_empresa(self):
        """El enlace de pago de la Zona y de las vendedoras cobra ventas que no son de la tienda web."""
        self.poner_corte(UNA_PM)
        orden = self.orden_web(self.domicilio, web=False)
        self.assertFalse(orden.website_id)
        sitio = orden._dcasa_sitio_del_corte()
        self.assertTrue(sitio)
        sitio.sudo().write({'dcasa_hora_corte': UNA_PM, 'dcasa_hora_corte_texto': False})
        self.assertEqual(orden._dcasa_aviso_hora_corte_texto(DESPUES), AVISO_UNA_PM)

    def test_venta_cancelada_no_lo_dice(self):
        self.poner_corte(UNA_PM)
        orden = self.orden_web(self.domicilio)
        orden._action_cancel()
        self.assertEqual(orden._dcasa_aviso_hora_corte_texto(DESPUES), '')

    def test_el_texto_de_la_duena(self):
        self.poner_corte(17.5, 'Después de las {hora} tu pedido sale mañana.')
        self.assertEqual(self.orden_web(self.domicilio)._dcasa_aviso_hora_corte_texto(DESPUES),
                         'Después de las 5:30 p. m. tu pedido sale mañana.')

    def test_se_edita_en_ajustes_del_sitio(self):
        ajustes = self.env['res.config.settings'].create({'website_id': self.website.id})
        self.assertFalse(ajustes.dcasa_hora_corte)
        ajustes.dcasa_hora_corte = 14.25
        ajustes.dcasa_hora_corte_texto = 'Pasadas las {hora}, sale mañana.'
        ajustes.set_values()
        self.assertEqual(self.website.dcasa_hora_corte, 14.25)
        self.assertEqual(self.orden_web(self.domicilio)._dcasa_aviso_hora_corte_texto(DESPUES),
                         'Pasadas las 2:15 p. m., sale mañana.')

    def test_una_hora_que_no_existe_no_se_guarda(self):
        with self.assertRaises(ValidationError):
            self.website.sudo().dcasa_hora_corte = 24.5

    def test_un_fallo_nunca_lanza_un_error(self):
        self.poner_corte(UNA_PM)
        orden = self.orden_web(self.domicilio)
        with patch.object(type(self.website), '_dcasa_aviso_hora_corte', side_effect=ValueError('prueba')), \
                mute_logger(LOGGER):
            self.assertEqual(orden._dcasa_aviso_hora_corte_texto(DESPUES), '')
        with mute_logger(LOGGER):
            self.assertEqual(self.env['sale.order']._dcasa_aviso_hora_corte_texto(DESPUES), '', 'sin orden')
            self.assertEqual((orden + self.orden_web(self.domicilio))._dcasa_aviso_hora_corte_texto(DESPUES), '',
                             'varias órdenes')


@tagged('post_install', '-at_install')
class TestHoraCorteEnLasPaginas(PlazoEnLaTienda, PagoVisualComun):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_tienda()
        cls.website.sudo().dcasa_hora_corte = UNA_PM

    def setUp(self):
        super().setUp()
        self.orden = self.llenar_el_carrito()

    def avisos(self, arbol):
        return arbol.xpath(self.con_clase('o_dcasa_hora_corte', 'div'))

    def test_el_pago_despues_de_la_hora_lo_dice_antes_de_pagar(self):
        self.elegir_entrega(self.domicilio)
        with patch(RELOJ, return_value=DESPUES):
            _url, texto, arbol = self.pagina('/shop/payment')
        avisos = self.avisos(arbol)
        self.assertEqual(len(avisos), 1)
        self.assertIn(AVISO_UNA_PM, self.texto(avisos[0]))
        self.assertLess(texto.index('o_dcasa_hora_corte'), texto.index('id="o_payment_form"'),
                        'se lee ANTES de la lista de métodos de pago')
        self.assertTrue(arbol.xpath('//button[@name="o_payment_submit_button"]'), 'el botón de pagar sigue ahí')

    def test_el_pago_antes_de_la_hora_no_dice_nada(self):
        self.elegir_entrega(self.domicilio)
        with patch(RELOJ, return_value=ANTES):
            _url, texto, arbol = self.pagina('/shop/payment')
        self.assertFalse(self.avisos(arbol))
        self.assertNotIn('día siguiente', texto)

    def test_el_pago_con_retiro_en_tienda_no_dice_nada(self):
        self.elegir_entrega(self.retiro)
        with patch(RELOJ, return_value=DESPUES):
            _url, texto, arbol = self.pagina('/shop/payment')
        self.assertFalse(self.avisos(arbol))
        self.assertNotIn('día siguiente', texto)

    def test_un_fallo_no_tumba_la_pagina_de_pago(self):
        self.elegir_entrega(self.domicilio)
        with patch(RELOJ, side_effect=ValueError('prueba')), mute_logger(LOGGER):
            _url, _texto, arbol = self.pagina('/shop/payment')
        self.assertFalse(self.avisos(arbol))
        self.assertTrue(arbol.xpath('//button[@name="o_payment_submit_button"]'))

    def test_la_ventana_pagar_del_enlace_de_pago_lo_dice(self):
        """El enlace de pago es la página del pedido con ``allow_payment=yes`` (dcasa_zona_ataque/enlace_pago.py)."""
        self.elegir_entrega(self.domicilio)
        self.orden.sudo().write({'require_payment': True, 'require_signature': False, 'prepayment_percent': 1.0})
        self.assertTrue(self.orden._has_to_be_paid())
        self.authenticate(None, None)
        ruta = self.orden.get_portal_url(query_string='&allow_payment=yes')
        with patch(RELOJ, return_value=DESPUES):
            _url, _texto, arbol = self.pagina(ruta)
        avisos = self.avisos(arbol)
        self.assertEqual(len(avisos), 1)
        self.assertIn(AVISO_UNA_PM, self.texto(avisos[0]))
        self.assertTrue(avisos[0].xpath('ancestor::main[@id="sign-dialog"]'), 'dentro de la ventana «Pagar»')
        with patch(RELOJ, return_value=ANTES):
            _url, _texto, arbol = self.pagina(ruta)
        self.assertFalse(self.avisos(arbol))
