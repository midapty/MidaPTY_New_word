"""El aviso de la hora de corte (pedido de la dueña, 2026-12-30; sábado, domingo, «Días sin envíos», antes de la hora y
agencia: 2027-01-01; models/hora_corte.py).

Se prueba con una hora de Panamá FIJA (nunca la del reloj; una prueba congela el reloj en UTC con freezegun):

* sin hora de corte (de fábrica) no sale nada, ningún día;
* viernes antes de la hora (en futuro) y después (en presente), con la hora bien escrita («la 1:00», «las 11:00»);
* sábado con su propia hora (y sin ella, la misma de lunes a viernes); la víspera del domingo dice el lunes con fecha;
* domingo y «Días sin envíos» (vacíos de fábrica): «Hoy no hay envíos» y el día en que sale de verdad;
* «Retiro en tienda» nunca; agencia con su propio texto, sin prometer días de entrega;
* los textos los cambia la dueña en Ajustes y vacío vuelve la frase de fábrica; un fallo nunca lanza un error;
* las páginas de verdad: el paso de pago (``/shop/payment``) y la ventana «Pagar» del enlace de pago.
"""
import importlib.util
import os
from datetime import datetime
from unittest.mock import patch

from freezegun import freeze_time

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger

from ..models.hora_corte import (
    AGENCIA,
    ENVIO,
    NOTA_AGENCIA,
    TEXTO_ANTES,
    TEXTO_DE_FABRICA_VIEJO,
    TEXTO_DESPUES,
    TEXTO_SIN_ENVIOS,
    Reglas,
    armar_aviso,
    leer_dias_sin_envios,
)
from .test_pago_visual import PagoVisualComun
from .test_plazo_entrega import PlazoDatos, PlazoEnLaTienda

LOGGER = 'odoo.addons.website_dcasa.models.hora_corte'
RELOJ = 'odoo.addons.website_dcasa.models.hora_corte.ahora_en_panama'
UNA_PM = 13.0
# Enero de 2027: el viernes 8, el sábado 9, el domingo 10, el lunes 11, el martes 12.
VIERNES_ANTES = datetime(2027, 1, 8, 12, 59, 59)
VIERNES_JUSTO = datetime(2027, 1, 8, 13, 0, 0)
VIERNES_NOCHE = datetime(2027, 1, 8, 21, 15, 0)
CASI_MEDIANOCHE = datetime(2027, 1, 8, 23, 59, 0)
SABADO_MANANA = datetime(2027, 1, 9, 10, 0, 0)
SABADO_MEDIODIA = datetime(2027, 1, 9, 12, 0, 0)
SABADO_TARDE = datetime(2027, 1, 9, 15, 0, 0)
DOMINGO = datetime(2027, 1, 10, 9, 0, 0)
LUNES_TARDE = datetime(2027, 1, 11, 16, 0, 0)
MARTES = datetime(2027, 1, 12, 10, 0, 0)
FERIADO = '12/01/2027'

ANTES_VIERNES = 'Si pagas después de la 1:00 p. m., lo más probable es que tu pedido salga mañana.'
DESPUES_VIERNES = 'Como pagas después de la 1:00 p. m., lo más probable es que tu pedido salga mañana.'
ANTES_SABADO = 'Si pagas después de las 11:00 a. m., lo más probable es que tu pedido salga el lunes 11 de enero.'
DESPUES_SABADO = 'Como pagas después de las 11:00 a. m., lo más probable es que tu pedido salga el lunes 11 de enero.'
DOMINGO_SIN_ENVIOS = 'Hoy no hay envíos: lo más probable es que tu pedido salga mañana.'


def reglas(**valores):
    return Reglas(**{'hora': UNA_PM, **valores})


