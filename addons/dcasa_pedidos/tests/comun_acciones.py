"""Lo común de las pruebas de los botones seguros: contabilidad, pagos, entregas y existencias de verdad (sin atajos),
una persona de cada rol (Vendedora, Caja, Gerencia) y el administrador. Un pedido de 2 × $100 + ITBMS 7 % + $5 de envío
= $219.00. Todas las cifras son DE PRUEBA."""
from contextlib import contextmanager
from unittest.mock import patch

from odoo import fields
from odoo.addons.dcasa_base.tests.test_roles import crear_usuario

from .test_estado_pedidos import TOTAL, Comun

__all__ = ['AccionesComun', 'TOTAL']


class AccionesComun(Comun):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.vendedora = crear_usuario(env, 'pedc_vendedora', 'dcasa_base.group_vendedora')
        cls.caja = crear_usuario(env, 'pedc_caja', 'dcasa_base.group_caja')
        cls.gerencia = crear_usuario(env, 'pedc_gerencia', 'dcasa_base.group_gerencia')
        cls.admin = env.ref('base.user_admin')
        cls.banco = env['account.journal'].search([('type', '=', 'bank'), ('company_id', '=', cls.company.id)], limit=1)
        cls.efectivo = env['account.journal'].search(
            [('type', '=', 'cash'), ('company_id', '=', cls.company.id)], limit=1)

    # --- Pedidos -----------------------------------------------------------------------------------------------

    def mostrador(self, cantidad=2):
        """Un pedido de mostrador confirmado (sin pasarela)."""
        orden = self.pedido(cantidad=cantidad)
        orden.website_id = False
        orden.action_confirm()
        return orden

    def facturada(self, orden=None, pagada=False, monto=None):
        orden = orden or self.mostrador()
        factura = self.facturar(orden)
        if pagada or monto:
            self.pagar(factura, monto)
        return orden, factura

    def entregada(self, orden):
        self.despachar(self.salida(orden))
        return orden

    def fe_viva(self, factura, estado='autorizado'):
        """Le pone a la factura un documento electrónico vivo ante la DGI."""
        tipo = self.env['dcasa.fe.documento']._fields['tipo_documento'].selection
        return self.env['dcasa.fe.documento'].sudo().create({
            'move_id': factura.id, 'company_id': factura.company_id.id, 'tipo_documento': tipo[0][0],
            'estado': estado, 'punto': '001', 'numero': '0000000001'})

    # --- Asistentes ----------------------------------------------------------------------------------------------

    def asistente(self, modelo, usuario, orden, **valores):
        valores.setdefault('motivo', 'Motivo de prueba')
        return self.env[modelo].with_user(usuario).with_context(default_order_id=orden.id).create(
            dict(valores, order_id=orden.id))

    def cancelar(self, usuario, orden, **valores):
        return self.asistente('dcasa.pedido.cancelar', usuario, orden, **valores)

    def reembolsar(self, orden, usuario=None, cantidades=None, **valores):
        """El asistente de reembolsar; ``cantidades`` = ``{producto: cantidad}`` (el resto queda en cero)."""
        asistente = self.asistente('dcasa.pedido.reembolsar', usuario or self.gerencia, orden, **valores)
        if cantidades is not None:
            for linea in asistente.linea_ids:
                linea.cantidad = cantidades.get(linea.producto_id, 0.0)
        return asistente

    def devolver(self, orden, usuario=None, **valores):
        return self.asistente('dcasa.pedido.devolver', usuario or self.vendedora, orden, **valores)

    def pagar_asistente(self, orden, usuario=None, **valores):
        valores.setdefault('diario_id', self.efectivo.id)
        return self.asistente('dcasa.pedido.pagar', usuario or self.caja, orden, **valores)

    # --- Lecturas ------------------------------------------------------------------------------------------------

    def por_cobrar_del_cliente(self, orden):
        """Lo que queda en la cuenta por cobrar del cliente (apuntes publicados): 0 cuando todo cuadra."""
        lineas = self.env['account.move.line'].sudo().search([
            ('partner_id', '=', orden.partner_id.commercial_partner_id.id), ('parent_state', '=', 'posted'),
            ('account_id.account_type', '=', 'asset_receivable')])
        return round(sum(lineas.mapped('balance')), 2)

    def dinero_neto(self, diario=None):
        """Lo que entró menos lo que salió, sumando los pagos publicados de clientes (cada cobro o devolución es un
        pago de verdad en contabilidad)."""
        pagos = self.env['account.payment'].sudo().search([
            ('partner_type', '=', 'customer'), ('state', 'in', ('in_process', 'paid'))])
        entra = sum(pagos.filtered(lambda p: p.payment_type == 'inbound').mapped('amount'))
        sale = sum(pagos.filtered(lambda p: p.payment_type == 'outbound').mapped('amount'))
        return round(entra - sale, 2)

    def existencias(self):
        return self.env['stock.quant']._get_available_quantity(self.producto, self.ubicacion)

    def notas(self, orden):
        return (orden.invoice_ids | orden.invoice_ids.reversal_move_ids).filtered(
            lambda m: m.move_type == 'out_refund')

    def mensajes(self, orden):
        return ' '.join(str(m.body) for m in orden.message_ids)

    @contextmanager
    def espiar_consultas(self):
        """Todas las consultas SQL que corren dentro del bloque (para ver el ``FOR UPDATE``)."""
        vistas = []
        original = type(self.env.cr).execute

        def espia(cursor, query, *args, **kwargs):
            vistas.append(str(query))
            return original(cursor, query, *args, **kwargs)

        with patch.object(type(self.env.cr), 'execute', espia):
            yield vistas

    def efectivo_en_libro(self, orden, monto=50.0):
        """Anota efectivo cobrado en el libro de la entrega (directo en el libro: la entrega ya tiene chofer)."""
        return self._libro().create({
            'picking_id': self.salida(orden).id, 'transportista_id': self._chofer().id, 'tipo': 'cobrado',
            'monto': monto, 'registro_id': self.env.user.id, 'fecha': fields.Datetime.now()})

    def corregir_efectivo(self, original):
        """El asiento contrario del libro (mismo monto en negativo)."""
        return self._libro().create({
            'picking_id': original.picking_id.id, 'transportista_id': original.transportista_id.id, 'tipo': 'cobrado',
            'monto': -original.monto, 'reversa_id': original.id, 'registro_id': self.env.user.id,
            'fecha': fields.Datetime.now()})

    def _libro(self):
        return self.env['dcasa.efectivo.movimiento'].sudo()

    def _chofer(self):
        return self.env['dcasa.transportista'].sudo().search([], limit=1) or \
            self.env['dcasa.transportista'].sudo().create({'name': 'Chofer de prueba'})

    def lineas_de(self, factura):
        return factura.invoice_line_ids.filtered(lambda ln: ln.display_type == 'product')

    def linea_producto(self, factura):
        return self.lineas_de(factura).filtered(lambda ln: ln.product_id == self.producto)
