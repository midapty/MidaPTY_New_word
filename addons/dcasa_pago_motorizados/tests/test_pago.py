"""El pago flexible a los motorizados. Los montos de aquí son DE PRUEBA (los de ``dcasa_envio_zonas``): 5.5 y 1."""
from datetime import date, datetime
from unittest.mock import patch

from psycopg2.errors import SerializationFailure

from odoo.addons.dcasa_envio_zonas.tests.test_zonas_y_abono import PropuestaDatos
from odoo.addons.dcasa_envios.models.por_pagar import DcasaEnvioPorPagar
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, TransactionCase, new_test_user, tagged

from ..models.corte import MotorizadoCorte
from ..models.libro import inicio_del_dia

SABADO = date(2026, 12, 26)


@tagged('post_install', '-at_install')
class TestPagoMotorizados(PropuestaDatos, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.conta = new_test_user(cls.env, login='conta_motorizados',
                                  groups='base.group_user,account.group_account_user')
        cls.ajustes = cls.env['dcasa.chofer.ajustes'].search([], order='id', limit=1)
        cls.startClassPatcher(patch.object(MotorizadoCorte, '_hoy', lambda self: SABADO))

    def paquete(self, cuando, estado='entregada', chofer=None):
        """Un paquete del motorizado con su renglón fechado ``cuando`` (UTC)."""
        chofer = chofer or self.chofer
        orden = self.web('Panamá', metodo=self.domicilio)
        self.pagar_con_tilopay(orden, orden.amount_total)
        viaje = self.env['dcasa.chofer.entrega']._crear_de(self.salida(orden))
        viaje._tomar(chofer)
        viaje._marcar(chofer, estado, nota='De prueba')
        self.fechar(self.libro(viaje), cuando)
        return viaje

    def libro(self, viaje):
        return self.env['dcasa.envio.motorizado'].search([('entrega_id', '=', viaje.id)], order='id')

    def fechar(self, renglones, cuando):
        renglones.flush_recordset()
        self.env.cr.execute('UPDATE dcasa_envio_motorizado SET create_date = %s WHERE id IN %s',
                            [cuando, tuple(renglones.ids)])
        renglones.invalidate_recordset()

    def fila(self, chofer=None, usuario=None):
        self.env.flush_all()
        self.env.invalidate_all()
        return self.env['dcasa.motorizado.corte'].with_user(usuario or self.conta).search(
            [('chofer_id', '=', (chofer or self.chofer).id)])

    def ventana(self, usuario=None):
        accion = self.fila(usuario=usuario).action_pagar()
        return self.env[accion['res_model']].with_user(usuario or self.conta).browse(accion['res_id'])

    def frecuencia(self, cada, chofer=None, usuario=None, **valores):
        contexto = {'default_chofer_id': chofer.id} if chofer else {}
        return self.env['dcasa.motorizado.frecuencia'].with_user(usuario or self.conta).with_context(**contexto).create(
            {'cada': cada, **valores}).action_guardar()

    def test_cada_frecuencia_parte_la_cuenta_en_su_corte(self):
        self.paquete(datetime(2026, 11, 28, 15))
        self.paquete(datetime(2026, 12, 10, 15), 'no_estuvo')
        self.paquete(datetime(2026, 12, 18, 15))
        self.paquete(datetime(2026, 12, 26, 15))
        self.assertEqual(self.ajustes.motorizado_pago_cada, 'semana', 'de fábrica, como la tienda de referencia')
        for cada, corte, monto, despues in (('dia', SABADO, 17.5, 0), ('semana', date(2026, 12, 20), 12, 5.5),
                                            ('quincena', date(2026, 12, 15), 6.5, 11),
                                            ('mes', date(2026, 11, 30), 5.5, 12)):
            with self.subTest(cada=cada):
                self.frecuencia(cada)
                fila = self.fila()
                self.assertEqual((fila.corte, fila.monto, fila.monto_despues), (corte, monto, despues))
        self.frecuencia('semana', cierra='5')
        fila = self.fila()
        self.assertEqual((fila.corte, fila.monto, fila.entregados, fila.intentos), (SABADO, 17.5, 3, 1))

    def test_el_dia_es_el_de_panama(self):
        self.assertEqual(inicio_del_dia(date(2026, 12, 21)), datetime(2026, 12, 21, 5))
        self.paquete(datetime(2026, 12, 21, 4, 59))
        self.paquete(datetime(2026, 12, 21, 5, 0))
        self.assertEqual((self.fila().monto, self.fila().monto_despues), (5.5, 5.5))

    def test_uno_puede_ir_distinto_y_volver_a_lo_de_todos(self):
        self.paquete(datetime(2026, 12, 26, 15))
        self.frecuencia('dia', self.chofer, como_a_todos=False)
        self.assertEqual((self.fila().cada, self.fila().monto), ('dia', 5.5))
        self.assertEqual(self.ajustes.motorizado_pago_cada, 'semana')
        self.frecuencia('dia', self.chofer, como_a_todos=True)
        self.assertEqual((self.fila().cada, self.fila().monto), ('semana', 0))

    def test_pagar_el_corte_deja_comprobante_y_no_paga_dos_veces(self):
        viejo = self.paquete(datetime(2026, 12, 18, 15))
        nuevo = self.paquete(datetime(2026, 12, 26, 15))
        ventana, otra = self.ventana(), self.ventana()
        self.assertEqual((ventana.hasta, ventana.monto), ('corte', 5.5))
        ventana.nota = 'Transferencia de prueba'
        ventana.action_pagar()
        pago = self.libro(viejo).pago_id
        self.assertEqual((pago.monto, pago.entregados, pago.intentos, pago.corte, pago.pagado_por, pago.nota),
                         (5.5, 1, 0, date(2026, 12, 20), self.conta, 'Transferencia de prueba'))
        self.assertEqual(pago.libro_ids, self.libro(viejo))
        self.assertFalse(self.libro(nuevo).pagado_el)
        for hasta in ('corte', 'todo'):
            otra.hasta = hasta
            with self.assertRaisesRegex(UserError, 'La cuenta cambió'):
                otra.action_pagar()
        self.assertFalse(self.libro(nuevo).pagado_el, 'si algo cambió no se marca nada')

    def test_cambiar_la_frecuencia_no_toca_lo_pagado(self):
        self.paquete(datetime(2026, 12, 18, 15))
        self.ventana().action_pagar()
        for cada in ('dia', 'quincena', 'mes', 'semana'):
            self.frecuencia(cada)
            self.assertFalse(self.fila())
        self.assertEqual(self.env['dcasa.motorizado.pago'].search([('chofer_id', '=', self.chofer.id)]).monto, 5.5)

    def test_pagar_todo_sin_esperar_el_corte(self):
        self.paquete(datetime(2026, 12, 26, 15))
        ventana = self.ventana()
        self.assertEqual((ventana.hasta, ventana.monto), ('todo', 5.5))
        ventana.action_pagar()
        self.assertFalse(self.fila())
        self.assertFalse(self.env['dcasa.motorizado.pago'].search([('chofer_id', '=', self.chofer.id)]).corte)

    def test_lo_que_se_entrega_con_la_ventana_abierta_queda_para_despues(self):
        self.frecuencia('dia')
        self.paquete(datetime(2026, 12, 26, 15))
        ventana = self.ventana()
        tarde = self.paquete(datetime(2026, 12, 26, 16))
        ventana.action_pagar()
        self.assertFalse(self.libro(tarde).pagado_el)
        self.assertEqual(self.fila().monto, 5.5)

    def test_deshacer_con_la_ventana_abierta_no_paga(self):
        viaje = self.paquete(datetime(2026, 12, 18, 15))
        ventana = self.ventana()
        viaje._deshacer_entregado('en_camino', 'Se marcó por error')
        with self.assertRaisesRegex(UserError, 'La cuenta cambió'):
            ventana.action_pagar()
        self.assertEqual(self.fila().monto, 0, 'lo deshecho se descuenta aunque el corte ya pasó')

    def test_lo_pagado_y_deshecho_se_descuenta_del_proximo(self):
        viaje = self.paquete(datetime(2026, 12, 18, 15))
        self.ventana().action_pagar()
        viaje._deshacer_entregado('en_camino', 'Se marcó por error')
        self.assertEqual(self.fila().monto, -5.5)
        with self.assertRaisesRegex(UserError, 'No hay nada que pagarle'):
            self.fila().action_pagar()
        self.paquete(datetime(2026, 12, 19, 15))
        self.paquete(datetime(2026, 12, 19, 16))
        self.assertEqual(self.fila().monto, 5.5)
        self.ventana().action_pagar()
        self.assertFalse(self.fila())

    def test_lo_que_va_por_envios_por_pagar_no_se_cuenta_aqui(self):
        aparte = self.paquete(datetime(2026, 12, 18, 15))
        self.paquete(datetime(2026, 12, 18, 16))
        self.env['dcasa.envio.por.pagar'].sudo().create({
            'name': 'De prueba', 'orden_id': aparte.order_id.id, 'entrega_id': aparte.picking_id.id,
            'company_id': aparte.company_id.id, 'monto': 4})
        fila = self.fila()
        self.assertEqual((fila.monto, fila.por_otro_lado), (5.5, 1))
        self.ventana().action_pagar()
        self.assertFalse(self.libro(aparte).pagado_el)

    def test_quien_puede(self):
        self.paquete(datetime(2026, 12, 18, 15))
        with self.assertRaises(AccessError):
            self.fila(usuario=self.equipo)
        with self.assertRaises(AccessError):
            self.frecuencia('dia', usuario=self.equipo)
        ventana = self.ventana()
        with self.assertRaises(AccessError):
            ventana.with_user(self.equipo).action_pagar()
        with patch.object(type(self.env['res.users']), '_brian_es_agente', lambda s: True):
            for accion in (ventana.action_pagar, self.fila().action_pagar, lambda: self.frecuencia('dia'),
                           self.env['dcasa.envio.motorizado'].with_user(self.conta).search([]).action_marcar_pagado):
                with self.assertRaises(AccessError):
                    accion()
        self.ventana(self.gerencia).with_user(self.gerencia).action_pagar()
        pago = self.env['dcasa.motorizado.pago'].search([('chofer_id', '=', self.chofer.id)])
        for accion in (lambda: pago.write({'monto': 9}), pago.unlink, pago.copy):
            with self.assertRaises(UserError):
                accion()

    def test_no_se_pueden_colar_paquetes_de_otro(self):
        otro = self.env['dcasa.chofer'].create({'name': 'Otro Zeta', 'celular': '+507 6000-8888'})
        self.paquete(datetime(2026, 12, 18, 15))
        ajeno = self.paquete(datetime(2026, 12, 18, 15), chofer=otro)
        ventana = self.ventana()
        ventana.corte_ids += self.libro(ajeno)
        with self.assertRaisesRegex(UserError, 'La cuenta cambió'):
            ventana.action_pagar()

    def test_marcar_desde_el_detalle_tambien_da_comprobante(self):
        viaje = self.paquete(datetime(2026, 12, 18, 15))
        self.libro(viaje).with_user(self.conta).action_marcar_pagado()
        self.assertEqual(self.libro(viaje).pago_id.monto, 5.5)

    def test_el_motorizado_ve_lo_suyo(self):
        viaje = self.paquete(datetime(2026, 12, 18, 15))
        deshecho = self.paquete(datetime(2026, 12, 18, 15))
        deshecho._deshacer_entregado('en_camino', 'Se marcó por error')
        cuenta = self.chofer._mi_cuenta()
        self.assertEqual([f['numero'] for f in cuenta['debe']], [viaje.name])
        self.assertRegex(cuenta['debe_txt'], r'5[.,]50')
        self.assertTrue(cuenta['saldo_frase'].startswith('La tienda te debe'))
        self.assertIn('domingo', cuenta['cuando_pagan'])
        self.frecuencia('quincena')
        self.ventana().action_pagar()
        cuenta = self.chofer._mi_cuenta()
        self.assertEqual(cuenta['debe'], [])
        self.assertEqual(len(cuenta['pagos']), 1)
        self.assertTrue(cuenta['saldo_frase'].startswith('Estás al día'))
        self.assertIn('el 15', cuenta['cuando_pagan'])

    def test_en_el_detalle_no_se_deja_fuera_un_descuento(self):
        pagado = self.paquete(datetime(2026, 12, 18, 15))
        self.ventana().action_pagar()
        pagado._deshacer_entregado('en_camino', 'Se marcó por error')
        nuevo = self.paquete(datetime(2026, 12, 19, 15))
        with self.assertRaisesRegex(UserError, 'Falta descontarle'):
            self.libro(nuevo).with_user(self.conta).action_marcar_pagado()
        deshecho = self.paquete(datetime(2026, 12, 19, 15))
        deshecho._deshacer_entregado('en_camino', 'Se marcó por error')
        with self.assertRaisesRegex(UserError, 'Falta descontarle'):
            self.libro(deshecho)[0].with_user(self.conta).action_marcar_pagado()

    def por_otro_lado(self, viaje):
        return self.env['dcasa.envio.por.pagar'].sudo().create({
            'name': 'De prueba', 'orden_id': viaje.order_id.id, 'entrega_id': viaje.picking_id.id,
            'company_id': viaje.company_id.id, 'monto': 4})

    def test_en_el_detalle_no_se_paga_lo_que_va_por_otro_lado(self):
        viaje = self.paquete(datetime(2026, 12, 18, 15))
        self.por_otro_lado(viaje)
        with self.assertRaisesRegex(UserError, 'no por aquí'):
            self.libro(viaje).with_user(self.conta).action_marcar_pagado()

    def test_lo_pagado_deshecho_y_vuelto_a_entregar_se_paga_por_el_otro_lado(self):
        viaje = self.paquete(datetime(2026, 12, 18, 15))
        self.ventana().action_pagar()
        envio = self.por_otro_lado(viaje)
        with self.assertRaisesRegex(UserError, 'ya se le pagó al motorizado'):
            envio.with_user(self.conta)._pagar()
        viaje._deshacer_entregado('en_camino', 'Se marcó por error')
        viaje._marcar(self.chofer, 'entregada')
        self.assertEqual(self.fila().monto, -5.5)
        with patch.object(DcasaEnvioPorPagar, '_pagar', lambda s, chofer=None: 'pagado'):
            self.assertEqual(envio.with_user(self.conta)._pagar(), 'pagado')

    def test_si_choca_con_un_pago_el_deshacer_se_repite(self):
        viaje = self.paquete(datetime(2026, 12, 18, 15))
        with patch.object(type(viaje), '_dcasa_anotar_motorizado', side_effect=SerializationFailure), \
                self.assertRaises(SerializationFailure):
            viaje._deshacer_entregado('en_camino', 'Se marcó por error')

    def test_contabilidad_busca_por_nombre(self):
        self.paquete(datetime(2026, 12, 18, 15))
        self.env.flush_all()
        dominio = [('chofer_nombre', 'ilike', 'motorizado zeta')]
        self.assertTrue(self.env['dcasa.motorizado.corte'].with_user(self.conta).search(dominio))
        self.assertTrue(self.env['dcasa.envio.motorizado'].with_user(self.conta).search(dominio))
        self.ventana().action_pagar()
        self.assertTrue(self.env['dcasa.motorizado.pago'].with_user(self.conta).search(dominio))

    def test_el_conteo_no_cambia_al_escoger_todo(self):
        self.paquete(datetime(2026, 12, 18, 15))
        self.paquete(datetime(2026, 12, 26, 15))._deshacer_entregado('en_camino', 'Se marcó por error')
        with Form(self.ventana()) as ventana:
            ventana.hasta = 'todo'
            self.assertEqual((ventana.entregados, ventana.monto), (1, 5.5))

    def test_un_agente_no_cambia_la_frecuencia_escribiendo_la_ficha(self):
        with patch.object(type(self.env['res.users']), '_brian_es_agente', lambda s: True):
            for ficha in (self.ajustes, self.chofer):
                with self.assertRaises(AccessError):
                    ficha.with_user(self.gerencia).write({'motorizado_pago_cada': 'dia'})

    def test_no_se_paga_un_paquete_que_el_cliente_no_ha_pagado(self):
        debe, pagado = self.paquete(datetime(2026, 12, 18, 15)), self.paquete(datetime(2026, 12, 18, 15))
        visita = self.paquete(datetime(2026, 12, 18, 15), 'no_estuvo')
        faltan = {debe.order_id: 20.0, visita.order_id: 20.0}
        with patch.object(type(debe.order_id), '_dcasa_falta_del_cliente', lambda s: faltan.get(s, 0.0)):
            fila = self.fila()
            self.assertEqual((fila.monto, fila.entregados, fila.intentos, fila.en_espera, fila.por_otro_lado),
                             (6.5, 1, 1, 1, 0), 'la visita sin entregar sí se paga')
            self.ventana().action_pagar()
            self.assertTrue(self.libro(pagado).pagado_el and self.libro(visita).pagado_el)
            self.assertFalse(self.libro(debe).pagado_el)
            with self.assertRaisesRegex(UserError, 'todavía no ha pagado'):
                self.libro(debe).with_user(self.conta).action_marcar_pagado()
        self.assertEqual((self.fila().monto, self.fila().en_espera), (5.5, 0), 'al pagar el cliente, entra')
        self.ventana().action_pagar()
        self.assertTrue(self.libro(debe).pagado_el)

    def test_el_efectivo_no_se_cruza_con_los_paquetes(self):
        viaje = self.paquete(datetime(2026, 12, 19, 2))
        self.assertEqual(self.chofer._mi_cuenta()['debe'][0]['fecha'], '18/12/2026', 'el día es el de Panamá')
        pendiente = {'envios': [], 'bloqueados': [], 'esperando': [], 'avisos': [],
                     'efectivo': [{'salida': viaje.picking_id, 'orden': viaje.order_id, 'monto': 95}]}
        with patch.object(type(self.chofer), '_cuenta_pendiente', lambda s: pendiente):
            frase = self.chofer._mi_cuenta()['saldo_frase']
        self.assertIn('95', frase)
        self.assertRegex(frase, r'5[.,]50 por tus paquetes')
        self.ventana().action_pagar()
        viaje._deshacer_entregado('en_camino', 'Se marcó por error')
        cuenta = self.chofer._mi_cuenta()
        self.assertIn('de tu próximo pago', cuenta['saldo_frase'])
        self.assertNotIn('-', cuenta['debe'][0]['monto'])

    def test_el_aviso_sale_en_el_corte_y_se_quita_al_pagar(self):
        def avisos():
            return self.env['mail.activity'].sudo().search([
                ('activity_type_id', '=', self.env.ref('dcasa_pago_motorizados.actividad_pagar_motorizados').id),
                ('user_id', '=', self.conta.id)])
        self.paquete(datetime(2026, 12, 26, 15))
        self.env['dcasa.chofer']._cron_alertas()
        self.assertFalse(avisos(), 'todavía no cierra')
        self.frecuencia('dia')
        self.env.invalidate_all()
        self.env['dcasa.chofer']._cron_alertas()
        self.env['dcasa.chofer']._cron_alertas()
        self.assertEqual(len(avisos()), 1)
        self.assertIn(self.chofer.name, avisos().note)
        self.ventana().action_pagar()
        self.env['dcasa.chofer']._cron_alertas()
        self.assertFalse(avisos())