@tagged('post_install', '-at_install')
class TestArmarAviso(TransactionCase):
    """La regla sola, sin base de datos."""

    def test_sin_hora_no_sale_nunca(self):
        for hora in (0, 0.0, None, False):
            for ahora in (VIERNES_ANTES, VIERNES_NOCHE, SABADO_TARDE, DOMINGO):
                self.assertEqual(armar_aviso(reglas(hora=hora, hora_sabado=11.0), ahora), '')

    def test_viernes_antes_de_la_hora_en_futuro(self):
        self.assertEqual(armar_aviso(reglas(), VIERNES_ANTES), ANTES_VIERNES)

    def test_viernes_antes_de_la_hora_sin_avisar_antes(self):
        self.assertEqual(armar_aviso(reglas(avisar_antes=False), VIERNES_ANTES), '')
        self.assertEqual(armar_aviso(reglas(avisar_antes=False), VIERNES_NOCHE), DESPUES_VIERNES)

    def test_viernes_a_la_hora_y_despues_en_presente(self):
        for ahora in (VIERNES_JUSTO, VIERNES_NOCHE, CASI_MEDIANOCHE):
            self.assertEqual(armar_aviso(reglas(), ahora), DESPUES_VIERNES)

    def test_sabado_con_su_propia_hora_y_la_vispera_del_domingo(self):
        self.assertEqual(armar_aviso(reglas(hora_sabado=11.0), SABADO_MANANA), ANTES_SABADO)
        self.assertEqual(armar_aviso(reglas(hora_sabado=11.0), SABADO_MEDIODIA), DESPUES_SABADO)

    def test_sabado_sin_su_hora_usa_la_de_lunes_a_viernes(self):
        self.assertEqual(armar_aviso(reglas(), SABADO_MEDIODIA),
                         'Si pagas después de la 1:00 p. m., lo más probable es que tu pedido salga el lunes 11 de '
                         'enero.')
        self.assertIn('Como pagas después de la 1:00 p. m.', armar_aviso(reglas(), SABADO_TARDE))

    def test_el_domingo_no_hay_envios(self):
        self.assertEqual(armar_aviso(reglas(), DOMINGO), DOMINGO_SIN_ENVIOS)
        self.assertEqual(armar_aviso(reglas(avisar_antes=False), DOMINGO), DOMINGO_SIN_ENVIOS, 'todo el día')

    def test_la_vispera_de_un_dia_sin_envios(self):
        sin = leer_dias_sin_envios(FERIADO)
        self.assertEqual(armar_aviso(reglas(sin_envios=sin), LUNES_TARDE),
                         'Como pagas después de la 1:00 p. m., lo más probable es que tu pedido salga el miércoles 13 '
                         'de enero.')
        self.assertEqual(armar_aviso(reglas(sin_envios=sin), MARTES),
                         'Hoy no hay envíos: lo más probable es que tu pedido salga mañana.')

    def test_sabado_con_el_lunes_sin_envios_salta_al_martes(self):
        sin = leer_dias_sin_envios('11/01/2027')
        self.assertIn('salga el martes 12 de enero', armar_aviso(reglas(hora_sabado=11.0, sin_envios=sin),
                                                                 SABADO_TARDE))

    def test_retiro_nunca(self):
        for como in ('', None, 'retiro'):
            self.assertEqual(armar_aviso(reglas(), VIERNES_NOCHE, como), '')
            self.assertEqual(armar_aviso(reglas(), DOMINGO, como), '')

    def test_agencia_con_su_propio_texto_y_sin_dias_de_entrega(self):
        self.assertEqual(
            armar_aviso(reglas(hora_sabado=11.0), SABADO_TARDE, AGENCIA),
            'Como pagas después de las 11:00 a. m., lo más probable es que tu pedido salga hacia la agencia el lunes '
            f'11 de enero. {NOTA_AGENCIA}')
        self.assertIn('hacia la agencia mañana', armar_aviso(reglas(), VIERNES_ANTES, AGENCIA))
        self.assertNotIn('agencia', armar_aviso(reglas(), VIERNES_ANTES, ENVIO))

    def test_textos_propios_y_vacios(self):
        propio = reglas(despues='Desde las {hora} sale {dia}.', antes='Hasta {la_hora} sale hoy.',
                        sin_envios_texto='Cerrado. Sale {dia}.')
        self.assertEqual(armar_aviso(propio, VIERNES_NOCHE), 'Desde las 1:00 p. m. sale mañana.')
        self.assertEqual(armar_aviso(propio, VIERNES_ANTES), 'Hasta la 1:00 p. m. sale hoy.')
        self.assertEqual(armar_aviso(propio, DOMINGO), 'Cerrado. Sale mañana.')
        self.assertEqual(armar_aviso(reglas(despues='Hoy ya no sale.'), VIERNES_NOCHE), 'Hoy ya no sale.')
        self.assertEqual(armar_aviso(reglas(despues='Llaves {otra} {hora}'), VIERNES_NOCHE), 'Llaves {otra} 1:00 p. m.',
                         'otras llaves no rompen nada')
        self.assertEqual(armar_aviso(reglas(despues='', antes=''), VIERNES_NOCHE), DESPUES_VIERNES, 'vacío = fábrica')

    def test_el_texto_viejo_de_fabrica_sigue_sirviendo(self):
        self.assertEqual(armar_aviso(reglas(despues=TEXTO_DE_FABRICA_VIEJO), VIERNES_NOCHE),
                         'Si pagas después de las 1:00 p. m., lo más probable es que tu pedido salga al día siguiente.')

    def test_las_frases_de_fabrica_no_prometen_nada(self):
        for texto in (TEXTO_ANTES, TEXTO_DESPUES, TEXTO_SIN_ENVIOS, NOTA_AGENCIA):
            self.assertNotRegex(texto, r'\d', 'sin días ni horas inventados')
            self.assertNotRegex(texto, r'(?i)remate|corre|¡¡|garantiza|24 horas|usted')
        for texto in (TEXTO_ANTES, TEXTO_DESPUES, TEXTO_SIN_ENVIOS):
            self.assertIn('lo más probable', texto)
            self.assertIn('tu pedido', texto, 'tuteo')

    def test_leer_dias_sin_envios(self):
        self.assertEqual(leer_dias_sin_envios(''), frozenset())
        self.assertEqual(len(leer_dias_sin_envios('12/01/2027\n 3-11-2027 \n\n01/05/2027, 20/12/2027')), 4)
        for malo in ('31/02/2027', 'mañana', '12/01'):
            with self.assertRaises(ValueError):
                leer_dias_sin_envios(malo)


