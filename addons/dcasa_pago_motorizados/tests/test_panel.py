"""«Pago a los choferes»: la pantalla única. Los montos son DE PRUEBA (los de ``dcasa_envio_zonas``): 5.5 y 1."""
from datetime import date, datetime
from unittest.mock import patch

from odoo.addons.dcasa_envio_zonas.tests.test_zonas_y_abono import PropuestaDatos
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from ..models.corte import MotorizadoCorte
from ..models.panel import DcasaChoferPanel
from ..motor import periodos

SABADO = date(2026, 12, 26)


class TestPeriodos(TransactionCase):

    def test_rangos(self):
        casos = {
            ('semana', SABADO): (date(2026, 12, 21), date(2026, 12, 27)),
            ('quincena', SABADO): (date(2026, 12, 16), date(2026, 12, 31)),
            ('quincena', date(2026, 12, 15)): (date(2026, 12, 1), date(2026, 12, 15)),
            ('mes', date(2026, 2, 10)): (date(2026, 2, 1), date(2026, 2, 28)),
            ('mes_pasado', date(2026, 1, 3)): (date(2025, 12, 1), date(2025, 12, 31)),
        }
        for (periodo, hoy), esperado in casos.items():
            self.assertEqual(periodos.rango(periodo, hoy), esperado, periodo)
        with self.assertRaises(ValueError):
            periodos.rango('siglo', SABADO)


class PanelDatos(PropuestaDatos):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.conta = new_test_user(cls.env, login='conta_panel', groups='base.group_user,account.group_account_user')
        cls.vendedora = new_test_user(cls.env, login='vend_panel',
                                      groups='base.group_user,sales_team.group_sale_salesman')
        cls.startClassPatcher(patch.object(MotorizadoCorte, '_hoy', lambda self: SABADO))
        cls.startClassPatcher(patch.object(DcasaChoferPanel, '_hoy', lambda self: SABADO))

    def paquete(self, cuando, estado='entregada'):
        orden = self.web('Panamá', metodo=self.domicilio)
        self.pagar_con_tilopay(orden, orden.amount_total)
        viaje = self.env['dcasa.chofer.entrega']._crear_de(self.salida(orden))
        viaje._tomar(self.chofer)
        viaje._marcar(self.chofer, estado, nota='De prueba')
        libro = self.env['dcasa.envio.motorizado'].search([('entrega_id', '=', viaje.id)])
        libro.flush_recordset()
        self.env.cr.execute('UPDATE dcasa_envio_motorizado SET create_date = %s WHERE id IN %s',
                            [cuando, tuple(libro.ids)])
        self.env.cr.execute('UPDATE dcasa_chofer_entrega SET cerrada_el = %s WHERE id = %s', [cuando, viaje.id])
        self.env.invalidate_all()
        return viaje

    def panel(self, periodo='semana', usuario=None):
        self.env.flush_all()
        self.env.invalidate_all()
        return self.env['dcasa.chofer.panel'].with_user(usuario or self.conta).datos(periodo)

    def fila(self, datos):
        return next(f for f in datos['choferes'] if f['id'] == self.chofer.id)


