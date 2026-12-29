"""Las alertas en la campana: entrega sin cobrar, efectivo sin entregar, entregas atrasadas y falta una cuenta."""

from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from .common import AutoComun


@tagged('post_install', '-at_install')
class TestAlertas(AutoComun):
    def setUp(self):
        super().setUp()
        self.ajustes = self.env['dcasa.chofer.ajustes'].sudo().search([], limit=1)
        self.Actividad = self.env['mail.activity'].sudo()

    def alertas(self, chofer=None, tipo=None, usuario=None):
        dominio = [('user_id', '=', (usuario or self.ger).id)]
        if chofer:
            dominio += [('res_model', '=', 'dcasa.chofer'), ('res_id', '=', chofer.id)]
        if tipo:
            dominio.append(('activity_type_id', '=', self.env.ref(f'dcasa_choferes_auto.actividad_{tipo}').id))
        return self.Actividad.search(dominio)

    def atrasar(self, entrega, **campos):
        entrega.sudo().write(campos)

    def envejecer_el_efectivo(self, salida, horas):
        self.env.cr.execute(
            "UPDATE dcasa_efectivo_movimiento SET fecha = fecha - %s * interval '1 hour' WHERE picking_id = %s",
            [horas, salida.id],
        )
        self.env.invalidate_all()

    # -- entrega sin cobrar --------------------------------------------------------------------------------------

    def test_entregado_sin_cobrar_avisa_y_se_quita_al_cobrar(self):
        self.ajustes.minutos_sin_cobrar = 10
        pedido, salida = self.contra_entrega(self.luis)
        entrega = self.entrega_del(salida)
        self.entregado_sin_cobrar(salida, self.luis)
        self.assertEqual(self.env['dcasa.chofer']._cron_alertas()['sin_cobrar'], 0, 'todavía no pasan los minutos')
        self.atrasar(entrega, cerrada_el=fields.Datetime.now() - timedelta(minutes=30))
        self.env['dcasa.chofer']._cron_alertas()
        actividad = self.alertas(self.luis, 'sin_cobrar')
        self.assertEqual(len(actividad), 1)
        self.assertIn('Luis Inventado', actividad.summary)
        self.assertIn(pedido.name, actividad.note)
        self.env['dcasa.chofer']._cron_alertas()
        self.assertEqual(len(self.alertas(self.luis, 'sin_cobrar')), 1, 'repetir no duplica')
        self.Movimiento.sudo()._anotar_del_chofer(salida, self.luis)
        self.env['dcasa.chofer']._cron_alertas()
        self.assertFalse(self.alertas(self.luis, 'sin_cobrar'), 'al cobrar, la alerta se quita sola')

    def test_sin_cobrar_no_avisa_si_no_es_contra_entrega_o_esta_apagado(self):
        self.ajustes.minutos_sin_cobrar = 10
        entrega = self.disponible()
        entrega._tomar(self.luis)
        entrega._marcar(self.luis, 'entregada', 'ok')
        self.atrasar(entrega, cerrada_el=fields.Datetime.now() - timedelta(hours=2))
        self.env['dcasa.chofer']._cron_alertas()
        self.assertFalse(self.alertas(self.luis, 'sin_cobrar'), 'un pedido ya pagado no se cobra')
        pedido, salida = self.contra_entrega(self.mario)
        otra = self.entrega_del(salida)
        self.entregado_sin_cobrar(salida, self.mario)
        self.atrasar(otra, cerrada_el=fields.Datetime.now() - timedelta(hours=2))
        self.ajustes.minutos_sin_cobrar = 0
        self.env['dcasa.chofer']._cron_alertas()
        self.assertFalse(self.alertas(self.mario, 'sin_cobrar'), '0 apaga el aviso')

    # -- efectivo sin entregar --------------------------------------------------------------------------------------

    def test_efectivo_sin_entregar_avisa_y_se_quita_al_liquidar(self):
        self.ajustes.horas_sin_rendir = 12
        pedido, salida = self.contra_entrega(self.luis)
        self.Movimiento.sudo()._anotar_del_chofer(salida, self.luis)
        self.env['dcasa.chofer']._cron_alertas()
        self.assertFalse(self.alertas(self.luis, 'sin_rendir'), 'recién cobrado')
        self.envejecer_el_efectivo(salida, 13)
        self.env['dcasa.chofer']._cron_alertas()
        actividad = self.alertas(self.luis, 'sin_rendir')
        self.assertEqual(len(actividad), 1)
        self.assertIn(pedido.name, actividad.note)
        self.assertIn('sin entregar', actividad.note)
        self.entrega_del(salida)._marcar(self.luis, 'entregada', 'ok')
        self.liquidar(self.luis)
        self.env['dcasa.chofer']._cron_alertas()
        self.assertFalse(self.alertas(self.luis, 'sin_rendir'))

    # -- entregas atrasadas ------------------------------------------------------------------------------------------

    def test_entrega_atrasada_por_horas_y_por_fecha_prometida(self):
        self.ajustes.horas_atrasada = 4
        entrega = self.disponible()
        entrega._tomar(self.luis)
        self.env['dcasa.chofer']._cron_alertas()
        self.assertFalse(self.alertas(self.luis, 'atrasada'))
        self.atrasar(entrega, tomada_el=fields.Datetime.now() - timedelta(hours=5))
        self.env['dcasa.chofer']._cron_alertas()
        self.assertEqual(len(self.alertas(self.luis, 'atrasada')), 1)
        entrega._marcar(self.luis, 'entregada', 'ok')
        self.env['dcasa.chofer']._cron_alertas()
        self.assertFalse(self.alertas(self.luis, 'atrasada'), 'ya cerró el viaje')
        # Por la fecha prometida, aunque las horas estén apagadas.
        self.ajustes.horas_atrasada = 0
        otra = self.disponible(self.venta(self.cliente_envio, [(self.lampara, 1)], metodo=self.metodo_envio)[1])
        otra._tomar(self.mario)
        otra.order_id.sudo().commitment_date = fields.Datetime.now() - timedelta(days=2)
        self.env['dcasa.chofer']._cron_alertas()
        actividad = self.alertas(self.mario, 'atrasada')
        self.assertEqual(len(actividad), 1)
        self.assertIn('prometió', actividad.note)

    # -- la cuenta de envíos por pagar ------------------------------------------------------------------------------

    def test_avisa_si_falta_la_cuenta_o_el_diario(self):
        ficha = self.ajustes
        self.env['dcasa.chofer']._cron_alertas()
        self.assertFalse(
            self.Actividad.search(
                [('res_model', '=', ficha._name), ('res_id', '=', ficha.id), ('user_id', '=', self.ger.id)]
            )
        )
        self.env.company.sudo().dcasa_envio_cuenta_pasivo_id = False
        self.env['dcasa.chofer']._cron_alertas()
        actividad = self.Actividad.search(
            [('res_model', '=', ficha._name), ('res_id', '=', ficha.id), ('user_id', '=', self.ger.id)]
        )
        self.assertEqual(len(actividad), 1)
        self.assertIn('se cuenta como venta', actividad.note)
        self.env.company.sudo().dcasa_envio_cuenta_pasivo_id = self.cuenta
        self.env['dcasa.chofer']._cron_alertas()
        self.assertFalse(self.Actividad.search([('res_model', '=', ficha._name), ('res_id', '=', ficha.id)]))

    # -- a quién le llega -----------------------------------------------------------------------------------------

    def test_le_llega_a_gerencia_y_no_a_las_vendedoras(self):
        self.ajustes.horas_atrasada = 1
        entrega = self.disponible()
        entrega._tomar(self.luis)
        self.atrasar(entrega, tomada_el=fields.Datetime.now() - timedelta(hours=3))
        self.env['dcasa.chofer']._cron_alertas()
        self.assertTrue(self.alertas(self.luis, 'atrasada', usuario=self.ger))
        self.assertFalse(self.alertas(self.luis, 'atrasada', usuario=self.vend))
        self.assertFalse(self.alertas(self.luis, 'atrasada', usuario=self.zona))

    def test_un_chofer_suspendido_no_deja_alertas(self):
        self.ajustes.horas_atrasada = 1
        entrega = self.disponible()
        entrega._tomar(self.luis)
        self.atrasar(entrega, tomada_el=fields.Datetime.now() - timedelta(hours=3))
        self.env['dcasa.chofer']._cron_alertas()
        self.assertTrue(self.alertas(self.luis, 'atrasada'))
        self.luis.with_user(self.ger).action_suspender()
        self.env['dcasa.chofer']._cron_alertas()
        self.assertFalse(self.alertas(self.luis, 'atrasada'))

    def test_un_chofer_con_problemas_no_frena_a_los_demas(self):
        from unittest.mock import patch

        self.ajustes.horas_atrasada = 1
        entrega = self.disponible()
        entrega._tomar(self.mario)
        self.atrasar(entrega, tomada_el=fields.Datetime.now() - timedelta(hours=3))
        original = type(self.luis)._alerta_atrasadas

        def falla(chofer, horas):
            if chofer == self.luis:
                raise ValueError('prueba')
            return original(chofer, horas)

        with patch.object(type(self.luis), '_alerta_atrasadas', falla), \
                self.assertLogs('odoo.addons.dcasa_choferes_auto.models.alertas', 'ERROR'):
            self.env['dcasa.chofer']._cron_alertas()
        self.assertTrue(self.alertas(self.mario, 'atrasada'))

    def test_el_cron_existe_y_corre_cada_15_minutos(self):
        cron = self.env.ref('dcasa_choferes_auto.cron_alertas_choferes')
        self.assertEqual((cron.interval_number, cron.interval_type, cron.active), (15, 'minutes', True))
