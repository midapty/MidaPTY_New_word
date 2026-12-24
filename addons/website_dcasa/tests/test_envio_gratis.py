"""«Envío gratis en todo Panamá» (2026-12-22): un interruptor del sitio para el carrito y el anuncio, juntos."""
from odoo.addons.dcasa_base import aplicar_sin_itbms, volver_a_cobrar_itbms
from odoo.tests import HttpCase, TransactionCase, tagged

from ..models.envio_gratis import NOMBRE_DEL_ENVIO_GRATIS
from .test_plazo_entrega import PlazoDatos, PlazoEnLaTienda


@tagged('post_install', '-at_install')
class TestEnvioGratisPedido(PlazoDatos, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_plazo()

    def linea(self, orden):
        return orden.order_line.filtered('is_delivery')

    def test_de_fabrica_apagado_y_por_cotizar(self):
        self.assertFalse(self.env['website'].new({}).dcasa_envio_gratis)
        orden = self.orden_web(self.domicilio)
        self.assertTrue(self.domicilio._dcasa_sale_por_cotizar(orden))
        self.assertEqual(self.linea(orden).name, self.domicilio.name)
        self.assertFalse(self.linea(orden).dcasa_envio_gratis)

    def test_encendido_la_entrega_a_domicilio_es_gratis(self):
        self.website.dcasa_envio_gratis = True
        orden = self.orden_web(self.domicilio)
        total = orden.amount_total - self.linea(orden).price_total
        self.assertFalse(self.domicilio._dcasa_sale_por_cotizar(orden))
        self.assertNotIn('cotizamos', self.domicilio._dcasa_nombre_en_la_tienda(orden))
        self.assertEqual(self.linea(orden).name, NOMBRE_DEL_ENVIO_GRATIS)
        self.assertTrue(self.linea(orden).dcasa_envio_gratis)
        self.assertEqual(orden.amount_total, total, 'el envío no suma nada')

    def test_el_pedido_de_antes_conserva_su_envio_gratis(self):
        self.website.dcasa_envio_gratis = True
        orden = self.orden_web(self.domicilio)
        self.website.dcasa_envio_gratis = False
        self.assertTrue(self.linea(orden).dcasa_envio_gratis)

    def test_retiro_y_pedido_a_mano_no_cambian(self):
        self.website.dcasa_envio_gratis = True
        self.assertFalse(self.linea(self.orden_web(self.retiro)).dcasa_envio_gratis)
        a_mano = self.orden_web(self.domicilio, web=False)
        self.assertFalse(self.linea(a_mano).dcasa_envio_gratis)
        self.assertEqual(self.linea(a_mano).name, self.domicilio.name)


@tagged('post_install', '-at_install')
class TestEnvioGratisPaginas(PlazoEnLaTienda, HttpCase):

    def setUp(self):
        super().setUp()
        self.preparar_pago()
        self.preparar_tienda()

    def test_la_ficha_dice_lo_mismo_que_el_interruptor(self):
        for encendido in (False, True):
            with self.subTest(encendido=encendido):
                self.website.sudo().dcasa_envio_gratis = encendido
                ficha = self.url_open(self.mueble.product_tmpl_id.website_url).text
                self.assertEqual('Envío gratis en todo Panamá' in ficha, encendido)
                self.assertEqual('Costo y fecha por WhatsApp' in ficha, not encendido)

    def test_paso_de_entrega_y_resumen_sin_por_cotizar(self):
        self.website.sudo().dcasa_envio_gratis = True
        orden = self.llenar_el_carrito()
        self.elegir_entrega(self.domicilio)
        self.assertEqual(orden.carrier_id, self.domicilio)
        self.assertTrue(orden.order_line.filtered('is_delivery').dcasa_envio_gratis)
        for ruta in ('/shop/checkout', '/shop/payment'):
            with self.subTest(ruta=ruta):
                html = self.url_open(ruta).text
                self.assertNotIn('o_dcasa_por_cotizar', html)
                self.assertNotIn('por cotizar', html)
                self.assertNotIn('te cotizamos por WhatsApp', html)

    def test_apagado_sigue_por_cotizar(self):
        self.llenar_el_carrito()
        self.elegir_entrega(self.domicilio)
        self.assertIn('o_dcasa_por_cotizar', self.url_open('/shop/checkout').text)

    def test_con_el_itbms_apagado_ni_la_ficha_ni_los_terminos_lo_nombran(self):
        rutas = (self.mueble.product_tmpl_id.website_url, '/terminos')
        for ruta in rutas:
            self.assertIn('+ ITBMS', self.url_open(ruta).text, ruta)
        aplicar_sin_itbms(self.env)
        for ruta in rutas:
            self.assertNotIn('+ ITBMS', self.url_open(ruta).text, ruta)
        volver_a_cobrar_itbms(self.env)
        for ruta in rutas:
            self.assertIn('+ ITBMS', self.url_open(ruta).text, ruta)
