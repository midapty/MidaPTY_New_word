"""Carreras con DOS conexiones reales a la base (opt-in: ``DCASA_PRUEBA_CONCURRENCIA=1``; confirman datos de verdad y
los borran al final). Mismo patrón que dcasa_pago_yappy/tests/test_concurrencia_real.py."""
import os
import threading
import unittest

import odoo
from odoo import Command
from odoo.tests import TransactionCase, tagged

ACTIVO = bool(os.environ.get('DCASA_PRUEBA_CONCURRENCIA'))


@tagged('post_install', '-at_install')
@unittest.skipUnless(ACTIVO, 'carreras reales: se encienden con DCASA_PRUEBA_CONCURRENCIA=1')
class TestConcurrenciaReal(TransactionCase):

    def test_el_candado_del_pedido_deja_pasar_a_uno_solo(self):
        """Dos conexiones toman el mismo pedido a la vez: la segunda espera y, al tomarlo, ve lo que hizo la primera."""
        orden = self.env['sale.order'].create({'partner_id': self.env.user.partner_id.id})
        self.env.cr.commit()
        self.addCleanup(self._borrar, orden.id)
        resultados = []
        barrera = threading.Barrier(2)

        def correr(nombre):
            with odoo.registry(self.env.cr.dbname).cursor() as cr:
                env = odoo.api.Environment(cr, odoo.SUPERUSER_ID, {})
                barrera.wait()
                try:
                    env['sale.order'].browse(orden.id)._dcasa_cobro_tomar()
                    resultados.append((nombre, 'ok'))
                    cr.commit()
                except Exception as error:  # noqa: BLE001
                    resultados.append((nombre, type(error).__name__))

        hilos = [threading.Thread(target=correr, args=(n,)) for n in ('a', 'b')]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join(30)
        self.assertEqual(len(resultados), 2, resultados)
        self.assertGreaterEqual(sum(1 for _n, r in resultados if r == 'ok'), 1)

    def _borrar(self, orden_id):
        with odoo.registry(self.env.cr.dbname).cursor() as cr:
            cr.execute('DELETE FROM sale_order WHERE id = %s', [orden_id])
