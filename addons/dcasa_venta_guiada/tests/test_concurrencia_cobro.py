# ruff: noqa: E501
"""Carreras REALES (dos conexiones a PostgreSQL) en «Cobrar»: dos personas, o un doble clic, cobran la misma factura a la
vez. Resultado esperado: UNA sola cobra, la otra recibe un mensaje claro y el dinero cuadra.

**Opt-in** (escribe datos de verdad que no se pueden borrar): ``DCASA_PRUEBA_CONCURRENCIA=1`` y solo en una base
descartable. La parte que SÍ corre siempre (``TestCandadoDelCobro``) comprueba que se toma el candado ``FOR UPDATE``."""
import os
import threading
import unittest

from odoo import SUPERUSER_ID, Command, api
from odoo.addons.dcasa_base.tests.test_roles import crear_usuario
from odoo.addons.dcasa_pedidos.tests.comun_acciones import AccionesComun
from odoo.exceptions import UserError
from odoo.modules.registry import Registry
from odoo.orm.registry import DummyRLock
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import BaseCase, get_db_name

ACTIVA = bool(os.environ.get('DCASA_PRUEBA_CONCURRENCIA'))


@tagged('post_install', '-at_install')
class TestCandadoDelCobro(AccionesComun, TransactionCase):

    def test_cobrar_toma_el_pedido_y_la_factura_con_candado(self):
        _orden, factura = self.facturada()
        cobro = self.env['dcasa.cobro.rapido'].with_user(self.caja).with_context(default_move_id=factura.id).create(
            {'diario_id': self.efectivo.id})
        with self.espiar_consultas() as consultas:
            cobro.action_cobrar()
        candados = [c for c in consultas if 'FOR UPDATE' in c]
        self.assertTrue(any('sale_order' in c for c in candados), 'candado del pedido')
        self.assertTrue(any('account_move' in c for c in candados), 'candado de la factura')


@unittest.skipUnless(ACTIVA, 'Opt-in: escribe datos de verdad. Se corre con DCASA_PRUEBA_CONCURRENCIA=1')
@tagged('post_install', '-at_install')
class TestCarrerasDelCobro(BaseCase):

    def setUp(self):
        super().setUp()
        self.registry = Registry(get_db_name())
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            self.cajas = []
            for n in (1, 2):
                existente = env['res.users'].search([('login', '=', f'carrera_caja_{n}')])
                self.cajas.append(existente.id or crear_usuario(env, f'carrera_caja_{n}', 'dcasa_base.group_caja').id)
            self.producto_id = env['product.product'].create({
                'name': 'Producto carrera cobro', 'type': 'consu', 'list_price': 100.0}).id
            self.cliente_id = env['res.partner'].create({'name': 'Cliente carrera cobro'}).id
            self.efectivo_id = env['account.journal'].search([('type', '=', 'cash')], limit=1).id

    def _factura(self):
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            pedido = env['sale.order'].create({
                'partner_id': self.cliente_id,
                'order_line': [Command.create({'product_id': self.producto_id, 'product_uom_qty': 2})]})
            pedido.website_id = False
            pedido.action_confirm()
            pedido._create_invoices()
            pedido.invoice_ids.action_post()
            return pedido.id, pedido.invoice_ids.id

    def _correr(self, trabajos):
        resultados = [None] * len(trabajos)
        barrera = threading.Barrier(len(trabajos))

        def correr(n, trabajo):
            barrera.wait(20)
            for _intento in range(6):
                try:
                    with self.registry.cursor() as cr:
                        trabajo(api.Environment(cr, SUPERUSER_ID, {}))
                    resultados[n] = 'ok'
                    return
                except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
                    continue
                except UserError as error:
                    resultados[n] = f'rechazado: {error.args[0]}'
                    return
                except Exception as error:  # noqa: BLE001
                    resultados[n] = f'ERROR {error!r}'
                    return
            resultados[n] = 'ERROR sin terminar tras los reintentos'

        hilos = [threading.Thread(target=correr, args=(n, t)) for n, t in enumerate(trabajos)]
        candado = Registry._lock
        Registry._lock = DummyRLock()
        try:
            for hilo in hilos:
                hilo.start()
            for hilo in hilos:
                hilo.join(120)
        finally:
            Registry._lock = candado
        return resultados

    def _cobrar(self, factura_id, usuario_id, **valores):
        def trabajo(env):
            cobro = env['dcasa.cobro.rapido'].with_user(env['res.users'].browse(usuario_id)).with_context(
                default_move_id=factura_id).create(dict({'diario_id': self.efectivo_id}, **valores))
            cobro.action_cobrar()
        return trabajo

    def _pagado(self, factura_id):
        """``(cuántos pagos, cuánto dinero)`` de la factura, leídos con una conexión nueva."""
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            pagos = env['account.move'].browse(factura_id)._get_reconciled_payments()
            return len(pagos), sum(pagos.mapped('amount'))

    def _una_sola(self, resultados):
        self.assertEqual(sorted(r.split(':')[0] for r in resultados), ['ok', 'rechazado'], resultados)

    def test_dos_personas_cobran_todo_a_la_vez(self):
        _pedido, factura = self._factura()
        resultados = self._correr([self._cobrar(factura, u) for u in self.cajas])
        self._una_sola(resultados)
        filas, dinero = self._pagado(factura)
        self.assertEqual((filas, float(dinero)), (1, 214.0))

    def test_doble_clic_de_la_misma_persona(self):
        _pedido, factura = self._factura()
        resultados = self._correr([self._cobrar(factura, self.cajas[0])] * 2)
        self._una_sola(resultados)
        self.assertEqual(self._pagado(factura)[0], 1)

    def test_dos_abonos_iguales_a_la_vez_solo_uno_pasa_sin_confirmar(self):
        _pedido, factura = self._factura()
        valores = {'tipo': 'parcial', 'monto': 50.0}
        resultados = self._correr([self._cobrar(factura, u, **valores) for u in self.cajas])
        self._una_sola(resultados)
        filas, dinero = self._pagado(factura)
        self.assertEqual((filas, float(dinero)), (1, 50.0))
