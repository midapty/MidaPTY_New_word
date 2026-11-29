"""Los tres precios de cada variante: costo, precio para revendedores y precio de venta.

Solo Gerencia y los administradores ven y cambian el costo y el precio para revendedores; el de venta lo ve todo el
mundo. La ganancia se calcula contra el costo solo cuando el costo existe.
"""
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from .test_roles import crear_usuario

COSTO, REVENDEDOR, VENTA = 7.1234, 9.8765, 15.5


@tagged('post_install', '-at_install')
class TestTresPrecios(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendedora = crear_usuario(cls.env, 'tp_vendedora', 'dcasa_base.group_vendedora')
        cls.caja = crear_usuario(cls.env, 'tp_caja', 'dcasa_base.group_caja')
        cls.gerencia = crear_usuario(cls.env, 'tp_gerencia', 'dcasa_base.group_gerencia')
        cls.producto = cls.env['product.template'].create({
            'name': 'Producto de prueba de tres precios', 'type': 'consu', 'list_price': VENTA,
            'standard_price': COSTO, 'dcasa_precio_revendedor': REVENDEDOR})
        cls.variante = cls.producto.product_variant_id

    def test_gerencia_ve_los_tres(self):
        variante = self.variante.with_user(self.gerencia)
        self.assertAlmostEqual(variante.standard_price, COSTO, places=2)
        self.assertAlmostEqual(variante.dcasa_precio_revendedor, REVENDEDOR, places=2)
        self.assertAlmostEqual(variante.lst_price, VENTA, places=2)

    def test_el_administrador_tambien(self):
        admin = self.env.ref('base.user_admin')
        self.assertAlmostEqual(self.variante.with_user(admin).dcasa_precio_revendedor, REVENDEDOR, places=2)

    def test_vendedora_y_caja_solo_ven_el_precio_de_venta(self):
        for usuario in (self.vendedora, self.caja):
            variante = self.variante.with_user(usuario)
            plantilla = self.producto.with_user(usuario)
            self.assertAlmostEqual(variante.lst_price, VENTA, places=2)
            for registro in (variante, plantilla):
                for campo in ('standard_price', 'dcasa_precio_revendedor'):
                    with self.assertRaises(AccessError, msg=f'{usuario.login} no debe leer {campo}'):
                        registro.mapped(campo)
                    with self.assertRaises(AccessError, msg=f'{usuario.login} no debe leer {campo} por read()'):
                        registro.read([campo])
            with self.assertRaises(AccessError):
                variante.write({'dcasa_precio_revendedor': 1.0})
            with self.assertRaises(AccessError):
                variante.write({'standard_price': 1.0})

    def test_los_campos_privados_no_se_pueden_buscar_ni_agrupar_sin_permiso(self):
        for campo in ('standard_price', 'dcasa_precio_revendedor', 'dcasa_ganancia'):
            with self.assertRaises(AccessError, msg=campo):
                self.env['product.product'].with_user(self.vendedora).search([(campo, '>', 0)])

    def test_las_pantallas_no_traen_el_costo_ni_el_precio_para_revendedores(self):
        for usuario, ve in ((self.vendedora, False), (self.gerencia, True)):
            vista = self.env['product.template'].with_user(usuario).get_view(view_type='form')['arch']
            self.assertEqual('dcasa_precio_revendedor' in vista, ve, usuario.login)
            self.assertEqual('name="standard_price"' in vista, ve, usuario.login)

    def test_ganancia_y_margen_contra_el_costo(self):
        variante = self.variante.with_user(self.gerencia)
        self.assertAlmostEqual(variante.dcasa_ganancia, VENTA - COSTO, places=2)
        self.assertAlmostEqual(variante.dcasa_margen, 100 * (VENTA - COSTO) / VENTA, places=1)

    def test_sin_costo_no_hay_ganancia_inventada(self):
        self.variante.standard_price = 0
        variante = self.variante.with_user(self.gerencia)
        self.assertEqual(variante.dcasa_ganancia, 0)
        self.assertEqual(variante.dcasa_margen, 0)

    def test_precio_para_revendedores_por_variante(self):
        atributo = self.env['product.attribute'].create({
            'name': 'Talla de prueba', 'create_variant': 'always',
            'value_ids': [Command.create({'name': 'S'}), Command.create({'name': 'M'})]})
        plantilla = self.env['product.template'].create({
            'name': 'Camiseta de prueba', 'type': 'consu', 'list_price': 10.0,
            'attribute_line_ids': [Command.create({
                'attribute_id': atributo.id, 'value_ids': [Command.set(atributo.value_ids.ids)]})]})
        chica, mediana = plantilla.product_variant_ids.sorted('id')
        chica.dcasa_precio_revendedor = 4.0
        mediana.dcasa_precio_revendedor = 5.0
        self.assertEqual(plantilla.product_variant_ids.sorted('id').mapped('dcasa_precio_revendedor'), [4.0, 5.0])
        self.assertEqual(plantilla.dcasa_precio_revendedor, 0.0, 'con varias variantes el de la plantilla no dice nada')

    def test_edicion_en_bloque(self):
        otro = self.env['product.template'].create({'name': 'Otro de prueba', 'type': 'consu', 'list_price': 3.0})
        variantes = (self.variante | otro.product_variant_id).with_user(self.gerencia)
        variantes.write({'dcasa_precio_revendedor': 2.5, 'standard_price': 1.25})
        self.assertEqual(variantes.mapped('dcasa_precio_revendedor'), [2.5, 2.5])
        self.assertEqual(variantes.mapped('standard_price'), [1.25, 1.25])

    def test_la_lista_de_precios_y_costos_es_de_gerencia(self):
        menu = self.env.ref('dcasa_base.menu_dcasa_precios')
        visibles = self.env['ir.ui.menu'].with_user(self.gerencia)._visible_menu_ids()
        self.assertIn(menu.id, visibles)
        for usuario in (self.vendedora, self.caja):
            self.assertNotIn(menu.id, self.env['ir.ui.menu'].with_user(usuario)._visible_menu_ids(), usuario.login)
        arch = self.env.ref('dcasa_base.dcasa_precios_list').arch
        for campo in ('standard_price', 'dcasa_precio_revendedor', 'lst_price', 'dcasa_ganancia', 'dcasa_margen'):
            self.assertIn(f'name="{campo}"', arch)
