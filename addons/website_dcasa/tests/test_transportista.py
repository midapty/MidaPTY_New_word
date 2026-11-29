"""Transportistas y libro del efectivo (models/transportista.py): permisos por rol, libro que no se edita ni se
borra, totales y puntos de extensión para las empresas con API."""
from odoo.addons.website_dcasa.tests import test_contra_entrega as base
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestTransportista(base.ContraEntregaComun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar()
        cls.caja = new_test_user(cls.env, login='ce_caja', name='Caja',
                                 groups='base.group_user,dcasa_base.group_caja,stock.group_stock_user')
        cls.Mov = cls.env['dcasa.efectivo.movimiento']
        cls.propio = cls.env['dcasa.transportista'].create({'name': 'Repartidor Uno', 'tipo': 'propio'})
        cls.externo = cls.env['dcasa.transportista'].create({'name': 'Mensajería Dos', 'tipo': 'empresa'})

    def entrega(self, transportista=None):
        orden = self.pedido_confirmado()
        entrega = self.salida(orden)
        entrega.dcasa_transportista_id = transportista or self.propio
        return entrega

    def test_cada_transportista_tiene_su_secreto(self):
        self.assertNotEqual(self.propio.sudo().token, self.externo.sudo().token)
        self.assertGreaterEqual(len(self.propio.sudo().token), 30)
        viejo = self.propio.sudo().token
        self.propio.with_user(self.caja).action_nuevo_enlace()
        self.assertNotEqual(self.propio.sudo().token, viejo)
        with self.assertRaises(AccessError):
            self.propio.with_user(self.equipo).action_nuevo_enlace()
        with self.assertRaises(AccessError):
            self.propio.with_user(self.equipo).token  # noqa: B018 — la vendedora no lee el secreto

    def test_los_totales_de_la_entrega(self):
        entrega = self.entrega()
        self.assertEqual(entrega.dcasa_efectivo_debia, 219.0, 'debía cobrar = total de la entrega')
        self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 200.0)
        self.assertEqual(entrega.dcasa_efectivo_cobrado, 200.0)
        self.assertEqual(entrega.dcasa_efectivo_diferencia, 19.0, 'diferencia = debía - cobrado')
        self.assertEqual(entrega.dcasa_efectivo_pendiente, 200.0, 'pendiente = cobrado - entregado')
        self.Mov.with_user(self.caja)._registrar(entrega, 'entregado', 150.0)
        self.assertEqual(entrega.dcasa_efectivo_entregado, 150.0)
        self.assertEqual(entrega.dcasa_efectivo_pendiente, 50.0)
        self.assertEqual((self.propio.debia, self.propio.cobrado, self.propio.entregado, self.propio.diferencia,
                          self.propio.pendiente), (219.0, 200.0, 150.0, 19.0, 50.0))
        self.assertIn(self.propio, self.env['dcasa.transportista'].search([('pendiente', '>', 0)]))
        self.assertNotIn(self.externo, self.env['dcasa.transportista'].search([('pendiente', '>', 0)]))

    def test_no_se_entrega_a_la_empresa_mas_de_lo_cobrado(self):
        entrega = self.entrega()
        self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 100.0)
        with self.assertRaises(UserError):
            self.Mov.with_user(self.caja)._registrar(entrega, 'entregado', 100.01)

    def test_montos_malos_y_entregas_que_no_aplican(self):
        entrega = self.entrega()
        for monto in (0, -5.0, True, 'diez', None):
            with self.subTest(monto=monto), self.assertRaises(UserError):
                self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', monto)
        sin_transportista = self.salida(self.pedido_confirmado())
        with self.assertRaises(UserError):
            self.Mov.with_user(self.caja)._registrar(sin_transportista, 'cobrado', 10.0)
        normal = self.pedido()
        normal.action_confirm()
        salida = self.salida(normal)
        salida.dcasa_transportista_id = self.propio
        with self.assertRaises(UserError):
            self.Mov.with_user(self.caja)._registrar(salida, 'cobrado', 10.0)
        self.assertEqual(salida.dcasa_efectivo_debia, 0.0)

    def test_quien_no_es_de_caja_no_registra_nada(self):
        entrega = self.entrega()
        for usuario in (self.equipo, self.portal):
            with self.subTest(usuario=usuario.login), self.assertRaises(AccessError):
                self.Mov.with_user(usuario)._registrar(entrega, 'cobrado', 10.0)
            with self.assertRaises(AccessError):
                self.Mov.with_user(usuario).create({'picking_id': entrega.id, 'tipo': 'cobrado', 'monto': 10.0,
                                                    'transportista_id': self.propio.id})
        self.assertFalse(entrega.dcasa_efectivo_ids)
        with self.assertRaises(AccessError):
            entrega.with_user(self.equipo).action_dcasa_registrar_efectivo()

    def test_el_libro_no_se_edita_ni_se_borra_y_se_corrige_con_asiento_contrario(self):
        entrega = self.entrega()
        mov = self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 80.0, 'billete de 20 falso')
        for usuario in (self.caja, self.env.user):
            with self.assertRaises(UserError):
                mov.with_user(usuario).write({'monto': 1.0})
            with self.assertRaises(UserError):
                mov.with_user(usuario).unlink()
        with self.assertRaises(UserError):
            mov.sudo().write({'monto': 1.0})
        with self.assertRaises(UserError):
            mov.sudo().unlink()
        with self.assertRaises(UserError):
            mov.with_user(self.caja).action_corregir()   # sin motivo
        mov.with_user(self.caja).action_corregir('Se anotó de más')
        contrario = entrega.dcasa_efectivo_ids.filtered(lambda m: m.reversa_id)
        self.assertEqual((contrario.monto, contrario.reversa_id, contrario.motivo), (-80.0, mov, 'Se anotó de más'))
        self.assertEqual(entrega.dcasa_efectivo_cobrado, 0.0)
        with self.assertRaises(UserError):
            mov.with_user(self.caja).action_corregir('otra vez')
        with self.assertRaises(UserError):
            contrario.with_user(self.caja).action_corregir('corregir la corrección')
        with self.assertRaises(AccessError):
            mov.with_user(self.equipo).action_corregir('no soy de caja')

    def test_no_se_corrige_un_cobro_que_ya_se_entrego(self):
        entrega = self.entrega()
        cobro = self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 50.0)
        self.Mov.with_user(self.caja)._registrar(entrega, 'entregado', 50.0)
        with self.assertRaises(UserError):
            cobro.with_user(self.caja).action_corregir('error')
        self.assertEqual(entrega.dcasa_efectivo_cobrado, 50.0, 'lo fallido no deja asiento')

    def test_no_se_cambia_de_transportista_con_efectivo_anotado(self):
        entrega = self.entrega()
        self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 10.0)
        with self.assertRaises(UserError):
            entrega.dcasa_transportista_id = self.externo

    def test_registrar_efectivo_no_marca_pagado(self):
        entrega = self.entrega()
        self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 219.0)
        orden = entrega.sale_id
        self.assertFalse(orden.invoice_ids)
        self.assertEqual(orden.amount_paid, 0.0)
        self.assertEqual(orden.dcasa_cobrar_al_entregar, 219.0, 'el pago lo marca la factura pagada, no el libro')

    def test_los_ganchos_de_la_api_no_hacen_nada_hoy(self):
        entrega = self.entrega(self.externo)
        for gancho in (self.externo._api_crear_guia, self.externo._api_rastrear):
            with self.assertRaises(UserError):
                gancho(entrega)
        with self.assertRaises(UserError):
            self.externo._api_leer_liquidacion()
        self.assertEqual(self.externo.proveedor_api, 'ninguno')
        entrega.dcasa_guia = 'GUIA-PRUEBA-1'
        self.assertEqual(entrega.dcasa_guia, 'GUIA-PRUEBA-1')
