"""La migración que enciende la Tienda de impulso con lo que no necesita una cifra del dueño."""
import importlib.util

from odoo import Command
from odoo.addons.dcasa_impulso.tests.test_impulso import _Base
from odoo.tests import HttpCase, tagged
from odoo.tools.misc import file_path


@tagged('post_install', '-at_install')
class TestEncender(_Base, HttpCase):

    def setUp(self):
        super().setUp()
        spec = importlib.util.spec_from_file_location(
            'mig_encender', file_path('dcasa_ficha_venta/migrations/19.0.1.1.0/post-migrate.py'))
        self.migracion = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.migracion)

    def _encendidos(self, ajuste):
        return {campo[5:] for campo in ajuste._fields if campo.startswith('usar_') and ajuste[campo]}

    def test_no_despierta_lo_que_ya_estaba_escrito(self):
        producto = self.env['product.template'].create({
            'name': 'Crema de prueba', 'list_price': 60, 'type': 'consu', 'is_published': True, 'sale_ok': True,
            'taxes_id': [Command.clear()]})
        ajuste = self._ajuste(
            activo=False, usar_envio_gratis=True, envio_gratis_desde=20, usar_promos=True, usar_paquetes=True,
            usar_oferta_diaria=True, oferta_diaria_producto_ids=[Command.set(producto.ids)],
            usar_pago_adelantado=True, pago_adelantado_pct=5, usar_fecha_entrega=True, entrega_dias_max=3)
        promo = {'impulso_id': ajuste.id, 'alcance': 'todo'}
        self.env['dcasa.impulso.promo'].create([
            {**promo, 'lleva': 2, 'paga': 1}, {**promo, 'tipo': 'paquete', 'ahorro_2': 6}])
        self.migracion.migrate(self.env.cr, '19.0.1.0.0')
        self.assertTrue(ajuste.activo)
        self.assertEqual(self._encendidos(ajuste), set(self.migracion.ENCENDER))
        sitio = self._sitio()
        self.assertFalse(sitio._impulso_umbral_envio() or sitio._cierre_umbral_envio() or sitio._entrega_estimada()
                         or sitio._impulso_oferta_diaria()[0] or producto._impulso_promo(sitio)
                         or producto._paquete(sitio))
        orden = self.env['sale.order'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Cliente'}).id, 'website_id': sitio.id,
            'order_line': [Command.create({'product_id': producto.product_variant_id.id, 'product_uom_qty': 2})]})
        self.assertEqual(orden.amount_total, 120)
        self.assertEqual(ajuste.envio_gratis_desde, 20, 'El monto escrito no se borra')
        for ruta in ('/', producto.website_url):
            self.assertEqual(self.url_open(ruta).status_code, 200)

    def test_si_ya_la_encendieron_a_mano_no_toca_nada(self):
        ajuste = self._ajuste(activo=True, usar_promos=True, usar_portada=False)
        antes = self._encendidos(ajuste)
        self.migracion.migrate(self.env.cr, '19.0.1.0.0')
        self.assertEqual(self._encendidos(ajuste), antes)

    def test_sin_ajustes_guardados_los_crea(self):
        self.env['dcasa.impulso'].search([]).unlink()
        self.migracion.migrate(self.env.cr, '19.0.1.0.0')
        self.assertEqual(self._encendidos(self.env['dcasa.impulso'].search([])), set(self.migracion.ENCENDER))
