"""Carreras con DOS conexiones reales a PostgreSQL (no la conexión compartida de las pruebas).

**Opt-in** (escribe datos de verdad y los borra al terminar): ``DCASA_PRUEBA_CONCURRENCIA=1`` y, si se quiere solo esta,
``--test-tags dcasa_choferes_auto:TestLiquidarALaVez``.

Lo que mira: dos personas que tocan «Liquidar» al mismo tiempo (o dos toques seguidos en dos pestañas) **no duplican
nada**. Quien llega después espera; como PostgreSQL le dio una foto vieja, recibe «no pude serializar» (Odoo repite la
petición entera con una foto nueva) y, en la repetición, ya no queda nada por liquidar. También mira que dos toques a
«Anoté el efectivo» a la vez anoten el efectivo una sola vez.
"""

import os
import random
import threading
import unittest

from odoo import SUPERUSER_ID, Command, api
from odoo.exceptions import UserError
from odoo.modules.registry import Registry
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tests import tagged
from odoo.tests.common import BaseCase, get_db_name

ACTIVA = bool(os.environ.get('DCASA_PRUEBA_CONCURRENCIA'))


@unittest.skipUnless(ACTIVA, 'Opt-in: escribe datos de verdad. Se corre con DCASA_PRUEBA_CONCURRENCIA=1')
@tagged('post_install', '-at_install')
class TestLiquidarALaVez(BaseCase):
    def setUp(self):
        super().setUp()
        self.registry = Registry(get_db_name())
        self.addCleanup(self._limpiar)
        self.ids = {}
        self.ajustes_antes = (False, True)
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            cliente = env['res.partner'].create({'name': 'Cliente Carrera Real'})
            producto = env['product.product'].create(
                {'name': 'Producto carrera real', 'type': 'consu', 'list_price': 10.0}
            )
            pedido = env['sale.order'].create(
                {
                    'partner_id': cliente.id,
                    'order_line': [Command.create({'product_id': producto.id, 'product_uom_qty': 1})],
                }
            )
            pedido.action_confirm()
            salida = pedido.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')
            pedido._dcasa_ce_escribir(dcasa_contra_entrega=True, dcasa_contra_entrega_por_confirmar=False)
            chofer = env['dcasa.chofer'].create(
                {
                    'name': 'Chofer Carrera Real',
                    'celular': '6' + str(random.randint(100, 999)) + '-' + str(random.randint(1000, 9999)),
                }
            )
            salida.dcasa_transportista_id = chofer.transportista_id
            env['dcasa.efectivo.movimiento'].with_user(SUPERUSER_ID)._registrar(salida, 'cobrado', 10.0, 'prueba')
            ajustes = env['dcasa.chofer.ajustes'].search([], limit=1)
            self.ajustes_antes = (ajustes.id, ajustes.cobrar_factura_al_liquidar)
            ajustes.cobrar_factura_al_liquidar = False
            self.ids = {
                'cliente': cliente.id,
                'producto': producto.id,
                'pedido': pedido.id,
                'salida': salida.id,
                'chofer': chofer.id,
                'transportista': chofer.transportista_id.id,
                'contacto': chofer.contacto_pago_id.id,
            }

    def _limpiar(self):
        if not self.ids:
            return
        with self.registry.cursor() as cr:
            cr.execute(
                'DELETE FROM dcasa_chofer_liquidacion_linea WHERE liquidacion_id IN '
                '(SELECT id FROM dcasa_chofer_liquidacion WHERE chofer_id = %s)',
                [self.ids['chofer']],
            )
            cr.execute('DELETE FROM dcasa_chofer_liquidacion WHERE chofer_id = %s', [self.ids['chofer']])
            cr.execute('DELETE FROM dcasa_efectivo_movimiento WHERE picking_id = %s', [self.ids['salida']])
            cr.execute(
                'DELETE FROM dcasa_chofer_evento WHERE entrega_id IN '
                '(SELECT id FROM dcasa_chofer_entrega WHERE picking_id = %s)',
                [self.ids['salida']],
            )
            cr.execute('DELETE FROM dcasa_chofer_entrega WHERE picking_id = %s', [self.ids['salida']])
            # El pedido confirmado no se borra con el ORM: sus filas se quitan a mano, de las hijas a la madre.
            for sql in (
                'UPDATE stock_picking SET dcasa_transportista_id = NULL WHERE id = %s',
                'DELETE FROM stock_move_line WHERE picking_id = %s',
                'DELETE FROM stock_move WHERE picking_id = %s',
                'DELETE FROM stock_picking WHERE id = %s',
            ):
                cr.execute(sql, [self.ids['salida']])
            cr.execute('DELETE FROM sale_order_line WHERE order_id = %s', [self.ids['pedido']])
            cr.execute('DELETE FROM sale_order WHERE id = %s', [self.ids['pedido']])
            env = api.Environment(cr, SUPERUSER_ID, {})
            if self.ajustes_antes[0]:
                cr.execute(
                    'UPDATE dcasa_chofer_ajustes SET cobrar_factura_al_liquidar = %s WHERE id = %s',
                    [self.ajustes_antes[1], self.ajustes_antes[0]],
                )
            for modelo, clave in (
                ('dcasa.chofer', 'chofer'),
                ('dcasa.transportista', 'transportista'),
                ('res.partner', 'contacto'),
                ('product.product', 'producto'),
                ('res.partner', 'cliente'),
            ):
                try:
                    with cr.savepoint():
                        env[modelo].browse(self.ids[clave]).exists().sudo().with_context(active_test=False).unlink()
                except Exception:  # noqa: BLE001 - limpiar es de mejor esfuerzo
                    pass

    def _en_dos_hilos(self, trabajo):
        """Corre ``trabajo(env)`` en dos conexiones a la vez, ambas con su foto tomada ANTES de empezar. Devuelve lo que
        pasó en cada una: ``'ok'``, ``'reintento'`` (PostgreSQL pidió repetir) o ``'usuario: texto'``. Los entornos se
        arman aquí (con el registro bloqueado por la carga de módulos, un hilo no puede armarlos) y los hilos solo
        los usan."""
        resultados = []
        barrera = threading.Barrier(2)
        conexiones = []
        for _ in range(2):
            cr = self.registry.cursor()
            self.addCleanup(cr.close)
            cr.execute("SET LOCAL lock_timeout = '15s'")  # si algo se traba, que avise en vez de colgarse
            cr.execute('SELECT 1 FROM dcasa_chofer WHERE id = %s', [self.ids['chofer']])  # la foto empieza aquí
            conexiones.append((cr, api.Environment(cr, SUPERUSER_ID, {})))

        def correr(cr, env):
            try:
                barrera.wait(20)
                trabajo(env)
                cr.commit()
                resultados.append('ok')
            except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
                cr.rollback()
                resultados.append('reintento')
            except UserError as error:
                cr.rollback()
                resultados.append(f'usuario: {error.args[0]}')
            except Exception as error:  # noqa: BLE001 - que la prueba lo cuente en vez de morir callada
                cr.rollback()
                resultados.append(f'otro: {error!r}')

        hilos = [threading.Thread(target=correr, args=conexion) for conexion in conexiones]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join(60)
        return resultados

    def _contar(self, tabla, columna, valor):
        with self.registry.cursor() as cr:
            cr.execute(f'SELECT COUNT(*) FROM {tabla} WHERE {columna} = %s', [valor])  # noqa: S608 - nombres fijos
            return cr.fetchone()[0]

    def test_dos_liquidar_a_la_vez_liquidan_una_sola_vez(self):
        resultados = self._en_dos_hilos(lambda env: env['dcasa.chofer'].browse(self.ids['chofer'])._liquidar())
        self.assertEqual(sorted(resultados)[0], 'ok', resultados)
        self.assertEqual(len([r for r in resultados if r == 'ok']), 1, resultados)
        # El que perdió: «no pude serializar» (Odoo lo repite) o ya no había nada por liquidar.
        perdedor = [r for r in resultados if r != 'ok'][0]
        self.assertTrue(perdedor == 'reintento' or 'nada por liquidar' in perdedor, resultados)
        # Odoo repite la petición: ahora ya no hay nada por liquidar.
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            with self.assertRaises(UserError):
                env['dcasa.chofer'].browse(self.ids['chofer'])._liquidar()
        self.assertEqual(self._contar('dcasa_chofer_liquidacion', 'chofer_id', self.ids['chofer']), 1)
        with self.registry.cursor() as cr:
            cr.execute(
                'SELECT COUNT(*), COALESCE(SUM(monto), 0) FROM dcasa_efectivo_movimiento '
                "WHERE picking_id = %s AND tipo = 'entregado'",
                [self.ids['salida']],
            )
            self.assertEqual(cr.fetchone(), (1, 10.0), 'el efectivo se entregó una sola vez, no dos')

    def test_dos_anotar_el_efectivo_a_la_vez_lo_anotan_una_sola_vez(self):
        with self.registry.cursor() as cr:
            cr.execute('DELETE FROM dcasa_efectivo_movimiento WHERE picking_id = %s', [self.ids['salida']])

        def anotar(env):
            salida = env['stock.picking'].browse(self.ids['salida'])
            env['dcasa.efectivo.movimiento']._anotar_del_chofer(salida, env['dcasa.chofer'].browse(self.ids['chofer']))

        resultados = self._en_dos_hilos(anotar)
        self.assertIn('ok', resultados, resultados)
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            salida = env['stock.picking'].browse(self.ids['salida'])
            if 'reintento' in resultados:  # Odoo repite la petición que perdió: no debe anotar de nuevo
                env['dcasa.efectivo.movimiento']._anotar_del_chofer(
                    salida, env['dcasa.chofer'].browse(self.ids['chofer'])
                )
            cr.execute(
                "SELECT COUNT(*), SUM(monto) FROM dcasa_efectivo_movimiento WHERE picking_id = %s AND tipo = 'cobrado'",
                [self.ids['salida']],
            )
            cuantos, suma = cr.fetchone()
            cr.execute('SELECT amount_total FROM sale_order WHERE id = %s', [self.ids['pedido']])
            debia = cr.fetchone()[0]
        self.assertEqual((cuantos, suma), (1, debia), 'el efectivo se anotó una sola vez')