@tagged('post_install', '-at_install')
class TestHoraCorteEnLaOrden(PlazoDatos, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_plazo()

    def poner_corte(self, hora, **valores):
        self.website.sudo().write({'dcasa_hora_corte': hora, **valores})

    def test_de_fabrica_no_hay_hora_ni_dias_y_no_sale(self):
        nuevo = self.env['website'].create({'name': 'Sitio sin hora de corte'})
        self.assertFalse(nuevo.dcasa_hora_corte)
        self.assertFalse(nuevo.dcasa_hora_corte_sabado)
        self.assertFalse(nuevo.dcasa_dias_sin_envios, 'no se inventan feriados')
        self.assertTrue(nuevo.dcasa_hora_corte_avisar_antes, 'lo que no necesita un dato nace encendido')
        self.assertEqual(nuevo.dcasa_hora_corte_texto, TEXTO_DESPUES)
        self.assertEqual(nuevo.dcasa_hora_corte_texto_antes, TEXTO_ANTES)
        self.assertEqual(nuevo.dcasa_hora_corte_texto_sin_envios, TEXTO_SIN_ENVIOS)
        for ahora in (VIERNES_NOCHE, DOMINGO):
            self.assertEqual(nuevo._dcasa_aviso_hora_corte(ahora), '')
            self.assertEqual(self.orden_web(self.domicilio)._dcasa_aviso_hora_corte_texto(ahora), '')

    def test_viernes_antes_y_despues_con_domicilio(self):
        self.poner_corte(UNA_PM)
        orden = self.orden_web(self.domicilio)
        self.assertEqual(orden._dcasa_aviso_hora_corte_texto(VIERNES_ANTES), ANTES_VIERNES)
        self.assertEqual(orden._dcasa_aviso_hora_corte_texto(VIERNES_JUSTO), DESPUES_VIERNES)

    def test_sabado_con_su_hora_domingo_y_dia_sin_envios(self):
        self.poner_corte(UNA_PM, dcasa_hora_corte_sabado=11.0, dcasa_dias_sin_envios=FERIADO)
        orden = self.orden_web(self.domicilio)
        self.assertEqual(orden._dcasa_aviso_hora_corte_texto(SABADO_MEDIODIA), DESPUES_SABADO)
        self.assertEqual(orden._dcasa_aviso_hora_corte_texto(DOMINGO), DOMINGO_SIN_ENVIOS)
        self.assertIn('el miércoles 13 de enero', orden._dcasa_aviso_hora_corte_texto(LUNES_TARDE))

    def test_usa_la_hora_de_panama_del_reloj(self):
        self.poner_corte(UNA_PM)
        orden = self.orden_web(self.domicilio)
        with patch(RELOJ, return_value=VIERNES_NOCHE):
            self.assertEqual(orden._dcasa_aviso_hora_corte_texto(), DESPUES_VIERNES)
        with patch(RELOJ, return_value=VIERNES_ANTES):
            self.assertEqual(orden._dcasa_aviso_hora_corte_texto(), ANTES_VIERNES)

    def test_con_el_reloj_congelado_en_utc_cuenta_la_fecha_de_panama(self):
        """Sábado 9 a las 2:30 a. m. en UTC = viernes 8 a las 9:30 p. m. en Panamá: sale mañana (el sábado)."""
        self.poner_corte(UNA_PM, dcasa_hora_corte_sabado=11.0)
        orden = self.orden_web(self.domicilio)
        with freeze_time('2027-01-09 02:30:00'):
            self.assertEqual(orden._dcasa_aviso_hora_corte_texto(), DESPUES_VIERNES)
        with freeze_time('2027-01-09 17:00:00'):   # 12:00 del sábado en Panamá
            self.assertEqual(orden._dcasa_aviso_hora_corte_texto(), DESPUES_SABADO)

    def test_retiro_en_tienda_nunca(self):
        self.poner_corte(UNA_PM)
        for ahora in (VIERNES_ANTES, VIERNES_NOCHE, DOMINGO):
            self.assertEqual(self.orden_web(self.retiro)._dcasa_aviso_hora_corte_texto(ahora), '')

    def test_agencia_por_el_metodo_de_entrega(self):
        self.poner_corte(UNA_PM)
        orden = self.orden_web(self.domicilio)
        with patch.object(type(orden), '_dcasa_corte_como', return_value=AGENCIA):
            aviso = orden._dcasa_aviso_hora_corte_texto(VIERNES_NOCHE)
        self.assertIn('hacia la agencia mañana', aviso)
        self.assertTrue(aviso.endswith(NOTA_AGENCIA))
        if 'dcasa_transporte' in self.env['delivery.carrier']._fields:
            agencia = self.domicilio.sudo().copy({'name': 'Agencia de prueba', 'dcasa_por_cotizar': False,
                                                  'dcasa_transporte': True})
            orden.sudo().carrier_id = agencia
            self.assertEqual(orden._dcasa_corte_como(), AGENCIA)

    def test_venta_sin_sitio_usa_el_sitio_de_su_empresa(self):
        """El enlace de pago de la Zona y de las vendedoras cobra ventas que no son de la tienda web."""
        orden = self.orden_web(self.domicilio, web=False)
        self.assertFalse(orden.website_id)
        sitio = orden._dcasa_sitio_del_corte()
        self.assertTrue(sitio)
        sitio.sudo().write({'dcasa_hora_corte': UNA_PM, 'dcasa_hora_corte_texto': False})
        self.assertEqual(orden._dcasa_aviso_hora_corte_texto(VIERNES_NOCHE), DESPUES_VIERNES)

    def test_venta_cancelada_no_lo_dice(self):
        self.poner_corte(UNA_PM)
        orden = self.orden_web(self.domicilio)
        orden._action_cancel()
        self.assertEqual(orden._dcasa_aviso_hora_corte_texto(VIERNES_NOCHE), '')

    def test_se_edita_en_ajustes_del_sitio(self):
        ajustes = self.env['res.config.settings'].create({'website_id': self.website.id})
        self.assertFalse(ajustes.dcasa_hora_corte)
        ajustes.dcasa_hora_corte = 14.25
        ajustes.dcasa_hora_corte_sabado = 10.5
        ajustes.dcasa_dias_sin_envios = FERIADO
        ajustes.dcasa_hora_corte_texto = 'Pasadas las {hora}, sale {dia}.'
        ajustes.dcasa_hora_corte_texto_antes = 'Antes de {la_hora} sale hoy.'
        ajustes.dcasa_hora_corte_texto_sin_envios = 'Hoy no salimos; sale {dia}.'
        ajustes.dcasa_hora_corte_avisar_antes = False
        ajustes.set_values()
        self.assertEqual(self.website.dcasa_hora_corte_sabado, 10.5)
        orden = self.orden_web(self.domicilio)
        self.assertEqual(orden._dcasa_aviso_hora_corte_texto(LUNES_TARDE), 'Pasadas las 2:15 p. m., sale el miércoles '
                                                                           '13 de enero.')
        self.assertEqual(orden._dcasa_aviso_hora_corte_texto(SABADO_MANANA), '', 'antes, apagado')
        self.assertEqual(orden._dcasa_aviso_hora_corte_texto(SABADO_MEDIODIA),
                         'Pasadas las 10:30 a. m., sale el lunes 11 de enero.')
        self.assertEqual(orden._dcasa_aviso_hora_corte_texto(MARTES), 'Hoy no salimos; sale mañana.')

    def test_una_hora_o_una_fecha_que_no_existe_no_se_guarda(self):
        for valores in ({'dcasa_hora_corte': 24.5}, {'dcasa_hora_corte_sabado': 30.0},
                        {'dcasa_dias_sin_envios': '31/02/2027'}, {'dcasa_dias_sin_envios': 'el lunes'}):
            with self.subTest(valores=valores), self.assertRaises(ValidationError):
                self.website.sudo().write(valores)

    def test_la_migracion_cambia_solo_la_frase_vieja_de_fabrica(self):
        ruta = os.path.join(os.path.dirname(__file__), '..', 'migrations', '19.0.1.29.0', 'post-migrate.py')
        spec = importlib.util.spec_from_file_location('migracion_hora_corte', ruta)
        migracion = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migracion)
        otro = self.env['website'].create({'name': 'Sitio con texto propio', 'dcasa_hora_corte_texto': 'Mío {hora}.'})
        self.website.sudo().write({'dcasa_hora_corte': UNA_PM, 'dcasa_hora_corte_texto': TEXTO_DE_FABRICA_VIEJO})
        migracion.migrate(self.env.cr, '19.0.1.28.3')
        self.assertEqual(self.website.dcasa_hora_corte_texto, TEXTO_DESPUES)
        self.assertEqual(self.website.dcasa_hora_corte, UNA_PM, 'la hora de la dueña no se pisa')
        self.assertEqual(otro.dcasa_hora_corte_texto, 'Mío {hora}.')

    def test_un_fallo_nunca_lanza_un_error(self):
        self.poner_corte(UNA_PM)
        orden = self.orden_web(self.domicilio)
        with patch.object(type(self.website), '_dcasa_aviso_hora_corte', side_effect=ValueError('prueba')), \
                mute_logger(LOGGER):
            self.assertEqual(orden._dcasa_aviso_hora_corte_texto(VIERNES_NOCHE), '')
        with mute_logger(LOGGER):
            self.assertEqual(self.env['sale.order']._dcasa_aviso_hora_corte_texto(VIERNES_NOCHE), '', 'sin orden')
            self.assertEqual((orden + self.orden_web(self.domicilio))._dcasa_aviso_hora_corte_texto(VIERNES_NOCHE), '',
                             'varias órdenes')


