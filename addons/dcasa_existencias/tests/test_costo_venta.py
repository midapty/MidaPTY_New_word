"""Costo al recibir una compra, venta sin existencias y la portada del primer día."""
from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .comun import BodegaComun


@tagged('post_install', '-at_install')
class TestCostoAlRecibir(BodegaComun):

    def _compra(self, producto, cantidad, precio):
        orden = self.env['purchase.order'].create({
            'partner_id': self.proveedor.id,
            'order_line': [Command.create({'product_id': producto.id, 'product_qty': cantidad, 'price_unit': precio})]})
        orden.button_confirm()
        recepcion = orden.picking_ids
        recepcion.move_ids.quantity = cantidad
        recepcion.button_validate()
        return orden

    def _nuevo(self, nombre, costo=0.0):
        return self.env['product.product'].create({
            'name': nombre, 'is_storable': True, 'standard_price': costo, 'list_price': 30,
            'seller_ids': [Command.create({'partner_id': self.proveedor.id, 'price': 11.0})]})

    def test_estandar_llena_el_costo_si_estaba_vacio(self):
        p = self._nuevo('ZZ COSTO VACIO')
        self.assertEqual(self.config.politica_costo, 'estandar', 'de fábrica: como Odoo')
        self._compra(p, 10, 11.0)
        self.assertEqual(p.standard_price, 11.0)
        self.assertEqual(p.qty_available, 10)
        self.assertAlmostEqual(p.total_value, 110.0, msg='lo recibido ya no vale $0')
        self.assertTrue(p.product_tmpl_id.message_ids.filtered(
            lambda m: 'Costo puesto desde la compra' in (m.body or '')))

    def test_estandar_no_pisa_un_costo_ya_puesto(self):
        p = self._nuevo('ZZ COSTO PUESTO', costo=8.0)
        self._compra(p, 5, 11.0)
        self.assertEqual(p.standard_price, 8.0)

    def test_promedio_mezcla_lo_que_habia_con_lo_recibido(self):
        self.config.politica_costo = 'promedio'
        p = self._nuevo('ZZ COSTO PROMEDIO', costo=10.0)
        self.env['stock.quant']._update_available_quantity(p, self.ubicacion, 10)
        self._compra(p, 10, 20.0)
        self.assertAlmostEqual(p.standard_price, 15.0)

    def test_promedio_sin_costo_previo_usa_el_precio_de_la_compra(self):
        self.config.politica_costo = 'promedio'
        p = self._nuevo('ZZ PROMEDIO SIN COSTO')
        self.env['stock.quant']._update_available_quantity(p, self.ubicacion, 5)
        self._compra(p, 5, 12.0)
        self.assertAlmostEqual(p.standard_price, 12.0)

    def test_una_recepcion_sin_orden_de_compra_no_toca_el_costo(self):
        p = self._nuevo('ZZ SIN ORDEN')
        proveedores = self.env.ref('stock.stock_location_suppliers')
        rec = self.env['stock.picking'].create({
            'picking_type_id': self.almacen.in_type_id.id, 'location_id': proveedores.id,
            'location_dest_id': self.ubicacion.id,
            'move_ids': [Command.create({'product_id': p.id, 'product_uom_qty': 3, 'price_unit': 9,
                                         'location_id': proveedores.id, 'location_dest_id': self.ubicacion.id})]})
        rec.action_confirm()
        rec.move_ids.quantity = 3
        rec.button_validate()
        self.assertEqual(p.standard_price, 0)


@tagged('post_install', '-at_install')
class TestVenderSinStock(BodegaComun):

    def _cotizacion(self, producto, cantidad):
        cliente = self.env['res.partner'].create({'name': 'CLIENTE PRUEBA SIN STOCK'})
        return self.env['sale.order'].create({
            'partner_id': cliente.id,
            'order_line': [Command.create({'product_id': producto.id, 'product_uom_qty': cantidad})]})

    def _agotado(self):
        return self.env['product.product'].create({
            'name': 'ZZ AGOTADO PANEL', 'is_storable': True, 'list_price': 20, 'standard_price': 5})

    def test_el_aviso_dice_en_texto_cuanto_pides_y_cuanto_hay(self):
        orden = self._cotizacion(self._agotado(), 2)
        self.assertIn('Pides 2 de «ZZ AGOTADO PANEL» y solo hay 0', orden.dcasa_aviso_stock)

    def test_sin_aviso_si_alcanza(self):
        orden = self._cotizacion(self.producto, 2)
        self.assertFalse(orden.dcasa_aviso_stock)

    def test_de_fabrica_se_puede_confirmar_y_queda_anotado(self):
        orden = self._cotizacion(self._agotado(), 2)
        self.assertEqual(self.config.vender_sin_stock, 'avisar')
        orden.action_confirm()
        self.assertEqual(orden.state, 'sale')
        self.assertTrue(orden.message_ids.filtered(lambda m: 'más de lo que hay' in (m.body or '')))

    def test_si_la_duena_lo_prohibe_no_se_confirma(self):
        self.config.vender_sin_stock = 'bloquear'
        orden = self._cotizacion(self._agotado(), 2)
        with self.assertRaises(UserError) as e:
            orden.action_confirm()
        self.assertIn('Pides 2', str(e.exception))
        self.assertEqual(orden.state, 'draft')
        # con existencias alcanza y confirma
        self._cotizacion(self.producto, 1).action_confirm()

    def test_servicios_y_lineas_de_nota_no_avisan(self):
        servicio = self.env['product.product'].create({'name': 'ZZ SERVICIO', 'type': 'service', 'list_price': 3})
        self.assertFalse(self._cotizacion(servicio, 50).dcasa_aviso_stock)


@tagged('post_install', '-at_install')
class TestPortadaPrimerDia(BodegaComun):

    def _avisos(self, usuario):
        datos = {'atencion': [], 'cifras': [], 've_utilidad': True}
        self.env['dcasa.tablero'].with_user(usuario)._atencion(datos, fields.Date.today())
        return {a['clave']: a for a in datos['atencion']}

    def test_con_existencias_siguen_los_avisos_de_siempre(self):
        avisos = self._avisos(self.gerencia)
        self.assertNotIn('inventario_sin_empezar', avisos)

    def test_sin_inventario_un_solo_estado_con_boton(self):
        Tablero = self.env['dcasa.tablero']
        self.env['stock.quant'].sudo().search([]).unlink()
        self.env.cr.execute("UPDATE stock_move SET state='cancel' WHERE state='done'")
        self.env['stock.move'].invalidate_model()
        self.assertTrue(Tablero.with_user(self.gerencia)._dcasa_inventario_sin_empezar())
        avisos = self._avisos(self.gerencia)
        self.assertNotIn('stock_bajo', avisos)
        self.assertNotIn('productos_sin_costo', avisos)
        a = avisos['inventario_sin_empezar']
        self.assertIn('empieza aquí', a['texto'])
        self.assertEqual(a['boton'], 'Hacer inventario')
        self.assertEqual(a['accion_xml'], 'dcasa_existencias.accion_hacer_inventario')
        datos = {'atencion': [], 'cifras': [], 've_utilidad': True}
        Tablero.with_user(self.gerencia)._atencion(datos, fields.Date.today())
        self.assertEqual([x['clave'] for x in datos['atencion']].count('inventario_sin_empezar'), 1)
