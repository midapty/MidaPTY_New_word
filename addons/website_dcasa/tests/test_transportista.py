"""Transportistas y libro del efectivo (models/transportista.py): permisos por rol, libro que no se edita ni se
borra, totales y puntos de extensión para las empresas con API."""
from unittest.mock import patch

from psycopg2 import IntegrityError

from odoo import fields
from odoo.addons.website_dcasa.models import transportista as modelo
from odoo.addons.website_dcasa.tests import test_contra_entrega as base
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools.misc import mute_logger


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

    # --- Revisión adversarial: M3 («No se entregó» con efectivo en el libro) -------------------------------------

    def test_no_se_entrego_con_efectivo_anotado_pide_corregirlo_primero(self):
        entrega = self.entrega()
        orden = entrega.sale_id
        cobro = self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 50.0)
        with self.assertRaises(UserError) as error:
            orden.with_user(self.equipo).action_dcasa_no_se_entrego()
        self.assertIn('efectivo', str(error.exception))
        self.assertEqual(orden.state, 'sale', 'no se anuló con efectivo en manos del repartidor')
        cobro.with_user(self.caja).action_corregir('Se anotó por error')
        orden.with_user(self.equipo).action_dcasa_no_se_entrego()     # neto en cero: ya se puede
        self.assertEqual(orden.state, 'cancel')

    def test_en_una_entrega_anulada_con_saldo_se_anota_lo_entregado_y_se_corrige(self):
        entrega = self.entrega()
        cobro = self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 50.0)
        entrega.sale_id._action_cancel()          # se anuló por otro camino, con efectivo en el libro
        self.assertEqual(entrega.state, 'cancel')
        with self.assertRaises(UserError):
            self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 10.0)   # cobrar de una anulada no
        self.Mov.with_user(self.caja)._registrar(entrega, 'entregado', 50.0, 'lo devolvió a la empresa')
        self.assertEqual(entrega.dcasa_efectivo_pendiente, 0.0)
        with self.assertRaises(UserError):
            self.Mov.with_user(self.caja)._registrar(entrega, 'entregado', 1.0)  # más de lo cobrado
        otra = self.entrega()
        otro_cobro = self.Mov.with_user(self.caja)._registrar(otra, 'cobrado', 20.0)
        otra.sale_id._action_cancel()
        otro_cobro.with_user(self.caja).action_corregir('Se anotó por error')
        self.assertEqual(otra.dcasa_efectivo_cobrado, 0.0)
        self.assertTrue(cobro.exists())

    # --- Revisión adversarial: M4 (el libro del efectivo) ---------------------------------------------------------

    def test_un_cobro_de_mas_pide_motivo(self):
        entrega = self.entrega()      # debía cobrar 219
        with self.assertRaises(UserError) as error:
            self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 1000.0)
        self.assertIn('nota', str(error.exception))
        self.assertFalse(entrega.dcasa_efectivo_ids)
        self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 219.0)
        with self.assertRaises(UserError):
            self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 0.01)    # ya está todo cobrado
        self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 5.0, 'el cliente dio propina')
        self.assertEqual(entrega.dcasa_efectivo_cobrado, 224.0)

    def test_no_se_registra_infinito_ni_nan(self):
        entrega = self.entrega()
        for monto in (float('inf'), float('nan')):
            with self.assertRaises(UserError):
                self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', monto, 'motivo')

    def test_el_doble_clic_del_asistente_no_crea_dos_movimientos(self):
        entrega = self.entrega()
        asistente = self.env['dcasa.efectivo.registrar'].with_user(self.caja).create({
            'picking_id': entrega.id, 'tipo': 'cobrado', 'monto': 100.0})
        asistente.action_registrar()
        with self.assertRaises(UserError):
            asistente.action_registrar()
        self.assertEqual(len(entrega.dcasa_efectivo_ids), 1)
        self.assertEqual(entrega.dcasa_efectivo_cobrado, 100.0)

    def test_registrar_y_corregir_toman_la_fila_de_la_entrega(self):
        entrega = self.entrega()
        llamadas = []
        original = modelo._tomar_filas

        def espiar(registros):
            llamadas.append(registros._name)
            return original(registros)

        with patch.object(modelo, '_tomar_filas', espiar):
            cobro = self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 10.0)
            cobro.with_user(self.caja).action_corregir('error')
        self.assertEqual(llamadas, ['stock.picking', 'stock.picking'])

    def test_un_movimiento_no_tiene_dos_asientos_contrarios_ni_siquiera_por_la_base(self):
        entrega = self.entrega()
        cobro = self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 10.0)
        contexto = self.Mov.sudo().with_context(**{modelo.PERMITE_ESCRIBIR: modelo.ESCRIBIR})
        datos = {'picking_id': entrega.id, 'transportista_id': self.propio.id, 'tipo': 'cobrado', 'monto': -10.0,
                 'reversa_id': cobro.id, 'registro_id': self.env.user.id}
        contexto.create(datos)
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'), self.env.cr.savepoint():
            contexto.create(datos)

    def pagar_parte(self, orden, monto):
        factura = orden.invoice_ids.filtered(lambda f: f.state == 'posted')
        if not factura:
            factura = orden._create_invoices()
            factura.action_post()
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids).create({
                'payment_date': fields.Date.context_today(self), 'amount': monto})._create_payments()

    def test_debia_cobrar_resta_lo_ya_cobrado_por_factura_pero_no_cuenta_dos_veces_el_efectivo(self):
        entrega = self.entrega()
        orden = entrega.sale_id
        self.pagar_parte(orden, 100.0)            # 100 ya cobrados por otra vía: la entrega cobra 119
        self.assertEqual(orden.dcasa_cobrar_al_entregar, 119.0)
        self.assertEqual(entrega.dcasa_efectivo_debia, 119.0, 'la misma cuenta que «Cobrar al entregar»')
        self.assertEqual(self.propio.debia, 119.0)
        self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 119.0)
        self.pagar_parte(orden, 119.0)            # Caja registra el cobro del efectivo en la factura
        self.assertEqual(entrega.dcasa_efectivo_debia, 119.0, 'el efectivo del libro no se resta dos veces')
        self.assertEqual(entrega.dcasa_efectivo_diferencia, 0.0)

    # --- Revisión adversarial: B1 (v) y B2 ------------------------------------------------------------------------

    def test_el_secreto_no_se_escribe_por_rpc_ni_al_crear(self):
        viejo = self.propio.sudo().token
        for usuario in (self.caja, self.env.user):
            with self.assertRaises(UserError):
                self.propio.with_user(usuario).write({'token': 'a' * 32})
        self.assertEqual(self.propio.sudo().token, viejo)
        nuevo = self.env['dcasa.transportista'].create({'name': 'Con secreto a la fuerza', 'token': 'b' * 32})
        self.assertNotEqual(nuevo.sudo().token, 'b' * 32)
        self.assertGreaterEqual(len(nuevo.sudo().token), 30)
        self.propio.with_user(self.caja).action_nuevo_enlace()       # el camino del servidor sí funciona
        self.assertNotEqual(self.propio.sudo().token, viejo)

    def test_las_cifras_del_efectivo_solo_las_leen_caja_y_administradores(self):
        entrega = self.entrega()
        self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 80.0)
        campos_entrega = ['dcasa_efectivo_debia', 'dcasa_efectivo_cobrado', 'dcasa_efectivo_entregado',
                          'dcasa_efectivo_diferencia', 'dcasa_efectivo_pendiente', 'dcasa_efectivo_ids']
        campos_transportista = ['debia', 'cobrado', 'entregado', 'diferencia', 'pendiente', 'movimiento_ids']
        for campo in campos_entrega:
            with self.subTest(campo=campo):
                with self.assertRaises(AccessError):
                    entrega.with_user(self.equipo).read([campo])
                self.assertEqual(entrega.with_user(self.caja).read([campo])[0]['id'], entrega.id)
        for campo in campos_transportista:
            with self.subTest(campo=campo):
                with self.assertRaises(AccessError):
                    self.propio.with_user(self.equipo).read([campo])
                with self.assertRaises(AccessError):
                    self.env['dcasa.transportista'].with_user(self.equipo).search_read([], [campo])
        self.assertEqual(self.propio.with_user(self.caja).cobrado, 80.0)
        with self.assertRaises(AccessError):
            self.env['dcasa.transportista'].with_user(self.equipo).search([('pendiente', '>', 0)])

    def test_la_vendedora_sigue_asignando_transportista_sin_leer_el_efectivo(self):
        entrega = self.entrega()
        entrega.with_user(self.equipo).dcasa_transportista_id = self.propio    # el mismo: no hay cambio
        self.Mov.with_user(self.caja)._registrar(entrega, 'cobrado', 10.0)
        with self.assertRaises(UserError):           # el aviso de siempre, no un error de permisos
            entrega.with_user(self.equipo).dcasa_transportista_id = self.externo
        libre = self.entrega()
        libre.with_user(self.equipo).dcasa_transportista_id = self.externo
        self.assertEqual(libre.dcasa_transportista_id, self.externo)
