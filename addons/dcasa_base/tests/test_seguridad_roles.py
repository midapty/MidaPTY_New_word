"""Lo que la auditoría de seguridad del 2026-12-12 encontró abierto para la Vendedora y Caja, ya cerrado, con personas
de verdad de cada rol (no el administrador):

* A1: las órdenes de compra (lo que cobra el proveedor) y el precio y valor de los movimientos de inventario.
* M1: los datos del producto que la Vendedora puede escribir (lista blanca).
* M2: los archivos de una factura o un cobro ya publicados.
* M3: las cuentas bancarias de los contactos.

Y lo contrario: recibir mercancía, entregar, devolver, vender y facturar siguen andando para esos roles.
Reglas: security/dcasa_reglas_compras.xml; modelos: product.py, costos_cerrados.py, adjuntos_publicados.py.
"""
from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .test_permisos_contables import PermisosContablesCommon
from .test_roles import crear_usuario


class SeguridadRolesComun(PermisosContablesCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.compras = crear_usuario(env, 'seg_compras', 'purchase.group_purchase_user')
        cls.bodega = crear_usuario(env, 'seg_bodega', 'stock.group_stock_user')
        cls.sin_rol = crear_usuario(env, 'seg_sin_rol')
        cls.mercaderia = env['product.product'].create({
            'name': 'Mueble seguridad roles', 'is_storable': True, 'list_price': 90.0, 'standard_price': 40.0})
        cls.almacen = env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.compra = cls._comprar(cls.gerencia, 5, 3.33)

    @classmethod
    def _comprar(cls, usuario, cantidad, precio):
        return cls.env['purchase.order'].with_user(usuario).create({
            'partner_id': cls.proveedor.id, 'date_planned': fields.Datetime.now(),
            'order_line': [Command.create({
                'product_id': cls.mercaderia.id, 'product_qty': cantidad, 'price_unit': precio})]})


@tagged('post_install', '-at_install')
class TestComprasCerradas(SeguridadRolesComun):
    """A1. Un proveedor, su precio y sus compras no los ve ni los cambia quien vende."""

    def test_la_vendedora_y_caja_no_ven_ni_tocan_las_compras(self):
        for usuario in (self.vendedora, self.cajero, self.bodega):
            for registros, etiqueta in ((self.compra, 'orden de compra'), (self.compra.order_line, 'línea de compra')):
                with self.subTest(f'{usuario.login} {etiqueta}'):
                    self._cerrado(registros, usuario, etiqueta)

    def test_un_empleado_sin_rol_no_tiene_ni_permiso_de_leer_compras(self):
        for registros in (self.compra, self.compra.order_line):
            with self.assertRaises(AccessError):
                registros.with_user(self.sin_rol).read(['id'])

    def test_no_pueden_cambiar_el_precio_ni_confirmar_ni_cancelar(self):
        for usuario in (self.vendedora, self.cajero):
            with self.subTest(usuario.login):
                compra = self.compra.with_user(usuario)
                with self.assertRaises(AccessError):
                    compra.order_line.write({'price_unit': 0.01})
                with self.assertRaises(AccessError):
                    compra.button_confirm()
                with self.assertRaises(AccessError):
                    compra.button_cancel()
                with self.assertRaises(AccessError):
                    compra.write({'partner_ref': 'X'})
                with self.assertRaises(AccessError):
                    self.env['purchase.order'].with_user(usuario).create({'partner_id': self.proveedor.id})
        self.assertEqual(self.compra.order_line.price_unit, 3.33)
        self.assertEqual(self.compra.state, 'draft')

    def test_quien_compra_o_lleva_la_contabilidad_sigue_viendo_y_haciendo_todo(self):
        for usuario in (self.gerencia, self.compras, self.contador, self.gerente_contable, self.admin):
            with self.subTest(usuario.login):
                compra = self.compra.with_user(usuario)
                self.assertEqual(compra.search([('id', '=', self.compra.id)]), compra)
                self.assertEqual(compra.order_line.price_unit, 3.33)
                self.assertEqual(compra.order_line.with_user(usuario).search_count(
                    [('id', 'in', self.compra.order_line.ids)]), 1)
        compra = self._comprar(self.compras, 2, 1.5)
        compra.button_confirm()
        self.assertEqual(compra.state, 'purchase')
        compra.button_cancel()
        self.assertEqual(compra.state, 'cancel')

    def test_el_precio_y_el_valor_de_un_movimiento_se_niegan_por_rpc(self):
        self.compra.button_confirm()
        movimiento = self.compra.picking_ids.move_ids
        self.assertEqual(movimiento.price_unit, 3.33, 'el dato existe: es lo que cobra el proveedor')
        for usuario in (self.vendedora, self.cajero, self.bodega):
            with self.subTest(usuario.login):
                propio = movimiento.with_user(usuario)
                for campo in ('price_unit', 'value'):
                    if campo not in movimiento._fields:
                        continue
                    with self.assertRaises(AccessError, msg=campo):
                        propio.read([campo])
                    with self.assertRaises(AccessError, msg=campo):
                        propio.search_read([('id', '=', movimiento.id)], [campo])
                    self.assertNotIn(campo, propio.fields_get())
                with self.assertRaises(AccessError):
                    propio.search([('price_unit', '>', 0)])
                # Lo demás del movimiento sí se lee (la recepción lo necesita).
                self.assertEqual(propio.read(['product_id', 'product_uom_qty'])[0]['product_uom_qty'], 5)
        for usuario in (self.gerencia, self.compras, self.contador, self.admin):
            with self.subTest(usuario.login):
                self.assertEqual(movimiento.with_user(usuario).read(['price_unit'])[0]['price_unit'], 3.33)

    def test_recibir_la_compra_y_devolverla(self):
        """Quien recibe en bodega (Vendedora, Caja o solo Inventario) valida la recepción y la devuelve sin ver el
        precio del proveedor."""
        for usuario in (self.vendedora, self.cajero, self.bodega):
            with self.subTest(usuario.login):
                compra = self._comprar(self.gerencia, 4, 2.5)
                compra.button_confirm()
                recepcion = compra.picking_ids.with_user(usuario)
                recepcion.move_ids.quantity = 4
                recepcion.move_ids.picked = True
                recepcion.button_validate()
                self.assertEqual(recepcion.state, 'done')
                # La pantalla de la recepción lee el movimiento y la línea de compra de donde viene.
                datos = recepcion.web_read({'name': {}, 'move_ids': {'fields': {
                    'product_id': {}, 'quantity': {}, 'purchase_line_id': {'fields': {'display_name': {}}}}}})
                self.assertEqual(datos[0]['move_ids'][0]['quantity'], 4)
                # Devolver al proveedor.
                asistente = self.env['stock.return.picking'].with_user(usuario).with_context(
                    active_id=recepcion.id, active_ids=recepcion.ids, active_model='stock.picking').create({})
                asistente.product_return_moves.quantity = 4
                devolucion = self.env['stock.picking'].browse(asistente.action_create_returns()['res_id'])
                devolucion = devolucion.with_user(usuario)
                devolucion.move_ids.quantity = 4
                devolucion.move_ids.picked = True
                devolucion.button_validate()
                self.assertEqual(devolucion.state, 'done')

    def test_entregar_y_devolver_una_venta(self):
        self.env['stock.quant']._update_available_quantity(self.mercaderia, self.almacen.lot_stock_id, 20)
        for usuario in (self.vendedora, self.cajero):
            with self.subTest(usuario.login):
                orden = self.env['sale.order'].with_user(usuario).create({
                    'partner_id': self.cliente.id,
                    'order_line': [Command.create({'product_id': self.mercaderia.id, 'product_uom_qty': 2})]})
                orden.action_confirm()
                entrega = orden.picking_ids.with_user(usuario)
                entrega.move_ids.quantity = 2
                entrega.move_ids.picked = True
                entrega.button_validate()
                self.assertEqual(entrega.state, 'done')
                asistente = self.env['stock.return.picking'].with_user(usuario).with_context(
                    active_id=entrega.id, active_ids=entrega.ids, active_model='stock.picking').create({})
                asistente.product_return_moves.quantity = 2
                devolucion = self.env['stock.picking'].browse(asistente.action_create_returns()['res_id'])
                devolucion = devolucion.with_user(usuario)
                devolucion.move_ids.quantity = 2
                devolucion.move_ids.picked = True
                devolucion.button_validate()
                self.assertEqual(devolucion.state, 'done')


@tagged('post_install', '-at_install')
class TestProductoListaBlanca(SeguridadRolesComun):
    """M1. La Vendedora escribe nombre, descripción, fotos y la etiqueta; lo demás es de Gerencia."""

    PROHIBIDOS = {
        'active': False, 'website_published': False, 'sale_ok': False, 'purchase_ok': False,
        'default_code': 'ZZ-1', 'weight': 9.0, 'volume': 2.0, 'type': 'service',
        'categ_id': None, 'taxes_id': [Command.clear()], 'list_price': 1.0, 'standard_price': 1.0,
        'description_purchase': 'costo escondido',
    }
    PERMITIDOS = {'name': 'MUEBLE CON OTRO NOMBRE', 'description': 'Texto largo', 'description_sale': 'Texto de venta'}

    def setUp(self):
        super().setUp()
        self.plantilla = self.mercaderia.product_tmpl_id

    def test_la_vendedora_y_caja_cambian_lo_permitido(self):
        for usuario in (self.vendedora, self.cajero):
            with self.subTest(usuario.login):
                plantilla = self.plantilla.with_user(usuario)
                for campo, valor in self.PERMITIDOS.items():
                    plantilla.write({campo: valor})
                    self.assertIn(valor, str(self.plantilla[campo]))
                plantilla.write({'barcode': f'ETQ-{usuario.id}'})  # el Escáner de bodega pega etiquetas
                self.assertEqual(self.mercaderia.barcode, f'ETQ-{usuario.id}')
                plantilla.write({'barcode': False})
                self.mercaderia.with_user(usuario).write({'description_sale': 'Desde la variante'})

    def test_la_vendedora_y_caja_no_cambian_lo_demas(self):
        categoria = self.env['product.category'].create({'name': 'Otra categoría de prueba'})
        for usuario in (self.vendedora, self.cajero):
            for campo, valor in self.PROHIBIDOS.items():
                nuevo = categoria.id if campo == 'categ_id' else valor
                for modelo, registro in (('plantilla', self.plantilla), ('variante', self.mercaderia)):
                    if campo in ('type', 'taxes_id', 'purchase_ok', 'categ_id', 'website_published', 'weight',
                                 'volume', 'description_purchase') and modelo == 'variante' \
                            and campo not in registro._fields:
                        continue
                    if campo not in registro._fields:
                        continue
                    with self.subTest(usuario.login, modelo=modelo, campo=campo):
                        with self.assertRaises(AccessError):
                            registro.with_user(usuario).write({campo: nuevo})
        self.assertTrue(self.plantilla.active)
        self.assertEqual(self.plantilla.list_price, 90.0)

    def test_dos_campos_permitidos_con_uno_prohibido_no_se_guardan(self):
        with self.assertRaises(AccessError):
            self.plantilla.with_user(self.vendedora).write({'name': 'CAMBIO', 'active': False})
        self.assertNotEqual(self.plantilla.name, 'CAMBIO')

    def test_gerencia_y_el_administrador_cambian_todo(self):
        for usuario in (self.gerencia, self.admin):
            with self.subTest(usuario.login):
                plantilla = self.plantilla.with_user(usuario)
                plantilla.write({'weight': 3.0, 'default_code': f'G-{usuario.id}', 'sale_ok': False})
                plantilla.write({'sale_ok': True, 'active': False})
                plantilla.write({'active': True})
                self.assertEqual(self.plantilla.weight, 3.0)

    def test_la_foto_la_cambian_la_vendedora_y_quien_es_de_marketing(self):
        imagen = ('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')
        self.plantilla.with_user(self.vendedora).write({'image_1920': imagen})
        self.assertTrue(self.plantilla.image_1920)


@tagged('post_install', '-at_install')
class TestAdjuntosPublicados(SeguridadRolesComun):
    """M2. El PDF y los comprobantes de una factura o un cobro publicados los cambia solo Gerencia."""

    def _adjuntar(self, registro, nombre='factura.pdf'):
        return self.env['ir.attachment'].create({
            'name': nombre, 'res_model': registro._name, 'res_id': registro.id, 'raw': b'%PDF-1.4 original',
            'mimetype': 'application/pdf'})

    def test_factura_publicada_la_vendedora_y_caja_no_cambian_ni_borran_el_adjunto(self):
        factura = self.factura_cliente  # publicada, a nombre de la vendedora; la Caja ve todas
        self.assertEqual(factura.state, 'posted')
        for usuario in (self.vendedora, self.cajero):
            adjunto = self._adjuntar(factura)
            with self.subTest(usuario.login):
                propio = adjunto.with_user(usuario)
                self.assertEqual(propio.raw, b'%PDF-1.4 original', 'verlo y bajarlo sí')
                with self.assertRaises(AccessError):
                    propio.write({'raw': b'cambiado'})
                with self.assertRaises(AccessError):
                    propio.write({'name': 'otro.pdf'})
                with self.assertRaises(AccessError):
                    propio.write({'res_id': self.factura_de_otra.id})
                with self.assertRaises(AccessError):
                    propio.unlink()
                self.assertEqual(adjunto.raw, b'%PDF-1.4 original')
                self.assertTrue(adjunto.exists())

    def test_gerencia_el_administrador_y_el_sistema_si_pueden(self):
        factura = self.factura_cliente
        for usuario in (self.gerencia, self.admin):
            adjunto = self._adjuntar(factura)
            with self.subTest(usuario.login):
                adjunto.with_user(usuario).write({'name': 'corregido.pdf'})
                adjunto.with_user(usuario).unlink()
        adjunto = self._adjuntar(factura)
        adjunto.write({'raw': b'el sistema regenera el PDF'})
        adjunto.unlink()

    def test_un_borrador_sigue_siendo_de_quien_lo_trabaja(self):
        borrador = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.cliente.id, 'invoice_user_id': self.vendedora.id,
            'invoice_line_ids': [Command.create({'product_id': self.producto.id, 'quantity': 1, 'price_unit': 5})]})
        adjunto = self._adjuntar(borrador)
        adjunto.with_user(self.vendedora).write({'name': 'mi borrador.pdf'})
        adjunto.with_user(self.vendedora).unlink()

    def test_subir_un_adjunto_nuevo_y_los_de_otros_documentos_siguen_igual(self):
        nuevo = self.env['ir.attachment'].with_user(self.cajero).create({
            'name': 'comprobante.png', 'res_model': 'account.move', 'res_id': self.factura_cliente.id,
            'raw': b'png', 'mimetype': 'image/png'})
        self.assertTrue(nuevo.exists())
        del_cliente = self._adjuntar(self.cliente, 'nota.txt')
        del_cliente.with_user(self.vendedora).write({'name': 'nota 2.txt'})
        del_cliente.with_user(self.vendedora).unlink()

    def test_un_cobro_publicado_solo_lo_cambia_gerencia(self):
        pago = self.cobro_cliente
        self.assertNotEqual(pago.state, 'draft')
        adjunto = self._adjuntar(pago, 'comprobante.jpg')
        with self.assertRaises(AccessError):
            adjunto.with_user(self.cajero).write({'raw': b'otro'})
        with self.assertRaises(AccessError):
            adjunto.with_user(self.cajero).unlink()
        adjunto.with_user(self.gerencia).unlink()

    def test_un_documento_electronico_publicado_solo_lo_cambia_gerencia(self):
        if 'dcasa.fe.documento' not in self.env:
            self.skipTest('dcasa_fe_pa no está instalado')
        documento = self.env['dcasa.fe.documento'].search([('estado', '!=', 'borrador')], limit=1)
        if not documento:
            documento = self.env['dcasa.fe.documento'].create({
                'move_id': self.factura_cliente.id, 'company_id': self.company.id, 'tipo_documento': '01',
                'estado': 'autorizado'})
        adjunto = self._adjuntar(documento, 'fe.xml')
        with self.assertRaisesRegex(AccessError, 'documento ya publicado'):
            adjunto.with_user(self.cajero).write({'raw': b'x'})
        with self.assertRaisesRegex(AccessError, 'documento ya publicado'):
            adjunto.with_user(self.vendedora).unlink()
        adjunto.unlink()  # el sistema (sudo) sí

    def test_enviar_la_factura_sigue_andando_para_la_vendedora(self):
        """Enviar o imprimir crea el PDF por dentro (con sudo): no choca con el cierre."""
        factura = self.factura_cliente.with_user(self.vendedora)
        wizard = self.env['account.move.send.wizard'].with_user(self.vendedora).with_context(
            active_model='account.move', active_ids=factura.ids).create({'move_id': factura.id})
        self.assertTrue(wizard)


