"""Bodega: las variantes (color, talla) en la tarjeta y el detalle, «+N más», Salió / Devuelto y «Devolver al stock»."""
from odoo import Command
from odoo.tests import tagged

from .bodega_comun import BodegaCommon


@tagged('post_install', '-at_install')
class TestBodegaVariantes(BodegaCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Atributo = cls.env['product.attribute']
        color = Atributo.create({'name': 'Color de prueba', 'value_ids': [
            Command.create({'name': 'Rojo'}), Command.create({'name': 'Azul'})]})
        talla = Atributo.create({'name': 'Talla de prueba', 'value_ids': [
            Command.create({'name': 'M'}), Command.create({'name': 'L'})]})
        cls.camisa = cls.env['product.template'].create({
            'name': 'Zzcamisa de prueba', 'type': 'consu', 'is_storable': True, 'list_price': 20.0,
            'attribute_line_ids': [
                Command.create({'attribute_id': color.id, 'value_ids': [Command.set(color.value_ids.ids)]}),
                Command.create({'attribute_id': talla.id, 'value_ids': [Command.set(talla.value_ids.ids)]})]})
        cls.variantes = cls.camisa.product_variant_ids
        for variante in cls.variantes:
            cls.Quant._update_available_quantity(variante, cls.bodega, 10)
        cls.roja_m = cls.variantes.filtered(
            lambda v: set(v.product_template_attribute_value_ids.mapped('name')) == {'Rojo', 'M'})
        cls.azul_l = cls.variantes.filtered(
            lambda v: set(v.product_template_attribute_value_ids.mapped('name')) == {'Azul', 'L'})
        cls.cliente_var = cls.cliente('CLIENTE DE PRUEBA VARIANTES', telefono='6000-0009', calle='Calle de prueba 9')
        cls.pedido_var, cls.entrega_var = cls.venta(
            cls.cliente_var, [(cls.roja_m, 2), (cls.azul_l, 1), (cls.mesa, 1)], metodo=cls.metodo_envio)

    def test_la_tarjeta_separa_el_nombre_de_la_variante(self):
        tarjeta = self.tarjetas()[self.entrega_var.id]
        por_variante = {p['variante_texto']: p for p in tarjeta['productos']}
        self.assertIn('Color de prueba: Rojo · Talla de prueba: M', por_variante)
        roja = por_variante['Color de prueba: Rojo · Talla de prueba: M']
        self.assertEqual((roja['titulo'], roja['cantidad']), (self.camisa.name, '2'))
        self.assertEqual(por_variante['Color de prueba: Azul · Talla de prueba: L']['cantidad'], '1')
        self.assertEqual(por_variante['']['titulo'], self.mesa.name, 'sin variantes: nada que mostrar')
        self.assertEqual(tarjeta['piezas'], '4')
        self.assertIn('azul', tarjeta['buscar'].lower(), 'se busca también por la variante')

    def test_mas_n_cuenta_las_variantes_que_no_caben(self):
        otras = [v for v in self.variantes if v not in (self.roja_m, self.azul_l)]
        _pedido, entrega = self.venta(self.cliente_var, [(self.roja_m, 1), (self.azul_l, 1), *[(v, 1) for v in otras]])
        tarjeta = self.tarjetas()[entrega.id]
        self.assertEqual((len(tarjeta['productos']), tarjeta['mas']), (3, 1))

    def test_el_detalle_trae_la_variante_de_cada_renglon(self):
        detalle = self.Bodega.with_user(self.bodeguero).abrir(self.entrega_var.id)
        textos = {linea['producto_id']: linea['variante_texto'] for linea in detalle['lineas']}
        self.assertEqual(textos[self.roja_m.id], 'Color de prueba: Rojo · Talla de prueba: M')
        self.assertEqual(textos[self.mesa.id], '')
        self.assertEqual(detalle['salida'], '')

    def test_la_regla_de_pago_no_cambia(self):
        _pedido, sin_pago = self.venta(self.cliente_var, [(self.roja_m, 1)], pago=0)
        self.assertNotIn(sin_pago.id, self.tarjetas())
        with self.assertUserError('todavía no tiene pago ni abono'):
            self.Bodega.with_user(self.bodeguero).abrir(sin_pago.id)

    # ------------------------------------------------------------------ Salió / Devuelto
    def _sacar(self, entrega):
        for movimiento in entrega.move_ids:
            movimiento.quantity = movimiento.product_uom_qty
            movimiento.picked = True
        entrega.button_validate()
        self.assertEqual(entrega.state, 'done')

    def test_salio_y_devuelto_se_marcan_en_la_entrega(self):
        self.assertFalse(self.entrega_var.dcasa_salida, 'pendiente: sin marca')
        self._sacar(self.entrega_var)
        self.assertEqual(self.entrega_var.dcasa_salida, 'salio')
        salidas = {s['id']: s for s in self.Bodega.with_user(self.bodeguero).salidas()['entregas']}
        tarjeta = salidas[self.entrega_var.id]
        self.assertEqual((tarjeta['salida'], tarjeta['salida_texto']), ('salio', 'Salió'))
        self.assertTrue(tarjeta['se_puede_devolver'])
        self.assertEqual(len(tarjeta['lineas']), 3)
        self.assertIn('Rojo', ' '.join(linea['variante_texto'] for linea in tarjeta['lineas']))

    def test_devolver_una_parte_y_luego_todo(self):
        self._sacar(self.entrega_var)
        antes = self.existencia(self.roja_m)
        roja = self.entrega_var.move_ids.filtered(lambda m: m.product_id == self.roja_m)
        r = self.Bodega.with_user(self.bodeguero).devolver(self.entrega_var.id, [{'id': roja.id, 'cantidad': 1}])
        self.assertEqual((r['resultado'], r['salida']), ('devuelta', 'devuelto_parcial'))
        self.assertEqual(self.existencia(self.roja_m), antes + 1, 'volvió al stock')
        self.assertEqual(self.entrega_var.dcasa_salida, 'devuelto_parcial')
        with self.assertUserError('solo se pueden devolver 1'):
            self.Bodega.with_user(self.bodeguero).devolver(self.entrega_var.id, [{'id': roja.id, 'cantidad': 2}])
        todas = [{'id': m.id, 'cantidad': m.quantity - (1 if m == roja else 0)} for m in self.entrega_var.move_ids]
        r = self.Bodega.with_user(self.bodeguero).devolver(self.entrega_var.id, todas)
        self.assertEqual(r['salida'], 'devuelto')
        self.assertEqual(self.entrega_var.dcasa_salida, 'devuelto')
        self.assertEqual(self.existencia(self.roja_m), antes + 2)
        tarjeta = {s['id']: s for s in self.Bodega.with_user(self.bodeguero).salidas()['entregas']}[self.entrega_var.id]
        self.assertFalse(tarjeta['se_puede_devolver'])

    def test_devolver_pide_algo_y_solo_a_quien_trabaja_en_bodega(self):
        self._sacar(self.entrega_var)
        with self.assertUserError('Marca qué se devuelve'):
            self.Bodega.with_user(self.bodeguero).devolver(self.entrega_var.id, [])
        with self.assertUserError('no es una entrega ya hecha'):
            self.Bodega.with_user(self.bodeguero).devolver(self.entrega_envio.id, [])
        from odoo.exceptions import AccessError
        with self.assertRaises(AccessError):
            self.Bodega.with_user(self.sin_inventario).devolver(self.entrega_var.id, [])
        with self.assertRaises(AccessError):
            self.Bodega.with_user(self.sin_inventario).salidas()

    def test_devolver_no_devuelve_dinero(self):
        self._sacar(self.entrega_var)
        facturas = self.pedido_var.invoice_ids
        residual = sum(facturas.mapped('amount_residual'))
        self.Bodega.with_user(self.bodeguero).devolver(
            self.entrega_var.id, [{'id': m.id, 'cantidad': m.quantity} for m in self.entrega_var.move_ids])
        self.assertEqual(sum(facturas.mapped('amount_residual')), residual)
        self.assertEqual(facturas.mapped('state'), ['posted'] * len(facturas))
