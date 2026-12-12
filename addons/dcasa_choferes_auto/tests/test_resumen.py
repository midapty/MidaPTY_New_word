"""El resumen del día o de la semana, por chofer."""

from datetime import date, timedelta

from odoo import fields
from odoo.addons.dcasa_choferes_auto.models.resumen import rango
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import ENVIO, AutoComun


@tagged('post_install', '-at_install')
class TestRangos(AutoComun):
    def test_los_periodos(self):
        miercoles = date(2026, 12, 9)
        self.assertEqual(rango('hoy', miercoles), (miercoles, miercoles))
        self.assertEqual(rango('ayer', miercoles), (date(2026, 12, 8), date(2026, 12, 8)))
        self.assertEqual(rango('semana', miercoles), (date(2026, 12, 7), date(2026, 12, 13)))
        self.assertEqual(rango('semana_pasada', miercoles), (date(2026, 11, 30), date(2026, 12, 6)))
        domingo = date(2026, 12, 13)
        self.assertEqual(rango('semana', domingo), (date(2026, 12, 7), date(2026, 12, 13)))
        lunes = date(2026, 12, 14)
        self.assertEqual(rango('semana', lunes), (lunes, date(2026, 12, 20)))


@tagged('post_install', '-at_install')
class TestResumen(AutoComun):
    def resumen(self, periodo='hoy', usuario=None):
        return self.env['dcasa.chofer.resumen'].with_user(usuario or self.ger).create({'periodo': periodo})

    def test_cuenta_lo_de_hoy_y_lo_de_la_semana(self):
        pedido, salida = self.contra_entrega(self.luis)
        self.Movimiento.sudo()._anotar_del_chofer(salida, self.luis)
        self.entrega_del(salida)._marcar(self.luis, 'entregada', 'ok')
        otra, salida_2 = self.contra_entrega(self.mario)
        self.entrega_del(salida_2)._marcar(self.mario, 'no_estuvo', 'No contestó')
        resumen = self.resumen('hoy')
        self.assertIn('Luis Inventado', resumen.cuerpo)
        self.assertIn('Mario Inventado', resumen.cuerpo)
        datos = resumen._datos(resumen.desde, resumen.hasta)
        luis, mario = datos[self.luis.id], datos[self.mario.id]
        self.assertEqual((luis['entregadas'], luis['no_estuvo'], luis['cobrado']), (1, 0, self.total_a_cobrar(pedido)))
        self.assertEqual((mario['entregadas'], mario['no_estuvo']), (0, 1))
        semana = self.resumen('semana')
        self.assertEqual(semana._datos(semana.desde, semana.hasta)[self.luis.id]['entregadas'], 1)
        ayer = self.resumen('ayer')
        self.assertEqual(ayer._datos(ayer.desde, ayer.hasta)[self.luis.id]['entregadas'], 0)
        self.assertIn('Luis Inventado', ayer.cuerpo, 'el que no trabajó ayer también sale, con ceros')

    def test_lo_pagado_y_lo_entregado_salen_en_su_dia(self):
        pedido, salida = self.contra_entrega(self.luis)
        self.Movimiento.sudo()._anotar_del_chofer(salida, self.luis)
        self.entrega_del(salida)._marcar(self.luis, 'entregada', 'ok')
        self.despachar(salida)
        self.liquidar(self.luis)
        resumen = self.resumen('hoy')
        luis = resumen._datos(resumen.desde, resumen.hasta)[self.luis.id]
        self.assertEqual((luis['entregado'], luis['pagado']), (self.total_a_cobrar(pedido), ENVIO))
        self.env.cr.execute("UPDATE dcasa_efectivo_movimiento SET fecha = fecha - interval '3 day'")
        self.env.invalidate_all()
        hoy = self.resumen('hoy')
        self.assertEqual(
            hoy._datos(hoy.desde, hoy.hasta)[self.luis.id]['entregado'], 0, 'el de hace tres días no cuenta hoy'
        )

    def test_cambiar_el_periodo_recalcula(self):
        resumen = self.resumen('hoy')
        hoy = fields.Date.context_today(resumen)
        self.assertEqual((resumen.desde, resumen.hasta), (hoy, hoy))
        resumen.periodo = 'semana'
        self.assertEqual(resumen.hasta - resumen.desde, timedelta(days=6))

    def test_lo_ven_gerencia_contabilidad_y_caja(self):
        for usuario in (self.ger, self.contadora, self.cajera):
            self.assertTrue(self.resumen(usuario=usuario).cuerpo)
        for usuario in (self.zona, self.vend):
            with self.assertRaises(AccessError):
                self.resumen(usuario=usuario)

    def test_al_abrir_la_pantalla_ya_trae_el_resumen_de_hoy_y_un_nombre_legible(self):
        """Antes la pantalla salía vacía hasta guardar y el título decía «dcasa.chofer.resumen,NewId…»."""
        abierto = self.env['dcasa.chofer.resumen'].with_user(self.ger).new({})
        self.assertIn('Luis Inventado', abierto.cuerpo)
        self.assertTrue(abierto.desde)
        self.assertEqual(abierto.display_name, 'Resumen de los choferes')
        for modelo in ('dcasa.chofer.alta', 'dcasa.chofer.sugerencia'):
            self.assertNotIn('NewId', self.env[modelo].with_user(self.ger).new({}).display_name)
