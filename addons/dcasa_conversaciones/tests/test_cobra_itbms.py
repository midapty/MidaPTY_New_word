"""El Worker sabe si el negocio cobra ITBMS (``cobra_itbms`` en la configuración, Tommalo: no).

Con ``DCASA_COBRA_ITBMS=0`` el arranque corre ``dcasa_base.aplicar_sin_itbms``; desde ahí la configuración que lee el
Worker dice ``cobra_itbms: false`` y ningún precio le llega a la clienta con «+ ITBMS» (juan/test/sin-itbms.test.ts)."""
from odoo.addons.dcasa_base import aplicar_sin_itbms
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestCobraItbmsEnLaConfiguracion(TransactionCase):

    def test_la_configuracion_dice_si_se_cobra(self):
        ajustes = self.env.ref('dcasa_conversaciones.ajustes_juan')
        self.assertIs(ajustes.como_json()['cobra_itbms'], True, 'de fábrica, como Tommalo')
        aplicar_sin_itbms(self.env)
        self.assertIs(ajustes.como_json()['cobra_itbms'], False)

    def test_la_nota_de_precios_de_juan_no_habla_de_un_impuesto_que_no_se_cobra(self):
        herramientas = self.env['brian.herramientas']
        self.assertIn('ITBMS', herramientas._j_aviso_precios())
        aplicar_sin_itbms(self.env)
        self.assertNotIn('ITBMS', herramientas._j_aviso_precios())
        self.assertIn('disponibilidad', herramientas._j_aviso_precios())
