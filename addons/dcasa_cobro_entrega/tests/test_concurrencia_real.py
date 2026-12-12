"""Carreras con DOS conexiones reales a PostgreSQL (no la conexión compartida de las pruebas).

**Opt-in** (escribe datos de verdad y los borra al terminar): ``DCASA_PRUEBA_CONCURRENCIA=1`` y, si se quiere solo esta,
``--test-tags dcasa_cobro_entrega:TestCandadoReal``. Mira lo único que importa del candado: que quien llega después NO
decide con datos viejos (espera y, al tomar el pedido, PostgreSQL le dice «no pude serializar» y Odoo repite la petición
entera), y que el índice único deja UN solo cobro abierto por pedido aunque dos peticiones lleguen a la vez."""
import os
import threading
import unittest

import psycopg2

from odoo import SUPERUSER_ID, Command, api
from odoo.modules.registry import Registry
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tests import tagged
from odoo.tests.common import BaseCase, get_db_name

ACTIVA = bool(os.environ.get('DCASA_PRUEBA_CONCURRENCIA'))


@unittest.skipUnless(ACTIVA, 'Opt-in: escribe datos de verdad. Se corre con DCASA_PRUEBA_CONCURRENCIA=1')
@tagged('post_install', '-at_install')
class TestCandadoReal(BaseCase):

    def setUp(self):
        super().setUp()
        self.registry = Registry(get_db_name())
        self.addCleanup(self._limpiar)
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            self.cliente_id = env['res.partner'].create({'name': 'Cliente Candado Real'}).id
            self.producto_id = env['product.product'].create({
                'name': 'Producto candado real', 'type': 'consu', 'list_price': 10.0}).id
            pedido = env['sale.order'].create({
                'partner_id': self.cliente_id,
                'order_line': [Command.create({'product_id': self.producto_id, 'product_uom_qty': 1})]})
            self.pedido_id = pedido.id
            self.transportista_id = env['dcasa.transportista'].create({'name': 'Repartidor candado real'}).id
            self.moneda_id = pedido.currency_id.id
            self.proveedor_id = env.ref('dcasa_pago_tilopay.payment_provider_tilopay').id
            self.metodo_id = env.ref('dcasa_pago_tilopay.payment_method_tilopay').id
            self.transaccion_ids = []

    def _limpiar(self):
        with self.registry.cursor() as cr:
            cr.execute('DELETE FROM dcasa_cobro_entrega WHERE order_id = %s', [self.pedido_id])
            if self.transaccion_ids:
                cr.execute('DELETE FROM payment_transaction WHERE id IN %s', [tuple(self.transaccion_ids)])
            env = api.Environment(cr, SUPERUSER_ID, {})
            for modelo, ids in (('sale.order', [self.pedido_id]), ('product.product', [self.producto_id]),
                                ('res.partner', [self.cliente_id]),
                                ('dcasa.transportista', [self.transportista_id])):
                try:
                    with cr.savepoint():
                        env[modelo].browse(ids).exists().unlink()
                except Exception:  # noqa: BLE001 - limpiar es de mejor esfuerzo
                    pass

    def test_quien_llega_despues_no_decide_con_datos_viejos(self):
        """B empieza su foto ANTES de que A termine; A toma el pedido y confirma; B intenta tomarlo y recibe «no pude
        serializar» (Odoo repite entera la petición con una foto nueva) en vez de seguir con la foto vieja."""
        cr_b = self.registry.cursor()
        self.addCleanup(cr_b.close)
        cr_b.execute('SELECT 1 FROM sale_order WHERE id = %s', [self.pedido_id])      # la foto de B empieza aquí
        with self.registry.cursor() as cr_a:
            env_a = api.Environment(cr_a, SUPERUSER_ID, {})
            env_a['sale.order'].browse(self.pedido_id)._dcasa_cobro_tomar()
            cr_a.commit()
        env_b = api.Environment(cr_b, SUPERUSER_ID, {})
        with self.assertRaises(PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
            env_b['sale.order'].browse(self.pedido_id)._dcasa_cobro_tomar()

    def _transaccion(self, env):
        tx = env['payment.transaction'].create({
            'provider_id': self.proveedor_id, 'payment_method_id': self.metodo_id, 'amount': 10.0,
            'currency_id': self.moneda_id, 'partner_id': self.cliente_id, 'operation': 'online_redirect',
            'sale_order_ids': [Command.set([self.pedido_id])]})
        self.transaccion_ids.append(tx.id)
        return tx

    def test_dos_cobros_abiertos_a_la_vez_solo_uno_gana(self):
        """Dos conexiones abren un cobro del mismo pedido: el índice único deja pasar a UNO y rechaza al otro."""
        with self.registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            ids = [self._transaccion(env).id, self._transaccion(env).id]
            cr.commit()
        resultados = []
        barrera = threading.Barrier(2)

        def abrir(numero, tx_id):
            with self.registry.cursor() as cr:
                barrera.wait(20)
                try:
                    cr.execute(
                        'INSERT INTO dcasa_cobro_entrega (codigo, order_id, transportista_id, metodo, transaction_id,'
                        ' currency_id, monto,'
                        " estado, vence) VALUES (%s, %s, %s, 'tarjeta', %s, %s, 10, 'abierto', now())",
                        [f'codigo-de-prueba-real-{numero}', self.pedido_id, self.transportista_id, tx_id,
                         self.moneda_id])
                    cr.commit()
                    resultados.append('ok')
                except psycopg2.IntegrityError as error:
                    resultados.append('unico' if error.pgcode == '23505' else repr(error))

        hilos = [threading.Thread(target=abrir, args=(n, tx)) for n, tx in enumerate(ids)]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join(30)
        self.assertEqual(sorted(resultados), ['ok', 'unico'], resultados)
