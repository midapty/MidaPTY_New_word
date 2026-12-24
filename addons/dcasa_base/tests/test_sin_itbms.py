"""Un negocio que no cobra ITBMS (Tommalo, decisión del dueño del 2026-11-24): ``aplicar_sin_itbms``.

En staging y producción de Tommalo lo corre el arranque con ``DCASA_COBRA_ITBMS=0``; sin la variable el sistema
sigue sumando el 7 % como D'CASA (y así corren las demás pruebas)."""
from odoo.addons.dcasa_base import (
    PARAMETRO_SIN_ITBMS,
    _configurar_ventas_panama,
    aplicar_sin_itbms,
    itbms_de_venta,
    sin_itbms,
    volver_a_cobrar_itbms,
)
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestSinItbms(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.ref('base.main_company')
        cls.venta = itbms_de_venta(cls.env, cls.company)
        cls.compra = cls.env['account.tax'].search([('company_id', '=', cls.company.id),
                                                    ('type_tax_use', '=', 'purchase')], limit=1)
        cls.producto = cls.env['product.template'].create({
            'name': 'Pañales de prueba ITBMS', 'list_price': 50.0,
            'taxes_id': [(6, 0, cls.venta.ids)], 'supplier_taxes_id': [(6, 0, cls.compra.ids)]})
        cls.cliente = cls.env['res.partner'].create({'name': 'Clienta de prueba ITBMS'})

    def test_de_fabrica_se_cobra(self):
        """Sin la variable el sistema es el de D'CASA: el 7 % se suma."""
        self.assertFalse(sin_itbms(self.env))
        self.assertTrue(self.venta, 'el ITBMS de venta de l10n_pa')
        self.assertEqual(self.company.account_sale_tax_id, self.venta)

    def test_la_empresa_y_los_productos_quedan_sin_itbms(self):
        self.assertGreaterEqual(aplicar_sin_itbms(self.env), 1)
        self.assertTrue(sin_itbms(self.env))
        self.assertEqual(self.env['ir.config_parameter'].sudo().get_param(PARAMETRO_SIN_ITBMS), '1')
        self.assertFalse(self.company.account_sale_tax_id, 'un producto nuevo nace sin impuesto')
        self.assertFalse(self.producto.taxes_id, 'el ITBMS de venta se quita')
        self.assertEqual(self.producto.supplier_taxes_id, self.compra, 'el de compra se queda')
        nuevo = self.env['product.template'].create({'name': 'Toallitas nuevas de prueba', 'list_price': 20.0})
        self.assertFalse(nuevo.taxes_id)
        # La venta: el precio de la lista es el final.
        orden = self.env['sale.order'].create({'partner_id': self.cliente.id, 'order_line': [(0, 0, {
            'product_id': self.producto.product_variant_id.id, 'product_uom_qty': 2})]})
        self.assertEqual((orden.amount_untaxed, orden.amount_tax, orden.amount_total), (100.0, 0.0, 100.0))

    def test_se_puede_repetir_y_la_configuracion_no_lo_devuelve(self):
        aplicar_sin_itbms(self.env)
        self.assertEqual(aplicar_sin_itbms(self.env), 0, 'la segunda vez no hay nada que quitar')
        _configurar_ventas_panama(self.env)
        self.assertFalse(self.company.account_sale_tax_id, 'la configuración de Panamá no vuelve a poner el ITBMS')

    def test_un_impuesto_de_venta_en_cero_se_queda(self):
        exento = self.venta.copy({'name': 'Exento de prueba', 'amount': 0.0})
        self.producto.taxes_id = [(6, 0, (self.venta | exento).ids)]
        aplicar_sin_itbms(self.env)
        self.assertEqual(self.producto.taxes_id, exento)

    def test_volver_a_cobrarlo_deja_todo_como_estaba(self):
        """El dueño (2026-12-22): por ahora no se cobra; si al cierre del año toca cobrarlo, se prende otra vez."""
        self.assertEqual(volver_a_cobrar_itbms(self.env), 0, 'si ya se cobra no hace nada')
        exento = self.env['product.template'].create({'name': 'Exento de siempre', 'list_price': 5, 'taxes_id': False})
        otro = self.venta.copy({'name': 'Otro impuesto de prueba', 'amount': 10.0})
        distinto = self.env['product.template'].create({
            'name': 'Con otro impuesto', 'list_price': 5, 'taxes_id': [(6, 0, otro.ids)]})
        aplicar_sin_itbms(self.env)
        nuevo = self.env['product.template'].create({'name': 'Creado con el ITBMS apagado', 'list_price': 20.0})
        aplicar_sin_itbms(self.env)     # otra versión arranca con el ITBMS apagado: no se olvida lo guardado
        self.assertGreaterEqual(volver_a_cobrar_itbms(self.env), 3)
        self.assertFalse(sin_itbms(self.env))
        self.assertEqual(self.company.account_sale_tax_id, self.venta)
        self.assertEqual(self.producto.taxes_id, self.venta)
        self.assertEqual(self.producto.list_price, 50.0, 'el precio no cambia')
        self.assertEqual(distinto.taxes_id, otro, 'cada producto recupera el suyo')
        self.assertEqual(nuevo.taxes_id, self.venta, 'el creado mientras tanto también lo lleva')
        self.assertFalse(exento.taxes_id, 'el que nunca lo llevó sigue sin él')

    def test_los_carritos_abiertos_se_recalculan_y_lo_hecho_a_mano_no(self):
        if 'website_id' not in self.env['sale.order']._fields:
            self.skipTest('sin tienda en línea')
        sitio = self.env['website'].search([], limit=1)
        linea = [(0, 0, {'product_id': self.producto.product_variant_id.id, 'product_uom_qty': 1})]
        carrito, a_mano = self.env['sale.order'].create([
            {'partner_id': self.cliente.id, 'website_id': sitio.id, 'order_line': linea},
            {'partner_id': self.cliente.id, 'order_line': linea}])
        self.assertEqual((carrito.amount_total, a_mano.amount_total), (53.5, 53.5))
        aplicar_sin_itbms(self.env)
        self.assertEqual((carrito.amount_total, a_mano.amount_total), (50.0, 53.5))
        volver_a_cobrar_itbms(self.env)
        self.assertEqual(carrito.amount_total, 53.5)
