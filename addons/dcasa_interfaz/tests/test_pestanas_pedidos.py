"""Pestañas con conteo de Pedidos, Cotizaciones y Facturas: solo con datos que existen hoy."""
import re
from pathlib import Path

from odoo.tests import TransactionCase, tagged

FUENTES = Path(__file__).resolve().parents[1] / 'static' / 'src'


@tagged('post_install', '-at_install')
class TestPestanasPedidos(TransactionCase):

    def _filtros(self, modelo):
        vista = self.env[modelo].get_view(view_type='search')
        return set(re.findall(r'name="(dcasa_tab_[a-z_]+)"', vista['arch']))

    def _dominios(self, modelo):
        """{filtro: dominio} leídos de la vista de búsqueda."""
        from lxml import etree
        arch = etree.fromstring(self.env[modelo].get_view(view_type='search')['arch'])
        return {f.get('name'): f.get('domain') for f in arch.xpath("//filter[starts-with(@name,'dcasa_tab_')]")}

    def test_pedidos_tiene_sus_pestanas(self):
        esperados = {'todos', 'por_pagar', 'pagados', 'por_enviar', 'entregados', 'cancelados', 'devueltos', 'web',
                     'con_abono', 'contra_entrega'}
        nombres = {n.replace('dcasa_tab_', '') for n in self._filtros('sale.order')}
        self.assertTrue(esperados <= nombres, esperados - nombres)

    def test_en_camino_solo_existe_con_el_estado_simple(self):
        """«En camino» necesita el estado simple (dcasa_pedidos): sin ese módulo no hay filtro y la pestaña no sale."""
        hay_estado = 'dcasa_estado_simple' in self.env['sale.order']._fields
        self.assertEqual('dcasa_tab_en_camino' in self._filtros('sale.order'), hay_estado)
        self.assertEqual([n for n in self._filtros('account.move') if 'camino' in n], [])

    def test_dominios_se_pueden_buscar(self):
        from odoo.tools.safe_eval import datetime as safe_datetime
        from odoo.tools.safe_eval import safe_eval
        for modelo in ('sale.order', 'account.move'):
            for nombre, dominio in self._dominios(modelo).items():
                dom = safe_eval(dominio or '[]', {'context_today': lambda: __import__('datetime').date.today(),
                                                  'datetime': safe_datetime, 'uid': self.env.uid})
                self.env[modelo].search_count(dom)

    def test_pedido_cae_en_su_pestana(self):
        socio = self.env['res.partner'].create({'name': 'Cliente de prueba'})
        producto = self.env['product.product'].create({'name': 'Cosa', 'list_price': 10})
        pedido = self.env['sale.order'].create({
            'partner_id': socio.id,
            'order_line': [(0, 0, {'product_id': producto.id, 'product_uom_qty': 1})],
        })
        doms = self._dominios('sale.order')
        from odoo.tools.safe_eval import datetime as safe_datetime
        from odoo.tools.safe_eval import safe_eval
        ctx = {'datetime': safe_datetime, 'context_today': lambda: __import__('datetime').date.today()}

        def en(nombre):
            return bool(self.env['sale.order'].search([('id', '=', pedido.id)] + safe_eval(doms[nombre], ctx)))

        self.assertFalse(en('dcasa_tab_por_pagar'), 'una cotización no es un pedido por pagar')
        pedido.action_confirm()
        self.assertTrue(en('dcasa_tab_por_pagar'))
        self.assertFalse(en('dcasa_tab_pagados'))
        self.assertFalse(en('dcasa_tab_cancelados'))
        pedido._action_cancel()
        self.assertTrue(en('dcasa_tab_cancelados'))
        self.assertFalse(en('dcasa_tab_por_pagar'))

    def test_tareas_del_inicio_apuntan_a_filtros_que_existen(self):
        js = (FUENTES / 'js' / 'inicio.js').read_text()
        filtros = set(re.findall(r'filtro:\s*"(dcasa_tab_[a-z_]+)"', js))
        self.assertTrue(filtros)
        existentes = self._filtros('sale.order') | self._filtros('account.move')
        self.assertTrue(filtros <= existentes, filtros - existentes)

    def test_pestanas_del_js_existen_en_las_vistas(self):
        js = (FUENTES / 'js' / 'filtros_rapidos.js').read_text()
        usados = set(re.findall(r'"(dcasa_tab_[a-z_]+)"', js))
        existentes = self._filtros('sale.order') | self._filtros('account.move')
        # «En camino» lo agrega dcasa_pedidos; sin él la pestaña se descarta sola.
        self.assertTrue(usados - {'dcasa_tab_en_camino'} <= existentes, usados - existentes)
