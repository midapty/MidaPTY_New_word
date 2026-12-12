"""El plazo de entrega y los «días hábiles para despachar» del abono son UNA sola fuente (models/plazo.py).

Regla: el texto del sitio (Ajustes › Sitio web › «Plazo de entrega a domicilio») gana; sin texto, el número de días
hábiles arma la frase estándar; sin ninguno de los dos no se dice nada. El sistema nunca trae un día de fábrica.
"""
from odoo.tests import TransactionCase, tagged

from .comun import AbonoComun

DIAS = 'dcasa_abono_precio.dias_de_despacho'
TEXTO = 'TEXTO DE PRUEBA: tu pedido sale cuando la dueña lo diga.'
FRASE_3 = 'Tu pedido se despacha en 3 días hábiles.'


@tagged('post_install', '-at_install')
class TestPlazoUnico(AbonoComun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_abono()

    def poner(self, texto='', dias=''):
        self.website.sudo().dcasa_plazo_entrega = texto
        self.env['ir.config_parameter'].sudo().set_param(DIAS, dias)

    def test_de_fabrica_no_se_dice_ningun_plazo(self):
        self.poner()
        orden = self.pedido()
        self.assertEqual(self.website._dcasa_plazo_texto(), '')
        self.assertEqual(orden._dcasa_plazo_entrega_texto(), '')
        self.assertEqual(orden._dcasa_abono_estado()['despacho'], '')

    def test_solo_los_dias_arman_la_frase_estandar_en_todas_partes(self):
        self.poner(dias='3')
        orden = self.pedido()
        self.assertEqual(self.website._dcasa_plazo_texto(), FRASE_3)
        self.assertEqual(orden._dcasa_plazo_entrega_texto(), FRASE_3, 'la que ven la tienda, el correo y Mi cuenta')
        self.assertEqual(orden._dcasa_abono_estado()['despacho'], FRASE_3, 'la del resumen del abono: la misma')

    def test_el_texto_del_sitio_gana_y_la_frase_de_los_dias_no_se_repite(self):
        self.poner(texto=TEXTO, dias='3')
        orden = self.pedido()
        self.assertEqual(orden._dcasa_plazo_entrega_texto(), TEXTO)
        self.assertEqual(orden._dcasa_abono_estado()['despacho'], TEXTO)
        self.assertNotIn('días hábiles', orden._dcasa_plazo_entrega_texto())

    def test_con_retiro_en_tienda_no_se_dice_ni_en_el_abono(self):
        self.poner(texto=TEXTO, dias='3')
        orden = self.pedido(carrier=self.retiro)
        self.assertEqual(orden._dcasa_plazo_entrega_texto(), '')
        self.assertEqual(orden._dcasa_abono_estado()['despacho'], '')

    def test_un_numero_fuera_de_rango_no_promete_nada(self):
        for malo in ('0', '-2', '61', 'tres'):
            with self.subTest(dias=malo):
                self.poner(dias=malo)
                self.assertEqual(self.website._dcasa_plazo_texto(), '')

    def test_una_compra_que_no_es_de_la_web_no_lo_dice(self):
        self.poner(texto=TEXTO)
        orden = self.pedido()
        orden.website_id = False
        self.assertEqual(orden._dcasa_plazo_entrega_texto(), '')
        self.assertEqual(orden._dcasa_abono_estado()['despacho'], '')