@tagged('post_install', '-at_install')
class TestHoraCorteEnLasPaginas(PlazoEnLaTienda, PagoVisualComun):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_tienda()
        cls.website.sudo().write({'dcasa_hora_corte': UNA_PM, 'dcasa_hora_corte_sabado': 11.0,
                                  'dcasa_dias_sin_envios': FERIADO})

    def setUp(self):
        super().setUp()
        self.orden = self.llenar_el_carrito()

    def avisos(self, arbol):
        return arbol.xpath(self.con_clase('o_dcasa_hora_corte', 'div'))

    def aviso_en_el_pago(self, ahora):
        with patch(RELOJ, return_value=ahora):
            _url, texto, arbol = self.pagina('/shop/payment')
        return texto, arbol, self.avisos(arbol)

    def test_el_pago_despues_de_la_hora_lo_dice_antes_de_pagar(self):
        self.elegir_entrega(self.domicilio)
        texto, arbol, avisos = self.aviso_en_el_pago(VIERNES_NOCHE)
        self.assertEqual(len(avisos), 1)
        self.assertIn(DESPUES_VIERNES, self.texto(avisos[0]))
        self.assertLess(texto.index('o_dcasa_hora_corte'), texto.index('id="o_payment_form"'),
                        'se lee ANTES de la lista de métodos de pago')
        self.assertTrue(arbol.xpath('//button[@name="o_payment_submit_button"]'), 'el botón de pagar sigue ahí')

    def test_el_pago_antes_de_la_hora_avisa_en_futuro(self):
        self.elegir_entrega(self.domicilio)
        _texto, _arbol, avisos = self.aviso_en_el_pago(VIERNES_ANTES)
        self.assertEqual(len(avisos), 1)
        self.assertIn(ANTES_VIERNES, self.texto(avisos[0]))

    def test_el_pago_antes_de_la_hora_sin_avisar_antes_no_dice_nada(self):
        self.website.sudo().dcasa_hora_corte_avisar_antes = False
        self.elegir_entrega(self.domicilio)
        texto, _arbol, avisos = self.aviso_en_el_pago(VIERNES_ANTES)
        self.assertFalse(avisos)
        self.assertNotIn('lo más probable', texto)

    def test_el_pago_un_sabado_y_la_vispera_de_un_dia_sin_envios(self):
        self.elegir_entrega(self.domicilio)
        _texto, _arbol, avisos = self.aviso_en_el_pago(SABADO_MEDIODIA)
        self.assertIn(DESPUES_SABADO, self.texto(avisos[0]))
        self.assertIn('11:00\xa0a.\xa0m.', avisos[0].text_content(), '«a. m.» no se parte en dos renglones')
        _texto, _arbol, avisos = self.aviso_en_el_pago(LUNES_TARDE)
        self.assertIn('salga el miércoles 13 de enero', self.texto(avisos[0]))

    def test_el_pago_con_retiro_en_tienda_no_dice_nada(self):
        self.elegir_entrega(self.retiro)
        for ahora in (VIERNES_ANTES, VIERNES_NOCHE, DOMINGO):
            texto, _arbol, avisos = self.aviso_en_el_pago(ahora)
            self.assertFalse(avisos)
            self.assertNotIn('lo más probable', texto)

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
        with patch(RELOJ, return_value=VIERNES_NOCHE):
            _url, _texto, arbol = self.pagina(ruta)
        avisos = self.avisos(arbol)
        self.assertEqual(len(avisos), 1)
        self.assertIn(DESPUES_VIERNES, self.texto(avisos[0]))
        self.assertTrue(avisos[0].xpath('ancestor::main[@id="sign-dialog"]'), 'dentro de la ventana «Pagar»')
        with patch(RELOJ, return_value=DOMINGO):
            _url, _texto, arbol = self.pagina(ruta)
        self.assertIn(DOMINGO_SIN_ENVIOS, self.texto(self.avisos(arbol)[0]))
