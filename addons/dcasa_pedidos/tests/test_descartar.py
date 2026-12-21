"""«Descartar»: una cotización se cancela de un clic (sin asistente ni motivo), una o varias desde la lista, se puede
recuperar, y lo que ya no es cotización o ya tiene dinero no se toca por este camino."""
from unittest.mock import patch

from lxml import etree

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged

from .comun_acciones import AccionesComun


@tagged('post_install', '-at_install')
class TestDescartarCotizacion(AccionesComun, TransactionCase):

    def test_un_clic_cancela_deja_nota_y_se_recupera(self):
        orden = self.pedido()
        self.assertEqual(orden.state, 'draft')
        self.assertTrue(orden.with_user(self.vendedora).action_dcasa_descartar_cotizacion())
        self.assertEqual(orden.state, 'cancel')
        self.assertIn('Cotización descartada', self.mensajes(orden))
        orden.action_draft()
        self.assertEqual(orden.state, 'draft', 'se recupera con «Establecer como cotización»')

    def test_varias_a_la_vez_desde_la_lista(self):
        ordenes = self.pedido() | self.pedido()
        accion = self.env.ref('dcasa_pedidos.accion_descartar_cotizaciones')
        self.assertEqual(accion.binding_view_types, 'list')
        accion.with_user(self.vendedora).with_context(
            active_model='sale.order', active_ids=ordenes.ids, active_id=ordenes[0].id).run()
        self.assertEqual(set(ordenes.mapped('state')), {'cancel'})

    def test_un_pedido_confirmado_no_se_descarta(self):
        orden = self.mostrador()
        with self.assertRaisesRegex(UserError, 'Cancelar pedido'):
            orden.with_user(self.vendedora).action_dcasa_descartar_cotizacion()
        self.assertEqual(orden.state, 'sale')

    def test_si_una_no_se_puede_no_se_descarta_ninguna(self):
        cotizacion, confirmado = self.pedido(), self.mostrador()
        with self.assertRaises(UserError):
            (cotizacion | confirmado).with_user(self.vendedora).action_dcasa_descartar_cotizacion()
        self.assertEqual(cotizacion.state, 'draft')

    def test_con_dinero_cobrado_manda_a_cancelar_pedido(self):
        orden = self.pedido()
        clase = type(self.env['sale.order'])
        dinero = {'cobrado': 25.0, 'reembolsado': 0.0, 'pasarela': 25.0, 'reembolso_pendiente': 0.0}
        with patch.object(clase, '_dcasa_dinero', lambda s: dinero):
            with self.assertRaisesRegex(UserError, 'dinero cobrado'):
                orden.with_user(self.vendedora).action_dcasa_descartar_cotizacion()
        self.assertEqual(orden.state, 'draft')

    def test_fuera_del_equipo_no_puede(self):
        portal = self.env['res.users'].create({
            'name': 'Cliente portal descartar', 'login': 'portal_descartar',
            'group_ids': [(6, 0, [self.env.ref('base.group_portal').id])]})
        orden = self.pedido()
        with self.assertRaises(AccessError):
            orden.with_user(portal).action_dcasa_descartar_cotizacion()
        self.assertEqual(orden.state, 'draft')

    def test_el_boton_esta_a_la_vista_solo_en_cotizaciones(self):
        arch = self.env['sale.order'].get_view(self.env.ref('sale.view_order_form').id, 'form')['arch']
        botones = etree.fromstring(arch).xpath('//header/button[@name="action_dcasa_descartar_cotizacion"]')
        self.assertEqual(len(botones), 1)
        self.assertNotIn('o_dcasa_en_acciones', botones[0].get('class', ''), 'a la vista, no escondido en Acciones')
        self.assertTrue(botones[0].get('confirm'), 'pide confirmar antes de descartar')