@tagged('post_install', '-at_install')
class TestPanelChoferes(PanelDatos, TransactionCase):

    def test_lo_que_se_debe_no_cambia_con_el_periodo_y_el_costo_si(self):
        self.paquete(datetime(2026, 11, 28, 15))
        self.paquete(datetime(2026, 12, 18, 15))
        self.paquete(datetime(2026, 12, 23, 15))
        self.paquete(datetime(2026, 12, 24, 15), 'no_estuvo')
        for periodo, costo, entregados in (('semana', 6.5, 1), ('quincena', 12, 2), ('mes', 12, 2),
                                           ('mes_pasado', 5.5, 1)):
            with self.subTest(periodo=periodo):
                datos = self.panel(periodo)
                fila = self.fila(datos)
                self.assertEqual((fila['se_debe'], fila['costo'], fila['entregados']), (17.5, costo, entregados))
                self.assertEqual((datos['total']['se_debe'], datos['total']['costo']), (17.5, costo))
        fila = self.fila(self.panel('semana'))
        self.assertEqual((fila['no_pudo'], fila['devueltos'], fila['pagado'], fila['en_espera']), (1, 0, 0, 0))
        self.assertEqual(self.panel('siglo')['periodo'], 'semana', 'un periodo raro no rompe la pantalla')

    def test_pagar_desde_la_pantalla_baja_la_deuda_y_sube_lo_pagado(self):
        self.paquete(datetime(2026, 12, 18, 15))
        Panel = self.env['dcasa.chofer.panel'].with_user(self.conta)
        accion = Panel.abrir_pago(self.chofer.id)
        self.assertEqual(accion['res_model'], 'dcasa.motorizado.pagar')
        self.env[accion['res_model']].with_user(self.conta).browse(accion['res_id']).action_pagar()
        # El pago lleva la hora del reloj de verdad; «hoy», en esta prueba, es el sábado. Sin esto fallaba en enero.
        pago = self.env['dcasa.motorizado.pago'].search([('chofer_id', '=', self.chofer.id)])
        pago.flush_recordset()
        self.env.cr.execute('UPDATE dcasa_motorizado_pago SET pagado_el = %s WHERE id IN %s',
                            [datetime(2026, 12, 26, 15), tuple(pago.ids)])
        datos = self.panel('mes')
        fila = self.fila(datos)
        self.assertEqual((fila['se_debe'], fila['por_paquetes'], fila['costo']), (0, 0, 5.5))
        self.assertEqual(fila['pagado'], 5.5, 'se pagó hoy, que cae en el mes')
        self.assertEqual(Panel.abrir_cuenta(self.chofer.id)['res_model'], 'dcasa.chofer.estado')
        self.assertEqual(Panel.abrir_paquetes(self.chofer.id)['res_model'], 'dcasa.envio.motorizado')

    def test_lo_que_el_cliente_no_ha_pagado_queda_en_espera(self):
        debe = self.paquete(datetime(2026, 12, 23, 15))
        self.paquete(datetime(2026, 12, 23, 15))
        with patch.object(type(debe.order_id), '_dcasa_falta_del_cliente',
                          lambda s: 20.0 if s == debe.order_id else 0.0):
            fila = self.fila(self.panel())
            self.assertEqual((fila['se_debe'], fila['en_espera'], fila['costo']), (5.5, 1, 11))
            self.chofer.invalidate_recordset()
            self.assertEqual(self.chofer.with_user(self.conta).por_pagarle, 5.5, 'la tarjeta del chofer dice lo mismo')

    def test_solo_quien_ve_el_dinero_y_solo_paga_quien_paga(self):
        self.paquete(datetime(2026, 12, 23, 15))
        Panel = self.env['dcasa.chofer.panel']
        for metodo in ('datos', 'abrir_pago', 'abrir_cuenta', 'abrir_paquetes'):
            with self.subTest(metodo=metodo), self.assertRaises(AccessError):
                argumentos = [] if metodo == 'datos' else [self.chofer.id]
                getattr(Panel.with_user(self.vendedora), metodo)(*argumentos)
        caja = new_test_user(self.env, login='caja_panel', groups='base.group_user,dcasa_base.group_caja')
        datos = self.panel(usuario=caja)
        self.assertEqual(self.fila(datos)['se_debe'], 5.5)
        self.assertFalse(datos['puede']['pagar'])
        with self.assertRaises(AccessError):
            Panel.with_user(caja).abrir_pago(self.chofer.id)

    def test_avisa_si_la_cuenta_no_se_lleva_sola(self):
        self.assertFalse(self.panel()['avisos'])
        self.website.dcasa_zonas_pago_intento = 0
        self.assertIn('no pudo entregar', self.panel()['avisos'][0])
        self.website.dcasa_zonas_activo = False
        self.assertIn('está apagado', self.panel()['avisos'][0])

    def test_el_inicio_dice_cuanto_se_les_debe(self):
        self.paquete(datetime(2026, 12, 23, 15))
        Tablero = self.env['dcasa.tablero']
        atajos = Tablero.with_user(self.conta).obtener_datos()['atajos']
        atajo = next(a for a in atajos if a['clave'] == 'pago_choferes')
        self.assertRegex(atajo['detalle'], r'Se les debe .*5[.,]50')
        self.assertTrue(self.env.ref(atajo['accion']))
        claves = [a['clave'] for a in Tablero.with_user(self.vendedora).obtener_datos()['atajos']]
        self.assertNotIn('pago_choferes', claves)


@tagged('post_install', '-at_install')
class TestAvisoDeAjustes(PanelDatos, TransactionCase):
    def test_con_el_envio_por_provincia_no_sale_el_aviso_de_la_otra_forma_de_pagar(self):
        """Pedido del dueño (2026-12-31): la campana pedía ajustes de la otra forma de pagar sin que faltara nada."""
        Chofer = self.env['dcasa.chofer']
        self.env.company.sudo().write({'dcasa_envio_cuenta_pasivo_id': False, 'dcasa_envio_diario_id': False})
        self.assertTrue(self.website._dcasa_zonas_rige())
        self.assertEqual(Chofer._alerta_de_ajustes(), 0)
        self.website.dcasa_zonas_activo = False
        self.assertGreater(Chofer._alerta_de_ajustes(), 0, 'sin el envío por provincia el aviso sigue saliendo')
        self.website.dcasa_zonas_activo = True
        self.assertEqual(Chofer._alerta_de_ajustes(), 0, 'al encenderlo, el aviso se quita')


@tagged('post_install', '-at_install')
class TestPanelEnElNavegador(PanelDatos, HttpCase):

    def test_la_pantalla_abre_y_cambia_de_periodo(self):
        self.paquete(datetime(2026, 12, 23, 15))
        self.conta.password = 'conta_panel-Clave1'
        accion = self.env.ref('dcasa_pago_motorizados.accion_panel_choferes')
        self.browser_js(
            f'/odoo/action-{accion.id}',
            """
            (async () => {
                const esperar = async (selector) => {
                    for (let i = 0; i < 200 && !document.querySelector(selector); i++) {
                        await new Promise((r) => setTimeout(r, 50));
                    }
                    if (!document.querySelector(selector)) { throw new Error('No salió ' + selector); }
                    return document.querySelector(selector);
                };
                await esperar('.o_dcasa_pago_choferes .o_dcasa_pc_chofer');
                const debe = document.querySelector('.o_dcasa_pc_cifra_debe strong').textContent;
                if (!/5[.,]50/.test(debe)) { throw new Error('Se le debe: ' + debe); }
                if (!document.querySelector('.o_dcasa_pc_pagar')) { throw new Error('Falta «Marcar pagado»'); }
                document.querySelector('.o_dcasa_pc_periodo_mes_pasado').click();
                for (let i = 0; i < 200; i++) {
                    const costo = document.querySelector('.o_dcasa_pc_costo .o_dcasa_pd_valor').textContent;
                    if (/0[.,]00/.test(costo)) { break; }
                    await new Promise((r) => setTimeout(r, 50));
                }
                const costo = document.querySelector('.o_dcasa_pc_costo .o_dcasa_pd_valor').textContent;
                if (!/0[.,]00/.test(costo)) { throw new Error('El mes pasado: ' + costo); }
                console.log('test successful');
            })().catch((error) => console.error(error.message));
            """,
            login='conta_panel', timeout=120,
        )