@tagged('post_install', '-at_install')
class TestCuentasBancarias(SeguridadRolesComun):
    """M3. Las cuentas de choferes y proveedores son datos de pago: Caja, contabilidad, Gerencia y administradores."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        banco = cls.env['res.bank'].create({'name': 'Banco de prueba seguridad'})
        cls.cuenta_chofer = cls.env['res.partner.bank'].create({
            'acc_number': '0123456789', 'partner_id': cls.proveedor.id, 'bank_id': banco.id})
        cls.cuenta_empresa = cls.env['res.partner.bank'].create({
            'acc_number': '9876543210', 'partner_id': cls.company.partner_id.id, 'bank_id': banco.id})

    def test_ven_las_cuentas_de_los_contactos_caja_contabilidad_gerencia_y_administradores(self):
        for usuario in (self.cajero, self.contador, self.gerente_contable, self.lector, self.gerencia, self.admin):
            with self.subTest(usuario.login):
                cuenta = self.cuenta_chofer.with_user(usuario)
                self.assertEqual(cuenta.search([('id', '=', cuenta.id)]), cuenta)
                self.assertEqual(cuenta.read(['acc_number'])[0]['acc_number'], '0123456789')

    def test_la_vendedora_y_el_resto_no_ven_las_cuentas_de_los_contactos(self):
        for usuario in (self.vendedora, self.bodega, self.compras, self.sin_rol):
            with self.subTest(usuario.login):
                self._cerrado(self.cuenta_chofer, usuario, 'cuenta bancaria de un contacto')

    def test_la_cuenta_de_la_propia_empresa_se_ve_para_facturar(self):
        for usuario in (self.vendedora, self.cajero):
            with self.subTest(usuario.login):
                cuenta = self.cuenta_empresa.with_user(usuario)
                self.assertEqual(cuenta.search([('id', '=', cuenta.id)]), cuenta)

    def test_la_vendedora_factura_con_la_cuenta_de_la_empresa(self):
        self.cuenta_empresa.allow_out_payment = True
        self.company.partner_id.bank_ids = self.cuenta_empresa
        factura = self.env['account.move'].with_user(self.vendedora).sudo().create({
            'move_type': 'out_invoice', 'partner_id': self.cliente.id, 'invoice_user_id': self.vendedora.id,
            'invoice_date': fields.Date.today(),
            'invoice_line_ids': [Command.create({'product_id': self.producto.id, 'quantity': 1, 'price_unit': 10})]})
        factura.with_user(self.vendedora).action_post()
        self.assertEqual(factura.state, 'posted')
