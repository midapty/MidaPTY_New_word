"""El libro de cobros del chofer y los botones del pedido, llamados como los llama el navegador (RPC): sin objetos en el
contexto, sin ser del equipo, con ids de otros."""
from odoo import Command
from odoo.addons.dcasa_cobro_entrega.models import cobro as modelo
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

from .common import TOTAL, CobroComun


@tagged('post_install', '-at_install')
class TestRpc(CobroComun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_cobro()
        cls.caja = new_test_user(
            cls.env, login='caja_cobro_rpc', name='Caja de prueba',
            groups='base.group_user,dcasa_base.group_caja,account.group_account_invoice')

    def setUp(self):
        super().setUp()
        self.encender()
        self.orden = self.asignar()

    def un_cobro(self):
        """Un cobro del chofer ya escrito en el libro (lo abre el sistema, nunca el navegador)."""
        tx = self.env['payment.transaction'].sudo().create({
            'provider_id': self.tilopay_prov.id, 'payment_method_id': self.env.ref(
                'dcasa_pago_tilopay.payment_method_tilopay').id, 'amount': TOTAL,
            'currency_id': self.orden.currency_id.id, 'partner_id': self.orden.partner_invoice_id.id,
            'operation': 'online_redirect', 'sale_order_ids': [Command.set(self.orden.ids)]})
        return self.env['dcasa.cobro.entrega']._abrir(
            self.orden, self.salida(self.orden), self.uno, 'tarjeta', tx, url_pago='https://pago.example/x')

    def test_el_libro_no_se_crea_ni_se_edita_ni_se_borra_por_rpc(self):
        cobro = self.un_cobro()
        monto = cobro.monto
        trampas = {modelo.CLAVE_CONTEXTO: True}
        for usuario in (self.caja, self.equipo, self.portal):
            registro = cobro.with_user(usuario).with_context(**trampas)
            with self.subTest(usuario=usuario.login):
                with self.assertRaises(UserError):
                    self.env['dcasa.cobro.entrega'].with_user(usuario).with_context(**trampas).create({
                        'order_id': self.orden.id, 'monto': 1.0})
                with self.assertRaises(UserError):
                    registro.write({'estado': 'pagado', 'monto': 0.01})
                with self.assertRaises(UserError):
                    registro.unlink()
        self.assertEqual((cobro.sudo().estado, cobro.sudo().monto), ('esperando', monto))

    def test_ya_lo_revise_exige_caja_y_solo_cierra_un_cobro_en_revision(self):
        cobro = self.un_cobro()
        for usuario in (self.equipo, self.portal):
            with self.subTest(usuario=usuario.login), self.assertRaises(AccessError):
                cobro.with_user(usuario).action_revisado()
        with self.assertRaises(UserError):               # no está en revisión: no se cierra «a la fuerza»
            cobro.with_user(self.caja).action_revisado()
        self.assertFalse(cobro.sudo().cerrado_el)
        cobro.sudo()._escribir(estado='revision')
        cobro.with_user(self.caja).action_revisado()
        self.assertEqual(cobro.sudo().revisado_por, self.caja)
        self.assertEqual(cobro.sudo().estado, 'revision', 'revisar no cambia el estado ni mueve dinero')
        with self.assertRaises(UserError):
            cobro.with_user(self.caja).action_revisado()

    def test_no_se_entrego_de_un_pedido_ajeno_se_niega_sin_decir_nada_del_cobro(self):
        cobro = self.un_cobro()
        for usuario in (self.portal,):
            with self.subTest(usuario=usuario.login), self.assertRaises(AccessError), self.env.cr.savepoint():
                self.orden.with_user(usuario).action_dcasa_no_se_entrego()
        self.assertEqual((self.orden.state, cobro.sudo().estado), ('sale', 'esperando'))

    def test_las_lineas_de_un_pedido_con_cobro_en_curso_no_se_editan_por_rpc(self):
        self.un_cobro()
        linea = self.orden.order_line.filtered(lambda lin: not lin.is_delivery)[:1]
        for usuario in (self.equipo,):
            with self.subTest(usuario=usuario.login):
                with self.assertRaises(UserError):
                    linea.with_user(usuario).write({'price_unit': 0.01})
                with self.assertRaises(UserError):
                    linea.with_user(usuario).unlink()
                with self.assertRaises(UserError):
                    self.env['sale.order.line'].with_user(usuario).create({
                        'order_id': self.orden.id, 'product_id': self.producto.id, 'price_unit': 0.01})

