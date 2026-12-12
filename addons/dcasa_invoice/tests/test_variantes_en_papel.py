"""Las variantes (color, talla) salen en las líneas de la cotización y de la factura que se lleva el cliente.

Odoo ya las trae en el nombre de la línea («Camisa (Rojo, M)»); aquí se vigila que el formato título y el código
público no las pierdan. No cambia ningún papel: es solo la prueba de que hoy salen."""
from lxml import html as lxml_html

from odoo import Command
from odoo.tests import tagged

from .documentos import DocumentosDePrueba


@tagged('post_install', '-at_install')
class TestVariantesEnLosPapeles(DocumentosDePrueba):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        color = cls.env['product.attribute'].create({'name': 'Color', 'value_ids': [
            Command.create({'name': 'Rojo'}), Command.create({'name': 'Azul'})]})
        talla = cls.env['product.attribute'].create({'name': 'Talla', 'value_ids': [
            Command.create({'name': 'M'}), Command.create({'name': 'L'})]})
        camisa = cls.env['product.template'].create({
            'name': 'CAMISA DE PRUEBA', 'type': 'consu', 'list_price': 20.0, 'attribute_line_ids': [
                Command.create({'attribute_id': color.id, 'value_ids': [Command.set(color.value_ids.ids)]}),
                Command.create({'attribute_id': talla.id, 'value_ids': [Command.set(talla.value_ids.ids)]})]})
        cls.roja_m = camisa.product_variant_ids.filtered(
            lambda v: set(v.product_template_attribute_value_ids.mapped('name')) == {'Rojo', 'M'})

    def _texto(self, informe, registros):
        arbol = lxml_html.document_fromstring(self.html(informe, registros, normalizado=False))
        for nodo in arbol.xpath('//script|//style'):
            nodo.drop_tree()
        return ' '.join(arbol.find('body').text_content().split())

    def _ver(self, texto, donde):
        self.assertIn('Camisa de Prueba', texto, donde)
        self.assertRegex(texto, r'\(Rojo, M\)', f'{donde}: la variante sale con su color y su talla')

    def test_la_cotizacion_lleva_la_variante(self):
        for codigo_publico in (False, True):
            self.interruptores(codigo_publico=codigo_publico)
            pedido = self.env['sale.order'].create({
                'partner_id': self.cliente.id,
                'order_line': [Command.create({'product_id': self.roja_m.id, 'product_uom_qty': 2})]})
            self._ver(self._texto('sale.report_saleorder', pedido), f'cotización, código público {codigo_publico}')

    def test_la_factura_lleva_la_variante(self):
        for codigo_publico in (False, True):
            self.interruptores(codigo_publico=codigo_publico)
            factura = self.env['account.move'].create({
                'move_type': 'out_invoice', 'partner_id': self.cliente.id, 'invoice_date': '2026-10-14',
                'invoice_line_ids': [Command.create({'product_id': self.roja_m.id, 'quantity': 1})]})
            factura.action_post()
            self._ver(self._texto('account.report_invoice', factura), f'factura, código público {codigo_publico}')
