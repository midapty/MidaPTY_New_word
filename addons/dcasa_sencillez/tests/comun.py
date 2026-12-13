# ruff: noqa: E501
"""Lo común de las pruebas de «Devolver o cambiar» y «Anular o corregir»: pedidos reales con contabilidad, pagos, entregas y
existencias de verdad. Un pedido de 2 × $100 + ITBMS 7 % + $5 de envío = $219.00. Todas las cifras son DE PRUEBA."""
from datetime import timedelta

from odoo import Command, fields
from odoo.addons.dcasa_pedidos.tests.comun_acciones import TOTAL, AccionesComun

__all__ = ['SencillezComun', 'TOTAL']


class SencillezComun(AccionesComun):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.otro = cls.env['product.product'].create({
            'name': 'Jabón de prueba (cambio)', 'type': 'consu', 'is_storable': True, 'list_price': 50.0,
            'standard_price': 20.0, 'invoice_policy': 'order', 'taxes_id': [Command.set(cls.itbms.ids)]})
        cls.env['stock.quant']._update_available_quantity(cls.otro, cls.ubicacion, 10.0)
        cls.hoy = fields.Date.context_today(cls.env.user)
        cls.motivo = cls.env.ref('dcasa_sencillez.motivo_distinto')

    def setUp(self):
        super().setUp()
        # El existente de las pruebas se pone con ``_update_available_quantity`` (sin movimiento): el cuadre de inventario
        # lo marca siempre. Lo que importa es que NO cambie con lo que hacen estas pantallas.
        self.inventario_base = {ln['codigo']: ln['dif'] for ln in self._lineas_cuadre()}.get('inventario')

    # --- Asistentes ----------------------------------------------------------------------------------------------

    def devolver_wizard(self, orden, usuario=None, productos=None, **valores):
        """El asistente «Devolver o cambiar»; ``productos`` = ``{producto: cantidad}`` (o ``'todo'``)."""
        valores.setdefault('motivo_id', self.motivo.id)
        asistente = self.env['dcasa.devolver.cambiar'].with_user(usuario or self.gerencia).with_context(
            default_order_id=orden.id).create(dict(valores, order_id=orden.id))
        if productos == 'todo':
            asistente.action_todo()
        elif productos:
            for linea in asistente.linea_ids:
                cantidad = productos.get(linea.producto_id, 0.0)
                if cantidad:
                    linea.write({'devolver': True, 'cantidad': cantidad})
        return asistente

    def cambio_wizard(self, orden, devuelve, se_lleva, **valores):
        """Un cambio: ``devuelve`` y ``se_lleva`` son ``{producto: cantidad}``."""
        valores['resultado'] = 'cambio'
        valores['cambio_ids'] = [Command.create({'product_id': p.id, 'cantidad': c}) for p, c in se_lleva.items()]
        return self.devolver_wizard(orden, productos=devuelve, **valores)

    def anular_wizard(self, orden, usuario=None, **valores):
        valores.setdefault('nota', 'Prueba de anulación')
        return self.env['dcasa.anular.corregir'].with_user(usuario or self.gerencia).with_context(
            default_order_id=orden.id).create(dict(valores, order_id=orden.id))

    # --- Lecturas ------------------------------------------------------------------------------------------------

    def ventas_netas(self, cliente):
        """Lo que cuentan las ventas del panel (sin envío) de un cliente: facturas menos notas de crédito."""
        movs = self.env['account.move'].sudo().search([
            ('partner_id', '=', cliente.commercial_partner_id.id), ('state', '=', 'posted'),
            ('move_type', 'in', ('out_invoice', 'out_refund'))])
        return round(sum(movs._dcasa_neto_sin_envio_signed().values()), 2)

    def stock_de(self, producto):
        return self.env['stock.quant']._get_available_quantity(producto, self.ubicacion)

    def _lineas_cuadre(self):
        self.env.flush_all()
        return self.env['dcasa.cuadre']._cuadre(self.hoy - timedelta(days=1), self.hoy + timedelta(days=1))

    def cuadre(self):
        """Las líneas del cuadre contable de hoy que NO cuadran. En inventario cuenta solo lo que CAMBIÓ desde que empezó la
        prueba (el existente de partida se pone sin movimiento)."""
        malas = []
        for ln in self._lineas_cuadre():
            if ln['codigo'] == 'inventario':
                if ln['dif'] != self.inventario_base:
                    malas.append(ln)
            elif not ln['ok']:
                malas.append(ln)
        return malas
