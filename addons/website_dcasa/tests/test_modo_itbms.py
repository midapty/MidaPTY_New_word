"""Las tres maneras de llevar el ITBMS (2026-12-26): no se cobra, se suma al pagar o ya va en el precio.

El precio de la lista no cambia en ninguna. Se elige en Ajustes › Sitio web y el arranque respeta lo elegido a mano; a
una sola venta se le quita con el botón de la cotización."""
import re

from odoo.addons.dcasa_base import (
    PARAMETRO_ITBMS_A_MANO,
    _configurar_ventas_panama,
    archivar_itbms_incluido,
    itbms_de_venta,
    modo_itbms,
    poner_itbms,
    poner_itbms_de_fabrica,
)
from odoo.addons.website_dcasa.tests.vitrina_apagada import apagar_vitrina
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, TransactionCase, tagged


class ModoItbmsDatos:

    @classmethod
    def preparar(cls):
        cls.company = cls.env.ref('base.main_company')
        cls.sitio = cls.env.ref('website.default_website')
        cls.producto = cls.env['product.template'].create({
            'name': 'CREMA MODO ITBMS PRUEBA', 'list_price': 42.50, 'is_published': True, 'website_sequence': -400})
        cls.producto.standard_price = 20.0
        cls.exento = cls.env['product.template'].create({
            'name': 'EXENTO MODO ITBMS PRUEBA', 'list_price': 10.0, 'is_published': True, 'taxes_id': [(5, 0, 0)]})
        cls.cliente = cls.env['res.partner'].create({'name': 'Clienta modo ITBMS'})

    def orden(self, producto=None, web=False, cantidad=1):
        valores = {'partner_id': self.cliente.id, 'order_line': [(0, 0, {
            'product_id': (producto or self.producto).product_variant_id.id, 'product_uom_qty': cantidad})]}
        return self.env['sale.order'].create(dict(valores, website_id=self.sitio.id) if web else valores)

    def montos(self, orden):
        return orden.amount_untaxed, orden.amount_tax, orden.amount_total


