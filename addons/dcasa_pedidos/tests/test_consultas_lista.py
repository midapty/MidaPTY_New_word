"""La lista de Pedidos (80 filas por página) debe costar las mismas consultas con pocas o con muchas filas.

Antes cada fila leía sus variantes una por una (151 consultas por página con pedidos de prueba).
"""
from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestConsultasDeLaListaDePedidos(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.atributo = cls.env['product.attribute'].create({
            'name': 'Medida de prueba', 'create_variant': 'always',
            'value_ids': [Command.create({'name': n}) for n in ('Chica', 'Mediana', 'Grande')]})
        cls.cliente = cls.env['res.partner'].create({'name': 'Cliente de consultas'})
        cls.n = 0

    def _producto(self):
        """Un producto NUEVO con tres variantes: cada fila de la lista necesita las suyas (caché fría)."""
        self.n += 1
        plantilla = self.env['product.template'].create({
            'name': 'Silla de prueba %s' % self.n, 'list_price': 10,
            'attribute_line_ids': [Command.create({
                'attribute_id': self.atributo.id, 'value_ids': [Command.set(self.atributo.value_ids.ids)]})]})
        return plantilla.product_variant_ids

    def _pedidos(self, n):
        for _ in range(n):
            variantes = self._producto()
            self.env['sale.order'].create({
                'partner_id': self.cliente.id,
                'order_line': [Command.create({'product_id': v.id, 'product_uom_qty': 1}) for v in variantes[:2]]
            }).action_confirm()

    def _consultas(self):
        self.env.invalidate_all()
        antes = self.env.cr.sql_log_count
        filas = self.env['sale.order'].web_search_read(
            [], {'name': {}, 'dcasa_variantes_txt': {}, 'amount_total': {}}, limit=80)
        self.assertTrue(filas['records'])
        return self.env.cr.sql_log_count - antes

    def test_las_consultas_no_crecen_con_las_filas(self):
        self._pedidos(4)
        self._consultas()          # calienta cachés de la sesión
        pocas = self._consultas()
        self._pedidos(30)
        muchas = self._consultas()
        self.assertLessEqual(muchas, pocas + 3, 'Las consultas crecen con las filas (%s -> %s)' % (pocas, muchas))

    def test_el_texto_de_variantes_sigue_igual(self):
        self._pedidos(1)
        orden = self.env['sale.order'].search([('partner_id', '=', self.cliente.id)], limit=1)
        self.assertIn('Chica', orden.dcasa_variantes_txt)
