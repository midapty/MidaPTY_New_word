"""Kits/combos de Mida: Gerencia junta piezas del catálogo y les pone un precio; al venderlo, cada pieza sale de la
bodega por separado. El kit nace sin publicar y el precio nunca lo inventa el sistema."""
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestKits(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.gerencia = new_test_user(cls.env, 'kit_gerencia', groups='dcasa_base.group_gerencia')
        cls.vendedora = new_test_user(cls.env, 'kit_vendedora', groups='dcasa_base.group_vendedora')
        base = {'type': 'consu', 'is_storable': True, 'sale_ok': True}
        cls.champu = cls.env['product.product'].create({**base, 'name': 'Champú Zeta', 'list_price': 12.0})
        cls.crema = cls.env['product.product'].create({**base, 'name': 'Crema Zeta', 'list_price': 9.0})

    def asistente(self, usuario, **valores):
        datos = {'nombre': 'Kit Zeta', 'precio': 25.0, 'linea_ids': [
            (0, 0, {'product_id': self.champu.id, 'cantidad': 1}),
            (0, 0, {'product_id': self.crema.id, 'cantidad': 2})]}
        datos.update(valores)
        return self.env['dcasa.crear.kit'].with_user(usuario).create(datos)

    def test_gerencia_crea_el_kit_sin_publicar_y_con_su_precio(self):
        asistente = self.asistente(self.gerencia)
        self.assertEqual(asistente.suma_normal, 30.0, 'las piezas por separado: 12 + 2 × 9')
        kit = self.env['product.template'].browse(asistente.action_crear()['res_id'])
        self.assertEqual((kit.type, kit.list_price, kit.is_published, kit.sale_ok), ('combo', 25.0, False, True))
        self.assertEqual(len(kit.combo_ids), 3, 'una opción por cada unidad: champú, crema, crema')
        self.assertEqual(sorted(c.combo_item_ids.product_id.id for c in kit.combo_ids),
                         sorted([self.champu.id, self.crema.id, self.crema.id]))
        self.assertTrue(all(len(c.combo_item_ids) == 1 for c in kit.combo_ids), 'kit fijo: nada que escoger')

    def test_la_vendedora_no_crea_kits(self):
        with self.assertRaises(AccessError):
            self.asistente(self.vendedora).action_crear()

    def test_sin_precio_o_con_una_sola_pieza_no_se_crea(self):
        with self.assertRaisesRegex(UserError, 'precio'):
            self.asistente(self.gerencia, precio=0).action_crear()
        with self.assertRaisesRegex(UserError, 'dos piezas'):
            self.asistente(self.gerencia, linea_ids=[(0, 0, {'product_id': self.champu.id, 'cantidad': 1})]) \
                .action_crear()

    def test_al_venderlo_cada_pieza_sale_de_la_bodega(self):
        kit = self.env['product.template'].browse(self.asistente(self.gerencia).action_crear()['res_id'])
        cliente = self.env['res.partner'].create({'name': 'Cliente Zeta'})
        orden = self.env['sale.order'].create({'partner_id': cliente.id})
        linea_kit = self.env['sale.order.line'].create({
            'order_id': orden.id, 'product_id': kit.product_variant_id.id, 'product_uom_qty': 1})
        for combo in kit.combo_ids:
            self.env['sale.order.line'].create({
                'order_id': orden.id, 'product_id': combo.combo_item_ids.product_id.id,
                'combo_item_id': combo.combo_item_ids.id, 'linked_line_id': linea_kit.id, 'product_uom_qty': 1})
        self.assertAlmostEqual(orden.amount_untaxed, 25.0, places=2, msg='el cliente paga el precio del kit')
        orden.action_confirm()
        piezas = orden.picking_ids.move_ids
        cantidades = {}
        for movimiento in piezas:
            cantidades[movimiento.product_id] = cantidades.get(movimiento.product_id, 0) + movimiento.product_uom_qty
        self.assertEqual(cantidades, {self.champu: 1.0, self.crema: 2.0})

    def test_los_menus_son_de_gerencia(self):
        menu = self.env.ref('dcasa_catalogo.menu_crear_kit')
        self.assertIn(self.env.ref('dcasa_base.group_gerencia'), menu.group_ids)