@tagged('post_install', '-at_install')
class TestModoItbms(ModoItbmsDatos, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar()

    def test_lo_que_paga_el_cliente_en_cada_modo(self):
        esperado = {'no': (42.50, 0.0, 42.50), 'sumado': (42.50, 2.98, 45.48), 'incluido': (39.72, 2.78, 42.50)}
        for modo in ('incluido', 'sumado', 'no', 'incluido', 'no', 'sumado'):
            with self.subTest(modo=modo):
                poner_itbms(self.env, modo)
                self.assertEqual(modo_itbms(self.env), modo)
                self.assertEqual(self.producto.list_price, 42.50, 'el precio nunca se toca')
                for obtenido, bueno in zip(self.montos(self.orden()), esperado[modo], strict=True):
                    self.assertAlmostEqual(obtenido, bueno, 2)
                self.assertFalse(self.exento.taxes_id, 'el exento sigue exento')
                self.assertEqual(self.montos(self.orden(self.exento)), (10.0, 0.0, 10.0))
                self.assertIs(self.sitio._dcasa_mas_itbms(self.producto), modo == 'sumado')
                nuevo = self.env['product.template'].create({'name': f'Nuevo {modo}', 'list_price': 42.50})
                self.assertAlmostEqual(self.orden(nuevo).amount_total, esperado[modo][2], 2)

    def test_la_factura_separa_el_impuesto_incluido(self):
        poner_itbms(self.env, 'incluido')
        factura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.cliente.id,
            'invoice_line_ids': [(0, 0, {'product_id': self.producto.product_variant_id.id})]})
        self.assertAlmostEqual(factura.amount_untaxed, 39.72, 2)
        self.assertAlmostEqual(factura.amount_tax, 2.78, 2)
        self.assertAlmostEqual(factura.amount_total, 42.50, 2)

    def test_no_se_crean_impuestos_repetidos(self):
        for modo in ('incluido', 'sumado', 'incluido', 'no', 'sumado', 'incluido'):
            poner_itbms(self.env, modo)
        impuestos = self.env['account.tax'].with_context(active_test=False).search([
            ('company_id', '=', self.company.id), ('type_tax_use', '=', 'sale'), ('amount', '=', 7.0),
            ('price_include', '=', True)])
        self.assertEqual(len(impuestos), 1)

    def test_la_configuracion_y_el_archivado_respetan_el_incluido(self):
        poner_itbms(self.env, 'incluido')
        _configurar_ventas_panama(self.env)
        archivar_itbms_incluido(self.env, self.company)
        self.assertTrue(self.company.account_sale_tax_id.price_include)
        self.assertTrue(itbms_de_venta(self.env, self.company).price_include)
        self.assertAlmostEqual(self.orden().amount_total, 42.50, 2)

    def test_la_ganancia_no_cuenta_el_itbms_como_propio(self):
        variante = self.producto.product_variant_id
        for modo, ganancia in (('no', 22.50), ('sumado', 22.50), ('incluido', 19.72)):
            poner_itbms(self.env, modo)
            self.assertAlmostEqual(variante.dcasa_ganancia, ganancia, 2)

    def test_el_carrito_abierto_cambia_y_la_cotizacion_a_mano_no(self):
        carrito, a_mano = self.orden(web=True), self.orden()
        poner_itbms(self.env, 'incluido')
        self.assertAlmostEqual(carrito.amount_total, 42.50, 2)
        self.assertAlmostEqual(a_mano.amount_total, 45.48, 2)

    def test_lo_elegido_en_ajustes_manda_sobre_el_arranque(self):
        self.assertEqual(poner_itbms_de_fabrica(self.env, 'no'), 'no')
        ICP = self.env['ir.config_parameter'].sudo()
        self.env['res.config.settings'].create({}).set_values()
        self.assertFalse(ICP.get_param(PARAMETRO_ITBMS_A_MANO), 'guardar sin cambiarlo no es elegirlo')
        ajustes = self.env['res.config.settings'].create({})
        self.assertEqual(ajustes.dcasa_itbms, 'no')
        ajustes.dcasa_itbms = 'incluido'
        ajustes.set_values()
        self.assertEqual(modo_itbms(self.env), 'incluido')
        self.assertEqual(poner_itbms_de_fabrica(self.env, 'no'), 'incluido', 'el arranque lo respeta')

    def test_en_ajustes_solo_lo_cambia_un_administrador(self):
        admin = self.env['res.users'].create({
            'name': 'Administrador ITBMS', 'login': 'admin_itbms_prueba',
            'group_ids': [(6, 0, [self.env.ref('base.group_system').id])]})
        gerente = self.env['res.users'].create({
            'name': 'Gerente ITBMS', 'login': 'gerente_itbms_prueba',
            'group_ids': [(6, 0, [self.env.ref('sales_team.group_sale_manager').id])]})
        ajustes = self.env['res.config.settings'].create({'dcasa_itbms': 'no'})
        with self.assertRaises(AccessError):
            ajustes.with_user(gerente).set_values()
        self.assertEqual(modo_itbms(self.env), 'sumado')
        self.env['res.config.settings'].with_user(admin).create({'dcasa_itbms': 'incluido'}).execute()
        self.assertEqual(modo_itbms(self.env), 'incluido')

    def test_un_modo_desconocido_no_cambia_nada(self):
        with self.assertRaises(ValueError):
            poner_itbms(self.env, 'otro')
        self.assertEqual(modo_itbms(self.env), 'sumado')

    def test_quitarlo_a_una_sola_venta(self):
        orden, otra = self.orden(), self.orden()
        orden.action_dcasa_quitar_itbms()
        self.assertEqual(self.montos(orden), (42.50, 0.0, 42.50))
        orden.order_line = [(0, 0, {'product_id': self.producto.product_variant_id.id, 'product_uom_qty': 1})]
        self.assertEqual(self.montos(orden), (85.0, 0.0, 85.0), 'lo que se agrega después también entra sin él')
        self.assertAlmostEqual(otra.amount_total, 45.48, 2)
        orden.action_dcasa_devolver_itbms()
        self.assertAlmostEqual(orden.amount_total, 90.95, 2)
        orden.action_dcasa_quitar_itbms()
        orden.action_confirm()
        self.assertEqual(orden.amount_tax, 0.0)
        self.assertEqual(orden._create_invoices().amount_tax, 0.0)
        with self.assertRaises(UserError):
            orden.action_dcasa_devolver_itbms()

    def test_solo_gerencia_se_lo_quita_a_una_venta(self):
        vendedora = self.env['res.users'].create({
            'name': 'Vendedora ITBMS', 'login': 'vendedora_itbms_prueba',
            'group_ids': [(6, 0, [self.env.ref('sales_team.group_sale_salesman_all_leads').id])]})
        orden = self.orden()
        with self.assertRaises(AccessError):
            orden.with_user(vendedora).action_dcasa_quitar_itbms()
        self.assertGreater(orden.amount_tax, 0)


@tagged('post_install', '-at_install')
class TestModoItbmsEnLaTienda(ModoItbmsDatos, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        apagar_vitrina(cls.env)
        cls.preparar()

    def test_incluido_la_tienda_ensena_y_cobra_el_mismo_precio(self):
        poner_itbms(self.env, 'incluido')
        ficha = self.url_open(self.producto.website_url).text
        self.assertIn('42.50', ficha)
        self.assertNotIn('+ ITBMS', ficha)
        self.assertNotIn('39.72', ficha)
        token = re.search(r'name="csrf_token" value=[\'"]([^\'"]+)', self.url_open('/').text).group(1)
        self.url_open('/dcasa/carrito/agregar', data={
            'csrf_token': token, 'product_template_id': self.producto.id}, allow_redirects=False)
        carrito = self.url_open('/shop/cart').text
        for cifra in ('42.50', '39.72', '2.78'):
            self.assertIn(cifra, carrito, 'total, subtotal e ITBMS')
        self.assertNotIn('45.48', carrito)

    def test_los_terminos_dicen_lo_que_es(self):
        frases = {'sumado': 'no incluyen el ITBMS', 'incluido': 'ya incluyen el ITBMS', 'no': None}
        for modo, frase in frases.items():
            with self.subTest(modo=modo):
                poner_itbms(self.env, modo)
                terminos = self.url_open('/terminos').text
                for otra in filter(None, frases.values()):
                    self.assertIs(otra in terminos, otra == frase)
