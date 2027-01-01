"""«Enlace de pago» en la cotización (auditoría de comodidad, 2027-01-01): el mismo enlace único ``/mi-compra`` de
Conversaciones y de la Zona, a un toque desde el pedido, sin abrir el chat. Las reglas son las de siempre
(``dcasa.enlace.pago`` y ``dcasa.compra.enlace``): aquí solo se comprueba la puerta nueva."""
from urllib.parse import unquote

from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged

from .test_compra_cliente import CompraCase


@tagged('post_install', '-at_install')
class TestEnlaceDePagoDesdeElPedido(CompraCase):

    def tocar(self, usuario=None, orden=None):
        return (orden or self.orden).with_user(usuario or self.vendedora).action_dcasa_enlace_de_pago()

    def test_sale_el_mismo_enlace_unico_listo_para_whatsapp(self):
        del_chat = self.sacar(entrega='retiro')['enlace']
        accion = self.tocar()
        self.assertEqual(accion['type'], 'ir.actions.act_url')
        url = unquote(accion['url'])
        self.assertIn('api.whatsapp.com/send', url)
        self.assertIn(del_chat, url, 'el del pedido y el del chat son la misma dirección')
        self.assertIn('/mi-compra/', url)
        self.assertNotIn('/my/orders/', url)
        self.assertIn(self.orden.name, url)
        self.assertEqual(self.orden.state, 'sent', 'como «Enviar por WhatsApp»: la cotización queda enviada')
        notas = self.orden.sudo().message_ids.mapped('body')
        self.assertTrue(any('Enlace de pago' in nota and 'desde el pedido' in nota for nota in notas))
        self.assertFalse(any('/mi-compra/' in nota for nota in notas), 'el enlace no queda escrito en la Actividad')

    def test_con_datos_que_el_cliente_completa_sale_igual_y_se_lo_dice(self):
        self.vaciar()
        url = unquote(self.tocar()['url'])
        self.assertIn('/mi-compra/', url)
        self.assertIn('Completa', url)

    def test_apagado_para_las_vendedoras_no_sale_y_dice_donde_se_enciende(self):
        self.za_ajustes.sudo().enlace_pago_vendedoras = False
        with self.assertRaises(AccessError) as error:
            self.tocar()
        self.assertIn('Enlace de pago para las vendedoras', str(error.exception))
        self.assertFalse(self.env['dcasa.compra.enlace'].sudo().search([('orden_id', '=', self.orden.id)]))
        # La persona de la Zona lo saca siempre, como en su pantalla.
        self.orden.sudo().user_id = self.persona_za
        self.assertIn('/mi-compra/', unquote(self.tocar(self.persona_za)['url']))

    def test_la_venta_de_otra_vendedora_no(self):
        with self.assertRaises(AccessError):
            self.tocar(self.otra)

    def test_un_agente_no_lo_saca(self):
        with self.assertRaises(AccessError):
            self.tocar(self.agente)

    def test_sin_celular_o_ya_pagada_lo_dice_y_no_sale(self):
        self.cliente.sudo().phone = False
        with self.assertRaises(UserError):
            self.tocar()
        self.assertFalse(self.env['dcasa.compra.enlace'].sudo().search([('orden_id', '=', self.orden.id)]))

    def test_una_venta_confirmada_sin_pagar_usa_el_enlace_de_siempre(self):
        self.sacar(entrega='retiro')   # ya se dijo cómo se entrega (eso se contesta en el chat)
        self.orden.sudo().action_confirm()
        url = unquote(self.tocar()['url'])
        self.assertIn('/my/orders/', url)
        self.assertIn('allow_payment=yes', url)

    def test_el_boton_esta_en_la_cotizacion_y_el_correo_pasa_a_acciones(self):
        arbol = self.env['sale.order'].with_user(self.vendedora).get_view(
            self.env.ref('sale.view_order_form').id, 'form')['arch']
        self.assertIn('name="action_dcasa_enlace_de_pago"', arbol)
        self.assertTrue(Form(self.orden.with_user(self.vendedora)))
