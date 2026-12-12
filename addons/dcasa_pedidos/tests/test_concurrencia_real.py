"""Carreras con DOS conexiones reales a PostgreSQL en los botones que mueven dinero.

**Opt-in** (escribe datos de verdad que NO se pueden borrar: facturas publicadas): ``DCASA_PRUEBA_CONCURRENCIA=1`` y
SOLO en una base descartable. Se corre con ``--test-tags /dcasa_pedidos:TestCarrerasReales``. Dos peticiones llegan a la
vez al mismo pedido (como dos personas, o un doble clic): la segunda espera el candado, PostgreSQL le dice «no pude
serializar» y Odoo repite la petición entera con una foto nueva, que ya ve lo que hizo la primera. Resultado esperado:
UNA sola se ejecuta, la otra se rechaza con un mensaje claro, y el dinero cuadra."""
import os
import threading
import unittest

from odoo import SUPERUSER_ID, Command, api
from odoo.addons.dcasa_base.tests.test_roles import crear_usuario
from odoo.exceptions import UserError
from odoo.modules.registry import Registry
from odoo.orm.registry import DummyRLock
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tests import tagged
from odoo.tests.common import BaseCase, get_db_name

ACTIVA = bool(os.environ.get('DCASA_PRUEBA_CONCURRENCIA'))


@unittest.skipUnless(ACTIVA, 'Opt-in: escribe datos de verdad. Se corre con DCASA_PRUEBA_CONCURRENCIA=1')
@tagged('post_install', '-at_install')
class TestCarrerasReales(BaseCase):

    def setUp(self):
        super().setUp()
        self.registry = Registry(get_db_name())
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            self.gerencias = []
            for n in (1, 2):
                existente = env['res.users'].search([('login', '=', f'carrera_gerencia_{n}')])
                self.gerencias.append(
                    existente.id or crear_usuario(env, f'carrera_gerencia_{n}', 'dcasa_base.group_gerencia').id)
            self.producto_id = env['product.product'].create({
                'name': 'Producto carrera real', 'type': 'consu', 'list_price': 100.0}).id
            self.cliente_id = env['res.partner'].create({'name': 'Cliente carrera real'}).id

    def _pedido_cobrado(self):
        """Un pedido confirmado, facturado, publicado y cobrado por completo (committed de verdad)."""
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            pedido = env['sale.order'].create({
                'partner_id': self.cliente_id,
                'order_line': [Command.create({'product_id': self.producto_id, 'product_uom_qty': 2})]})
            pedido.website_id = False
            pedido.action_confirm()
            pedido._create_invoices()
            factura = pedido.invoice_ids
            factura.action_post()
            env['account.payment.register'].with_context(
                active_model='account.move', active_ids=factura.ids).create({}).action_create_payments()
            ident = pedido.id
        return ident

    def _correr(self, trabajos):
        """Lanza los trabajos a la vez (cada uno en SU conexión, con los reintentos de Odoo) y devuelve el resultado
        de cada uno: ``ok`` o ``rechazado: <mensaje>``."""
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
                except Exception as error:  # noqa: BLE001 - lo que no sea un rechazo claro es un fallo de la prueba
                    resultados[n] = f'ERROR {error!r}'
                    return
            resultados[n] = 'ERROR sin terminar tras los reintentos'

        hilos = [threading.Thread(target=correr, args=(n, t)) for n, t in enumerate(trabajos)]
        # Las pruebas corren DENTRO de la carga del registro, que tiene el candado del registro tomado: sin soltarlo,
        # los hilos se quedan esperando para siempre al pedir su propia conexión.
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

    def _reembolsar(self, pedido_id, usuario_id):
        def trabajo(env):
            usuario = env['res.users'].browse(usuario_id)
            asistente = env['dcasa.pedido.reembolsar'].with_user(usuario).with_context(
                default_order_id=pedido_id).create({
                    'order_id': pedido_id, 'motivo': 'Carrera de prueba', 'devolver_stock': False,
                    'sin_devolver_ok': True, 'dinero_cuando': 'despues'})
            asistente.action_confirmar()
        return trabajo

    def _cancelar(self, pedido_id, usuario_id):
        def trabajo(env):
            usuario = env['res.users'].browse(usuario_id)
            asistente = env['dcasa.pedido.cancelar'].with_user(usuario).with_context(
                default_order_id=pedido_id).create({
                    'order_id': pedido_id, 'motivo': 'Carrera de prueba', 'dinero_cuando': 'despues'})
            asistente.action_confirmar()
        return trabajo

    def _estado(self, pedido_id):
        with self.registry.cursor() as cr:
            cr.execute("SELECT count(*), coalesce(sum(monto_dinero), 0) FROM dcasa_reembolso WHERE order_id = %s",
                       [pedido_id])
            filas, dinero = cr.fetchone()
            cr.execute(
                "SELECT count(*) FROM account_move m WHERE m.move_type = 'out_refund' AND m.state = 'posted' "
                "AND m.reversed_entry_id IN (SELECT move_id FROM sale_order_line_invoice_rel r "
                "JOIN account_move_line l ON l.id = r.invoice_line_id WHERE r.order_line_id IN "
                "(SELECT id FROM sale_order_line WHERE order_id = %s))", [pedido_id])
            notas = cr.fetchone()[0]
            cr.execute('SELECT state, amount_total FROM sale_order WHERE id = %s', [pedido_id])
            estado, cobrado = cr.fetchone()
            cobrado = float(cobrado)
        return {'filas': filas, 'dinero': float(dinero), 'notas': notas, 'estado': estado, 'cobrado': cobrado}

    def _una_sola(self, resultados):
        self.assertEqual(sorted(r.split(':')[0] for r in resultados), ['ok', 'rechazado'], resultados)

    def test_doble_reembolso_simultaneo_de_dos_personas(self):
        pedido = self._pedido_cobrado()
        resultados = self._correr([self._reembolsar(pedido, u) for u in self.gerencias])
        self._una_sola(resultados)
        estado = self._estado(pedido)
        self.assertEqual((estado['filas'], estado['notas']), (1, 1), estado)
        self.assertLessEqual(estado['dinero'], estado['cobrado'] + 0.005, estado)

    def test_doble_clic_de_la_misma_persona(self):
        pedido = self._pedido_cobrado()
        resultados = self._correr([self._reembolsar(pedido, self.gerencias[0])] * 2)
        self._una_sola(resultados)
        self.assertEqual(self._estado(pedido)['filas'], 1)

    def test_cancelar_y_reembolsar_a_la_vez(self):
        pedido = self._pedido_cobrado()
        resultados = self._correr([self._cancelar(pedido, self.gerencias[0]),
                                   self._reembolsar(pedido, self.gerencias[1])])
        self._una_sola(resultados)
        estado = self._estado(pedido)
        self.assertEqual((estado['filas'], estado['notas']), (1, 1), estado)
        self.assertLessEqual(estado['dinero'], estado['cobrado'] + 0.005, estado)

    def test_dos_personas_cancelan_el_mismo_pedido(self):
        pedido = self._pedido_cobrado()
        resultados = self._correr([self._cancelar(pedido, u) for u in self.gerencias])
        self._una_sola(resultados)
        estado = self._estado(pedido)
        self.assertEqual((estado['filas'], estado['notas'], estado['estado']), (1, 1, 'cancel'), estado)
