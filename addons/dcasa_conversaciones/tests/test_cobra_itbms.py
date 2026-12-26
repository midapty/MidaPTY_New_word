"""El Worker sabe si el negocio cobra ITBMS (``cobra_itbms`` en la configuración, Tommalo: no).

Con ``DCASA_COBRA_ITBMS=0`` el arranque corre ``dcasa_base.aplicar_sin_itbms``; desde ahí la configuración que lee el
Worker dice ``cobra_itbms: false`` y ningún precio le llega a la clienta con «+ ITBMS» (juan/test/sin-itbms.test.ts)."""
from odoo.addons.dcasa_base import aplicar_sin_itbms, poner_itbms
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

    def test_con_el_itbms_en_el_precio_no_se_dice_mas_itbms(self):
        poner_itbms(self.env, 'incluido')
        self.assertIs(self.env.ref('dcasa_conversaciones.ajustes_juan').como_json()['cobra_itbms'], False)
        self.assertIn('ya incluyen el ITBMS', self.env['brian.herramientas']._j_aviso_precios())

    def test_el_mensaje_de_la_cotizacion_dice_la_verdad_en_cada_modo(self):
        """Con el ITBMS apagado el cliente recibía «Los precios son más ITBMS» en una cotización que no lo cobra."""
        producto = self.env['product.template'].create({'name': 'Crema mensaje ITBMS', 'list_price': 42.50})
        cliente = self.env['res.partner'].create({'name': 'Clienta mensaje ITBMS'})
        for modo, frase in (('sumado', 'son más ITBMS'), ('incluido', 'ya incluyen el ITBMS'), ('no', None)):
            poner_itbms(self.env, modo)
            orden = self.env['sale.order'].create({'partner_id': cliente.id, 'order_line': [
                (0, 0, {'product_id': producto.product_variant_id.id})]})
            texto = self.env['dcasa.conversacion']._texto_de_la_cotizacion(orden)
            self.assertIn(orden.name, texto)
            if frase:
                self.assertIn(frase, texto)
            else:
                self.assertNotIn('ITBMS', texto)
            fila = self.env['brian.herramientas']._j_cotizacion_como_dict(orden)['lineas'][0]
            self.assertEqual(fila['subtotal_texto'], '$42.50')
            self.assertEqual(fila['precio_unitario_texto'], '$42.50 + ITBMS' if modo == 'sumado' else '$42.50')
