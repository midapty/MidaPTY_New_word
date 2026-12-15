"""Conciliación de punta a punta: decenas de escenarios (envío gratis, cobrado o retiro; pago completo, abono, a medias,
sin pagar y contra entrega con el chofer; devolución parcial y total, cancelación y pago duplicado) y, al final, los
invariantes contables: debe = haber, ventas sin envío, caja = pagos, saldo del cliente, por rendir del chofer, ITBMS,
envío por pagar e inventario. Pedido: 2 × $100 + ITBMS 7 % + envío de prueba. Todo es DE PRUEBA."""
from itertools import product

from odoo import fields
from odoo.addons.dcasa_pedidos.tests.comun_acciones import AccionesComun
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

ENVIOS = {'retiro': 0.0, 'gratis': 0.0, 'cobrado': 5.0}
PAGOS = ('completo', 'abono', 'a_medias', 'impago', 'cod_efectivo', 'cod_parcial', 'cod_sin_rendir')
POSTS = ('nada', 'dev_parcial', 'dev_total', 'cancelar', 'duplicado')


@tagged('post_install', '-at_install')
class TestPuntaAPunta(AccionesComun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['stock.quant']._update_available_quantity(cls.producto, cls.ubicacion, 1000.0)
        cls.cuenta = cls.env['account.account'].create({
            'code': 'ZZ2199', 'name': 'Envíos por pagar (prueba)', 'account_type': 'liability_current'})
        cuenta_itbms = cls.env['account.account'].create({
            'code': 'ZZ2200', 'name': 'ITBMS por pagar (prueba)', 'account_type': 'liability_current'})
        for rep in (cls.itbms.invoice_repartition_line_ids | cls.itbms.refund_repartition_line_ids).filtered(
                lambda r: r.repartition_type == 'tax'):
            rep.account_id = cuenta_itbms
        cls.chofer_pago = cls.env['res.partner'].create({'name': 'Chofer Pago Inventado'})
        cls.diario_pago = cls.env['account.journal'].search(
            [('type', '=', 'cash'), ('company_id', '=', cls.company.id)], limit=1)
        cls.contadora = crear_contadora(cls.env)
        cls.transp = cls.env['dcasa.transportista'].create({'name': 'Chofer de prueba cuadre', 'tipo': 'externo'})
        cls.hoy = fields.Date.context_today(cls.env.user)

    # -- ayudas ---------------------------------------------------------------------------------------------------

    def cliente_nuevo(self, n):
        cliente = self.env['res.partner'].create({
            'name': f'Cliente cuadre {n}', 'phone': f'+507 6{n:03d}-{n:04d}', 'email': f'cuadre{n}@example.com',
            'street': 'Calle de prueba 7', 'city': 'Ciudad de Prueba', 'country_id': self.env.ref('base.pa').id})
        self.con_ubicacion(cliente)
        return cliente

    def existencias_internas(self):
        quants = self.env['stock.quant'].search([('product_id', '=', self.producto.id),
                                                 ('location_id.usage', '=', 'internal')])
        return sum(quants.mapped('quantity'))

    def libro(self):
        self.env.cr.execute("SELECT COALESCE(SUM(CASE WHEN tipo='cobrado' THEN monto ELSE -monto END),0) "
                            "FROM dcasa_efectivo_movimiento")
        return float(self.env.cr.fetchone()[0])

    def pagos_netos(self):
        pagos = self.env['account.payment'].search([('state', 'in', ('in_process', 'paid'))])
        return round(sum(pagos.mapped('amount_signed')), 2)

    def medida(self):
        self.env.flush_all()
        return self.env['dcasa.tablero']._medir(self.hoy, self.hoy, 'facturado')

    # -- un escenario ---------------------------------------------------------------------------------------------

    def escenario(self, n, envio, pago, post):  # noqa: PLR0912, PLR0915  # escenario largo de prueba, no se refactoriza
        cod = pago.startswith('cod')
        monto_envio = ENVIOS[envio]
        carrier = self.retiro if envio == 'retiro' else self.domicilio
        total = 214.0 + monto_envio
        kw = dict(carrier=carrier, envio=monto_envio, cliente=self.cliente_nuevo(n))
        esp = {'ventas': 200.0, 'envio': monto_envio, 'itbms': 14.0, 'caja': 0.0, 'rendir': 0.0, 'stock': 0.0}
        if cod:
            orden = self.pedido_confirmado(**kw)
            self.salida(orden).dcasa_transportista_id = self.transp
            orden.with_user(self.equipo).action_dcasa_confirmar_contra_entrega()
        else:
            orden = self.pedido(**kw)
            orden.website_id = False
            orden.action_confirm()
        if post != 'cancelar':
            self.despachar(self.salida(orden))
            esp['stock'] -= 2.0
        factura = self.facturar(orden)
        self.assertAlmostEqual(factura.amount_total, total, places=2)
        self.assertAlmostEqual(factura.dcasa_envio_signed, monto_envio, places=2, msg='el envío queda aparte')
        Mov = self.env['dcasa.efectivo.movimiento'].with_user(self.caja)
        entrega = self.salida(orden)
        if pago == 'completo':
            self.pagar(factura)
            esp['caja'] = total
        elif pago == 'abono':
            self.pagar(factura, 120.0)
            self.pagar(factura, total - 120.0)
            esp['caja'] = total
        elif pago == 'a_medias':
            self.pagar(factura, 60.0)
            esp['caja'] = 60.0
        elif pago == 'cod_efectivo':
            Mov._registrar(entrega, 'cobrado', total)
            Mov._registrar(entrega, 'entregado', total)
            self.pagar(factura)
            esp['caja'] = total
        elif pago == 'cod_parcial':
            Mov._registrar(entrega, 'cobrado', 100.0)
            Mov._registrar(entrega, 'entregado', 60.0)
            self.pagar(factura, 60.0)
            esp['caja'] = 60.0
            esp['rendir'] = 40.0
        elif pago == 'cod_sin_rendir':
            Mov._registrar(entrega, 'cobrado', total)
            esp['rendir'] = total
        if post in ('dev_parcial', 'dev_total'):
            cant = {self.producto: 1.0} if post == 'dev_parcial' else None
            asistente = self.reembolsar(orden, cantidades=cant)
            if cod:
                with self.assertRaises(UserError):
                    asistente.action_confirmar()          # con efectivo del chofer anotado no se reembolsa a ciegas
            else:
                asistente.action_confirmar()
                if post == 'dev_parcial':
                    esp.update(ventas=100.0, itbms=7.0, stock=esp['stock'] + 1.0)
                else:
                    esp.update(ventas=0.0, itbms=0.0, envio=0.0, stock=esp['stock'] + 2.0)
        elif post == 'cancelar':
            asistente = self.cancelar(self.gerencia, orden)
            if cod:
                with self.assertRaises(UserError):
                    asistente.action_confirmar()
            else:
                asistente.action_confirmar()
                esp.update(ventas=0.0, itbms=0.0, envio=0.0)
        elif post == 'duplicado':
            with self.assertRaises(UserError):         # cobrar de más o dos veces: se rechaza
                self.pagar_asistente(orden, monto=total + 10.0).action_confirmar()
        # El saldo del cliente: lo que dice su cuenta por cobrar es lo que dicen sus facturas.
        docs = (orden.invoice_ids | orden.invoice_ids.reversal_move_ids).filtered(lambda m: m.state == 'posted')
        self.env.flush_all()
        self.assertAlmostEqual(self.por_cobrar_del_cliente(orden), sum(docs.mapped('amount_residual_signed')),
                               places=2, msg='saldo del cliente = facturas pendientes')
        return esp

    def test_decenas_de_escenarios_y_los_invariantes(self):
        combos = [(c, e, p, o) for c, e, p, o in product((False, True), ENVIOS, PAGOS, POSTS)
                  if not (p.startswith('cod') and e == 'retiro')]
        self.assertGreaterEqual(len(combos), 100)
        antes_medida = self.medida()
        antes_pagos, antes_libro = self.pagos_netos(), self.libro()
        antes_stock = self.existencias_internas()
        antes_cuadre = {ln['codigo']: ln['dif'] for ln in self.env['dcasa.cuadre']._cuadre(self.hoy, self.hoy)}
        total = {'ventas': 0.0, 'envio': 0.0, 'itbms': 0.0, 'caja': 0.0, 'rendir': 0.0, 'stock': 0.0}
        n = 0
        for con_cuenta in (False, True):
            if con_cuenta:
                self.company._dcasa_envio_por_pagar_poner(self.cuenta, self.chofer_pago, self.diario_pago)
            parte = {k: 0.0 for k in total}
            for cuenta, envio, pago, post in combos:
                if cuenta != con_cuenta:
                    continue
                n += 1
                with self.subTest(cuenta=con_cuenta, envio=envio, pago=pago, post=post):
                    with self.env.cr.savepoint():
                        esp = self.escenario(n, envio, pago, post)
                    for k in total:
                        parte[k] += esp[k]
            for k in total:
                total[k] += parte[k]
        ahora = self.medida()
        self.assertAlmostEqual(ahora['sin_itbms'] - antes_medida['sin_itbms'], total['ventas'], places=2,
                               msg='Ventas del Inicio = productos de las facturas, SIN envío')
        self.assertAlmostEqual(ahora['envios'] - antes_medida['envios'], total['envio'], places=2,
                               msg='el envío cobrado queda aparte')
        self.assertAlmostEqual(ahora['itbms'] - antes_medida['itbms'], total['itbms'], places=2)
        self.assertAlmostEqual(self.pagos_netos() - antes_pagos, total['caja'], places=2, msg='caja = pagos')
        self.assertAlmostEqual(self.libro() - antes_libro, total['rendir'], places=2, msg='por rendir = choferes')
        self.assertAlmostEqual(self.existencias_internas() - antes_stock, total['stock'], places=2,
                               msg='inventario = salidas y devoluciones')
        # Los invariantes del módulo de cuadre: nada se desvía de lo que había antes.
        for ln in self.env['dcasa.cuadre']._cuadre(self.hoy, self.hoy):
            with self.subTest(cuadre=ln['codigo']):
                self.assertAlmostEqual(ln['dif'], antes_cuadre.get(ln['codigo'], 0.0), places=2,
                                       msg=f"{ln['nombre']}: {ln['detalle']}")
        # Le pagamos a los choferes lo que se les debe y la cuenta del envío por pagar queda en lo que dice el libro.
        pendientes = self.env['dcasa.envio.por.pagar'].search([('estado', '=', 'por_pagar')])
        pagados = 0
        for registro in pendientes.with_user(self.contadora):
            try:
                with self.env.cr.savepoint():
                    registro._pagar()
                pagados += 1
            except UserError:
                pass                     # la factura cambió: lo decide la contadora (pendiente documentado)
        self.assertGreater(pagados, 0)
        for ln in self.env['dcasa.cuadre']._cuadre(self.hoy, self.hoy):
            if ln['codigo'] in ('asientos', 'envios', 'ventas_conta', 'ventas_inicio', 'itbms'):
                self.assertAlmostEqual(ln['dif'], antes_cuadre.get(ln['codigo'], 0.0), places=2, msg=ln['nombre'])


def crear_contadora(env):
    from odoo.addons.dcasa_base.tests.test_roles import crear_usuario
    usuario = crear_usuario(env, 'cuadre_contadora', 'dcasa_base.group_gerencia')
    return usuario
