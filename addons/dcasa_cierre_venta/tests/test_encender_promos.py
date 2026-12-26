"""La migración que enciende paquetes, oferta del día y producto extra."""
import importlib.util

from odoo import Command
from odoo.addons.dcasa_impulso.tests.test_impulso import _Base
from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path

APAGADAS = {'usar_pago_adelantado': False, 'usar_extra_pago': False, 'usar_paquetes': False,
            'usar_oferta_diaria': False, 'garantia_texto': False, 'extra_pago_producto_ids': [Command.clear()],
            'oferta_diaria_producto_ids': [Command.clear()], 'paquete_ids': [Command.clear()]}


@tagged('post_install', '-at_install')
class TestEncenderPromos(_Base, TransactionCase):

    def setUp(self):
        super().setUp()
        spec = importlib.util.spec_from_file_location(
            'mig_promos', file_path('dcasa_cierre_venta/migrations/19.0.1.2.0/end-migrate.py'))
        self.migracion = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.migracion)
        # Una base de trabajo puede traer los productos de verdad: aquí solo cuentan los de la prueba.
        self.env['product.product'].with_context(active_test=False).search([]).write({'default_code': False})
        self.faja = self._producto('Faja de prueba', 'DRP-10134-7194', 32)
        self.crema = self._producto('Crema de prueba', '974903324515', 29)
        self.masajeador = self._producto('Masajeador de prueba', 'SH-2024', 68)
        self.oculto = self._producto('Producto oculto', 'CC-2', 74, is_published=False)

    def _producto(self, nombre, codigo, precio, **extra):
        return self.env['product.template'].create({
            'name': nombre, 'default_code': codigo, 'list_price': precio, 'type': 'consu', 'is_published': True,
            'sale_ok': True, 'taxes_id': [Command.clear()], **extra})

    def _migrar(self):
        self.migracion.migrate(self.env.cr, '19.0.1.1.0')

    def test_enciende_con_los_productos_escogidos(self):
        ajuste = self._ajuste(**{**APAGADAS, 'activo': True})
        self._migrar()
        self.assertTrue(ajuste.usar_paquetes and ajuste.usar_oferta_diaria and ajuste.usar_extra_pago)
        self.assertEqual((ajuste.usar_pago_adelantado, ajuste.pago_adelantado_pct), (True, 5))
        self.assertEqual(ajuste.paquete_ids.producto_ids, self.faja)
        self.assertEqual((ajuste.paquete_ids.ahorro_2, ajuste.paquete_ids.ahorro_3), (3, 6))
        self.assertEqual(ajuste.extra_pago_producto_ids, self.crema)
        self.assertEqual(ajuste.oferta_diaria_producto_ids, self.masajeador, 'Lo que no está publicado no entra')
        self.assertIn('30 días', ajuste.garantia_texto)
        # De verdad se cobra: la oferta es una regla de tarifa y el paquete baja el carrito.
        regla = self.env['product.pricelist.item'].search([
            ('dcasa_impulso_id', '=', ajuste.id), ('product_tmpl_id', '=', self.masajeador.id)], limit=1)
        self.assertEqual(regla.percent_price, 10)
        orden = self.env['sale.order'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Cliente'}).id, 'website_id': self._sitio().id,
            'order_line': [Command.create({'product_id': self.faja.product_variant_id.id, 'product_uom_qty': 3})]})
        orden._impulso_promos_al_dia()
        self.assertEqual(orden.amount_untaxed, 3 * 32 - 6)

    def test_ningun_producto_junta_dos_rebajas(self):
        listas = self.migracion.PAQUETES, self.migracion.OFERTA_DIARIA, self.migracion.EXTRA_PAGO
        todos = [codigo for lista in listas for codigo in lista]
        self.assertEqual(len(todos), len(set(todos)))
        self.assertEqual(len(self.migracion.OFERTA_DIARIA), 7)

    def test_no_toca_lo_que_alguien_ya_lleno(self):
        ajuste = self._ajuste(**{
            **APAGADAS, 'activo': True,
            'garantia_texto': 'La mía', 'oferta_diaria_producto_ids': [Command.set(self.crema.ids)]})
        self._migrar()
        self.assertEqual(ajuste.garantia_texto, 'La mía')
        self.assertFalse(ajuste.usar_oferta_diaria)
        self.assertEqual(ajuste.oferta_diaria_producto_ids, self.crema)

    def test_con_la_tienda_de_impulso_apagada_no_hace_nada(self):
        ajuste = self._ajuste(**{**APAGADAS, 'activo': False})
        self._migrar()
        self.assertFalse(ajuste.usar_paquetes or ajuste.usar_oferta_diaria)
