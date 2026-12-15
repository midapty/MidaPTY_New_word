"""Lo que NO se puede hacer por RPC con el dinero de la entrega (efectivo del chofer, transportistas, pedido contra
entrega): se llama con ``with_user`` y datos de la petición (el contexto por RPC es JSON: nunca trae objetos)."""
from odoo import Command
from odoo.addons.website_dcasa.models import transportista as modelo
from odoo.addons.website_dcasa.tests import test_contra_entrega as base
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestRpcDinero(base.ContraEntregaComun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar()
        cls.caja = new_test_user(cls.env, login='rpc_caja', name='Caja RPC',
                                 groups='base.group_user,dcasa_base.group_caja,stock.group_stock_user')
        cls.Mov = cls.env['dcasa.efectivo.movimiento']
        cls.propio = cls.env['dcasa.transportista'].create({'name': 'Repartidor RPC', 'tipo': 'propio'})
        cls.otro = cls.env['dcasa.transportista'].create({'name': 'Repartidor RPC 2', 'tipo': 'propio'})

    def entrega_con_efectivo(self, monto=100.0):
        orden = self.pedido_confirmado()
        entrega = self.salida(orden)
        entrega.dcasa_transportista_id = self.propio
        movimiento = self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', monto)
        return orden, entrega, movimiento

    def usuarios(self):
        return (self.caja, self.equipo, self.portal)

    # --- El libro del efectivo --------------------------------------------------------------------------------

    def test_el_libro_del_efectivo_no_se_crea_ni_se_edita_ni_se_borra_por_rpc(self):
        _orden, entrega, movimiento = self.entrega_con_efectivo()
        trampas = {modelo.PERMITE_ESCRIBIR: True, 'website_dcasa_efectivo_escribir': 'ESCRIBIR'}
        for usuario in self.usuarios():
            registro = movimiento.with_user(usuario).with_context(**trampas)
            with self.subTest(usuario=usuario.login):
                with self.assertRaises(UserError):
                    self.Mov.with_user(usuario).with_context(**trampas).create({
                        'picking_id': entrega.id, 'transportista_id': self.propio.id, 'tipo': 'cobrado',
                        'monto': 5000.0, 'registro_id': usuario.id})
                with self.assertRaises(UserError):
                    registro.write({'monto': 0.01})
                with self.assertRaises(UserError):
                    registro.unlink()
        self.assertEqual(movimiento.sudo().monto, 100.0)
        self.assertEqual(entrega.dcasa_efectivo_cobrado, 100.0)

    def test_el_libro_del_efectivo_no_se_toca_por_las_relaciones_de_la_entrega_ni_del_transportista(self):
        orden, entrega, movimiento = self.entrega_con_efectivo()
        otra = self.salida(self.pedido_confirmado())
        otra.dcasa_transportista_id = self.otro
        comandos = (
            lambda: entrega.with_user(self.caja).write({'dcasa_efectivo_ids': [Command.create({
                'transportista_id': self.propio.id, 'tipo': 'cobrado', 'monto': 5000.0})]}),
            lambda: entrega.with_user(self.caja).write({'dcasa_efectivo_ids': [Command.update(movimiento.id, {
                'monto': 0.01})]}),
            lambda: entrega.with_user(self.caja).write({'dcasa_efectivo_ids': [Command.delete(movimiento.id)]}),
            lambda: entrega.with_user(self.caja).write({'dcasa_efectivo_ids': [Command.unlink(movimiento.id)]}),
            lambda: entrega.with_user(self.caja).write({'dcasa_efectivo_ids': [Command.clear()]}),
            lambda: otra.with_user(self.caja).write({'dcasa_efectivo_ids': [Command.link(movimiento.id)]}),
            lambda: self.otro.with_user(self.caja).write({'movimiento_ids': [Command.link(movimiento.id)]}),
            lambda: self.propio.with_user(self.caja).write({'movimiento_ids': [Command.delete(movimiento.id)]}),
            lambda: self.propio.with_user(self.caja).write({'movimiento_ids': [Command.create({
                'picking_id': entrega.id, 'tipo': 'cobrado', 'monto': 5000.0})]}),
        )
        for numero, orden_de_trabajo in enumerate(comandos):
            with self.subTest(comando=numero):
                with self.assertRaises(UserError), self.env.cr.savepoint():
                    orden_de_trabajo()
        self.assertEqual((movimiento.sudo().monto, movimiento.sudo().picking_id, movimiento.sudo().transportista_id),
                         (100.0, entrega, self.propio))
        self.assertEqual(entrega.dcasa_efectivo_cobrado, 100.0)
        self.assertEqual(otra.dcasa_efectivo_cobrado, 0.0)

    def test_corregir_un_movimiento_exige_caja_y_no_cambia_el_monto(self):
        _orden, entrega, movimiento = self.entrega_con_efectivo()
        for usuario in (self.equipo, self.portal):
            with self.subTest(usuario=usuario.login), self.assertRaises(AccessError):
                movimiento.with_user(usuario).action_corregir('quiero quitar el cobro')
        self.assertEqual(entrega.dcasa_efectivo_cobrado, 100.0)
        with self.assertRaises(UserError):
            movimiento.with_user(self.caja).action_corregir('')       # sin motivo no se corrige
        movimiento.with_user(self.caja).action_corregir('se anotó mal')
        self.assertEqual(entrega.dcasa_efectivo_cobrado, 0.0)
        contrario = self.Mov.sudo().search([('reversa_id', '=', movimiento.id)])
        self.assertEqual(contrario.monto, -100.0, 'el asiento contrario sale del original, no de lo que mande el '
            'navegador')
        with self.assertRaises(UserError):
            movimiento.with_user(self.caja).action_corregir('otra vez')
        with self.assertRaises(UserError):
            contrario.with_user(self.caja).action_corregir('corregir la corrección')

    def test_el_asistente_de_registrar_efectivo_exige_caja_y_valida_el_monto(self):
        orden = self.pedido_confirmado()
        entrega = self.salida(orden)
        entrega.dcasa_transportista_id = self.propio
        Asistente = self.env['dcasa.efectivo.registrar']
        for usuario in (self.equipo, self.portal):
            with self.subTest(usuario=usuario.login), self.assertRaises(AccessError):
                Asistente.with_user(usuario).create({'picking_id': entrega.id, 'monto': 10.0})
            with self.subTest(boton=usuario.login), self.assertRaises(AccessError):
                entrega.with_user(usuario).action_dcasa_registrar_efectivo()
        # Una persona que la ACL del asistente deja pasar pero que no es de Caja tampoco registra (se prueba el
        # servidor).
        for monto in (-5.0, 0.0):
            with self.subTest(monto=monto), self.assertRaises(UserError):
                Asistente.with_user(self.caja).create({'picking_id': entrega.id, 'monto': monto}).action_registrar()
        self.assertEqual(entrega.dcasa_efectivo_cobrado, 0.0)
        asistente = Asistente.with_user(self.caja).create({'picking_id': entrega.id, 'monto': 50.0})
        asistente.action_registrar()
        self.assertEqual(entrega.dcasa_efectivo_cobrado, 50.0)
        with self.assertRaises(UserError):
            asistente.action_registrar()
        self.assertEqual(entrega.dcasa_efectivo_cobrado, 50.0, 'el doble clic no cobra dos veces')

    # --- Transportistas ---------------------------------------------------------------------------------------

    def test_el_transportista_lo_escribe_solo_caja_y_su_secreto_nunca_por_rpc(self):
        Transportista = self.env['dcasa.transportista']
        for usuario in (self.equipo, self.portal):
            with self.subTest(usuario=usuario.login):
                with self.assertRaises(AccessError):
                    Transportista.with_user(usuario).create({'name': 'Intruso'})
                with self.assertRaises(AccessError):
                    self.propio.with_user(usuario).write({'name': 'Cambiado', 'active': False})
                with self.assertRaises(AccessError):
                    self.propio.with_user(usuario).action_nuevo_enlace()
        secreto = self.propio.sudo().token
        trampas = {modelo.PERMITE_SECRETO: True}
        with self.assertRaises(UserError):
            self.propio.with_user(self.caja).with_context(**trampas).write({'token': 'c' * 32})
        nuevo = Transportista.with_user(self.caja).with_context(**trampas).create({'name': 'Con secreto',
            'token': 'd' * 32})
        self.assertNotEqual(nuevo.sudo().token, 'd' * 32)
        self.assertEqual(self.propio.sudo().token, secreto)

    # --- El pedido y la entrega ------------------------------------------------------------------------------

    def test_confirmar_y_no_se_entrego_exigen_una_persona_del_equipo_y_no_cambian_nada_a_otros(self):
        orden = self.pedido_confirmado()
        self.assertTrue(orden.dcasa_contra_entrega_por_confirmar)
        for usuario in (self.portal,):
            for boton in ('action_dcasa_confirmar_contra_entrega', 'action_dcasa_no_se_entrego'):
                with self.subTest(usuario=usuario.login, boton=boton), self.assertRaises(AccessError), \
                        self.env.cr.savepoint():
                    getattr(orden.with_user(usuario), boton)()
        self.assertEqual((orden.state, orden.dcasa_contra_entrega_por_confirmar), ('sale', True))

    def test_las_marcas_del_pago_contra_entrega_no_se_escriben_por_rpc(self):
        orden = self.pedido()
        for usuario in (self.equipo, self.caja):
            with self.subTest(usuario=usuario.login):
                with self.assertRaises(UserError):
                    orden.with_user(usuario).write({'dcasa_contra_entrega_por_confirmar': False})
                with self.assertRaises(UserError):
                    orden.with_user(usuario).write({'dcasa_contra_entrega': True})
        nuevo = self.env['sale.order'].with_user(self.equipo).create({
            'partner_id': self.cliente.id, 'dcasa_contra_entrega': True, 'dcasa_contra_entrega_por_confirmar': False})
        self.assertFalse(nuevo.dcasa_contra_entrega)

    def test_action_confirm_de_un_pedido_ajeno_se_niega_antes_de_tocar_nada(self):
        orden = self.pedido()
        tx = self.transaccion(orden)
        tx._set_pending()
        orden.carrier_id = self.retiro          # el pedido ya no cumple: un action_confirm cancelaría la transacción
        for usuario in (self.portal,):
            with self.subTest(usuario=usuario.login), self.assertRaises(AccessError), self.env.cr.savepoint():
                orden.with_user(usuario).action_confirm()
            self.assertEqual((tx.state, orden.dcasa_contra_entrega), ('pending', True),
                             'la negativa llegó antes de cancelar la transacción o quitar las marcas')

    def test_la_transaccion_de_pago_no_la_crea_quien_no_cobra_ni_con_otro_monto(self):
        orden = self.pedido()
        valores = {
            'provider_id': self.proveedor.id, 'payment_method_id': self.proveedor.payment_method_ids[:1].id,
            'reference': f'RPC-{orden.id}', 'amount': orden.amount_total, 'currency_id': orden.currency_id.id,
            'partner_id': orden.partner_invoice_id.id, 'operation': 'online_direct',
            'sale_order_ids': [Command.set(orden.ids)], 'state': 'done'}
        for usuario in (self.equipo, self.portal):
            with self.subTest(usuario=usuario.login), self.assertRaises(AccessError):
                self.env['payment.transaction'].with_user(usuario).create(dict(valores, reference=f'RPC-{usuario.id}'))

    def test_la_salida_no_se_valida_sin_confirmar_ni_por_quien_no_tiene_permiso_de_inventario(self):
        orden = self.pedido_confirmado()
        entrega = self.salida(orden)
        for usuario in (self.portal,):
            with self.subTest(usuario=usuario.login), self.assertRaises(AccessError):
                entrega.with_user(usuario).button_validate()
        with self.assertRaises(UserError):
            entrega.with_user(self.caja).button_validate()       # contra entrega sin confirmar: no sale
        self.assertNotEqual(entrega.state, 'done')
