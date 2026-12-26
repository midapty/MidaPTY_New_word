"""Datos, entrega y pago en una sola página, y el envío a la vista desde el carrito (docs/CIERRE_DE_VENTA.md)."""
import re

from lxml.html import fromstring as html_fromstring

from odoo import Command
from odoo.addons.website_dcasa.tests.test_plazo_entrega import PlazoEnLaTienda
from odoo.tests import HttpCase, tagged

PAGINA = '/shop/payment'


class PaginaComun(PlazoEnLaTienda, HttpCase):

    def setUp(self):
        super().setUp()
        self.preparar_pago()
        self.preparar_tienda()
        self.website.dcasa_flete_activo = False
        if 'dcasa_zonas_activo' in self.website._fields:
            self.website.dcasa_zonas_activo = False      # el envío por provincia tiene su prueba en dcasa_envio_zonas
        self.ajuste = self.env['dcasa.impulso'].search([('website_id', '=', self.website.id)]) \
            or self.env['dcasa.impulso'].create({'website_id': self.website.id})
        self.ajuste.write({
            'activo': True, 'usar_pago_una_pagina': True, 'usar_envio_carrito': True, 'usar_opiniones_pago': False,
            'usar_pago_adelantado': False, 'usar_extra_pago': False, 'garantia_texto': False})
        self.panama = self.env.ref('base.pa')
        self.env.flush_all()

    def abrir(self, ruta, **opciones):
        self.env.flush_all()
        respuesta = self.url_open(ruta, **opciones)
        self.env.invalidate_all()
        return respuesta

    def anonimo(self, orden):
        return orden.partner_id == self.website.user_id.sudo().partner_id

    def carrito_sin_cuenta(self):
        self.authenticate(None, None)
        self.make_jsonrpc_request('/shop/cart/add', {
            'product_template_id': self.mueble.product_tmpl_id.id, 'product_id': self.mueble.id, 'quantity': 1})
        orden = self.env['sale.order'].search([('website_id', '=', self.website.id)], order='id desc', limit=1)
        self.assertTrue(self.anonimo(orden))
        return orden

    def guardar_direccion(self, orden, **cambios):
        csrf = re.search(r'csrf_token: "([^"]+)"', self.abrir(PAGINA).text).group(1)
        respuesta = self.abrir('/shop/address/submit', data={
            'csrf_token': csrf, 'address_type': 'billing', 'use_delivery_as_billing': 'true',
            'country_id': self.panama.id, 'name': 'Compradora De Prueba', 'email': 'compradora.pagina@example.com',
            'phone': '6777-0911', 'street': 'Calle De Prueba 3', 'city': 'Bethania',
            'dcasa_referencia': 'Casa 24', **cambios})
        datos = respuesta.json()
        self.assertFalse(datos.get('invalid_fields') or datos.get('messages'), datos)
        self.env.invalidate_all()
        self.assertFalse(self.anonimo(orden))
        return datos

    def permiso_de_cobro(self, html):
        """El permiso (``access_token``) con el que el formulario de pago abre un cobro."""
        forma = html_fromstring(html).xpath('//form[@id="o_payment_form"]')
        return forma[0].get('data-access-token') if forma else ''

    def intentar_cobrar(self, orden):
        proveedor = self.env.ref('payment.payment_provider_transfer')
        return self.url_open(f'/shop/payment/transaction/{orden.id}', json={
            'jsonrpc': '2.0', 'method': 'call', 'params': {
                'access_token': orden._portal_ensure_token(), 'provider_id': proveedor.id,
                'payment_method_id': proveedor.payment_method_ids[:1].id, 'token_id': None, 'flow': 'redirect',
                'tokenization_requested': False, 'landing_route': '/shop/payment/validate',
                'is_validation': False}}).json()


@tagged('post_install', '-at_install')
class TestPagoEnUnaPagina(PaginaComun):

    def test_nace_apagado(self):
        nuevo = self.env['dcasa.impulso'].create({'website_id': self.env['website'].create({'name': 'Otro'}).id})
        for campo in ('usar_pago_una_pagina', 'usar_envio_carrito', 'usar_opiniones_pago', 'garantia_texto'):
            self.assertFalse(nuevo[campo], campo)

    def test_apagado_el_pago_va_por_pasos_como_siempre(self):
        self.ajuste.write({'usar_pago_una_pagina': False, 'usar_envio_carrito': False})
        self.carrito_sin_cuenta()
        for ruta in (PAGINA, '/shop/checkout'):
            respuesta = self.abrir(ruta)
            self.assertIn('/shop/address', respuesta.url, 'primero la dirección')
            self.assertNotIn('o_una_', respuesta.text)
        orden = self.llenar_el_carrito()
        self.elegir_entrega(self.domicilio)
        respuesta = self.abrir('/shop/checkout')
        self.assertIn('/shop/checkout', respuesta.url)
        self.assertNotIn('o_una_', respuesta.text)
        html = self.abrir(PAGINA).text
        self.assertNotIn('id="o_una_', html)
        self.assertIn('address_on_payment', html)
        self.assertTrue(self.permiso_de_cobro(html))
        self.assertTrue(orden.carrier_id)

    def test_sin_cuenta_todo_sale_junto_y_todavia_no_se_puede_cobrar(self):
        orden = self.carrito_sin_cuenta()
        respuesta = self.abrir('/shop/checkout?try_skip_step=true')
        self.assertTrue(respuesta.url.endswith(PAGINA), respuesta.url)
        arbol = html_fromstring(respuesta.text)
        for nodo in ('o_una_direccion', 'o_una_entrega'):
            self.assertEqual(len(arbol.xpath(f'//*[@id="{nodo}"]')), 1, nodo)
        self.assertEqual(len(arbol.xpath('//form[contains(@class, "address_autoformat")]')), 1, 'un solo formulario')
        self.assertTrue(arbol.xpath('//input[@name="o_delivery_radio"]'), 'cómo te llega, desde el principio')
        self.assertEqual(len(arbol.xpath('//h1')), 1)
        self.assertFalse(arbol.xpath('//button[@name="o_payment_submit_button"]'),
                         'el botón de cobrar no existe hasta que hay dirección')
        self.assertTrue(arbol.xpath('//button[contains(@class, "o_una_pagar")]'))
        self.assertFalse(self.permiso_de_cobro(respuesta.text))
        self.assertTrue(orden.carrier_id, 'la entrega preferida ya va en el total')

    def test_sin_direccion_no_se_cobra_ni_mandando_la_peticion_a_mano(self):
        orden = self.carrito_sin_cuenta()
        self.abrir(PAGINA)
        with self.assertLogs('odoo.http', 'WARNING') as _registro:
            respuesta = self.intentar_cobrar(orden)
        self.assertIn('Falta tu dirección', str(respuesta.get('error')))
        self.assertFalse(orden.transaction_ids)

    def test_guardar_la_direccion_y_pagar_en_la_misma_pagina(self):
        orden = self.carrito_sin_cuenta()
        self.guardar_direccion(orden)
        for ruta in (PAGINA, '/shop/checkout', '/shop/address'):
            respuesta = self.abrir(ruta)
            self.assertTrue(respuesta.url.endswith(PAGINA), (ruta, respuesta.url))
        arbol = html_fromstring(respuesta.text)
        self.assertFalse(arbol.xpath('//*[@id="o_una_direccion"]'))
        self.assertIn('Calle De Prueba 3', arbol.xpath('//*[@id="o_una_entrega"]')[0].text_content())
        self.assertTrue(arbol.xpath('//button[@name="o_payment_submit_button"]'))
        self.assertTrue(self.permiso_de_cobro(respuesta.text))
        self.assertEqual(arbol.xpath('//*[@id="o_una_estado"]')[0].get('data-total'), f'{orden.amount_total:.2f}')
        self.assertNotIn('error', self.intentar_cobrar(orden))
        self.assertEqual(orden.transaction_ids.amount, orden.amount_total)

    def test_editar_la_direccion_abre_el_formulario_sin_permiso_de_cobro(self):
        orden = self.carrito_sin_cuenta()
        self.guardar_direccion(orden)
        respuesta = self.abrir(f'/shop/address?partner_id={orden.partner_shipping_id.id}&address_type=delivery')
        self.assertTrue(respuesta.url.endswith(f'{PAGINA}?direccion=1'), respuesta.url)
        self.assertIn('Calle De Prueba 3', respuesta.text)
        self.assertIn('id="o_una_direccion"', respuesta.text)
        self.assertFalse(self.permiso_de_cobro(respuesta.text))
        html = self.abrir(PAGINA, headers={'X-Tienda-Direccion': '1'}).text
        self.assertIn('id="o_una_direccion"', html, 'al refrescar el total el formulario abierto no se pierde')

    def test_volver_a_mandar_el_formulario_corrige_la_misma_direccion(self):
        """Se fue la señal después de guardar: el segundo toque no puede dejar el envío en la dirección vieja."""
        orden = self.carrito_sin_cuenta()
        self.guardar_direccion(orden, street='Calle Equivocada 1', tienda_una_pagina='1')
        destino = orden.partner_shipping_id
        self.guardar_direccion(orden, street='Calle Corregida 2', tienda_una_pagina='1')
        self.assertEqual((orden.partner_shipping_id, orden.partner_invoice_id), (destino, destino))
        self.assertEqual(destino.street, 'Calle Corregida 2')

    def test_la_pagina_dice_que_entrega_esta_viendo(self):
        orden = self.carrito_sin_cuenta()
        arbol = html_fromstring(self.abrir(PAGINA).text)
        self.assertEqual(arbol.xpath('//*[@id="o_una_estado"]')[0].get('data-entrega'), str(orden.carrier_id.id))

    def test_una_direccion_ajena_no_se_ensena(self):
        ajena = self.env['res.partner'].create({
            'name': 'Vecina Ajena', 'street': 'Calle Secreta 99', 'city': 'David', 'country_id': self.panama.id})
        orden = self.carrito_sin_cuenta()
        self.guardar_direccion(orden)
        for ruta in (f'{PAGINA}?direccion=1&partner_id={ajena.id}', f'{PAGINA}?partner_id={ajena.id}'):
            self.assertNotIn('Calle Secreta 99', self.abrir(ruta).text)

    def test_con_cuenta_salen_sus_direcciones_y_paga(self):
        orden = self.llenar_el_carrito()
        orden.partner_shipping_id._dcasa_poner_escrita(referencia='Casa verde')
        respuesta = self.abrir('/shop/checkout?try_skip_step=true')
        self.assertTrue(respuesta.url.endswith(PAGINA), respuesta.url)
        self.assertNotIn('id="o_una_direccion"', respuesta.text)
        self.assertIn('Calle de prueba 5', respuesta.text)
        self.assertTrue(self.permiso_de_cobro(respuesta.text))
        self.assertIn('/shop/address', self.abrir('/shop/address?address_type=delivery').url,
                      'agregar otra dirección sigue en su pantalla')

    def test_una_cuenta_sin_pais_ve_las_provincias_de_la_tienda(self):
        self.env['res.country.state'].create({'name': 'Provincia De Prueba', 'code': 'PRX',
                                              'country_id': self.website.company_id.country_id.id})
        self.cliente.write({'country_id': False, 'street': False, 'city': False})
        self.llenar_el_carrito()
        arbol = html_fromstring(self.abrir(PAGINA).text)
        self.assertTrue(arbol.xpath('//*[@id="o_una_direccion"]'))
        self.assertIn('Provincia De Prueba', arbol.xpath('//select[@name="state_id"]')[0].text_content())

    def test_el_carrito_vacio_no_abre_el_pago(self):
        self.authenticate(None, None)
        self.assertNotIn('/shop/payment', self.abrir(PAGINA).url)

    def test_la_garantia_y_las_opiniones_solo_si_existen(self):
        self.llenar_el_carrito()
        html = self.abrir(PAGINA).text
        self.assertNotIn('o_una_garantia', html)
        self.assertNotIn('o_una_opiniones', html)
        self.ajuste.write({'garantia_texto': 'Frase <b>de prueba</b>', 'usar_opiniones_pago': True})
        Resena = self.env['dcasa.resena']
        comun = {'product_tmpl_id': self.mueble.product_tmpl_id.id}
        for texto, estado in (('Opinión publicada', 'aprobada'), ('Opinión sin revisar', 'pendiente')):
            Resena.create({**comun, 'partner_id': self.env['res.partner'].create({'name': texto}).id,
                           'estrellas': 2, 'texto': texto, 'estado': estado})
        html = self.abrir(PAGINA).text
        self.assertIn('Frase &lt;b&gt;de prueba&lt;/b&gt;', html, 'el texto va escapado')
        self.assertIn('Opinión publicada', html, 'también las de pocas estrellas')
        self.assertNotIn('Opinión sin revisar', html)


@tagged('post_install', '-at_install')
class TestEnvioDesdeElCarrito(PaginaComun):

    def test_el_carrito_ya_trae_la_entrega(self):
        orden = self.carrito_sin_cuenta()
        self.assertFalse(orden.carrier_id)
        self.abrir('/shop/cart')
        self.assertTrue(orden.carrier_id)
        linea = orden._cierre_entrega_linea()
        self.assertEqual(linea['monto'], orden.amount_delivery)
        self.assertNotIn('>Dirección</', self.abrir('/shop/cart').text, 'el carrito no anuncia un paso que no existe')
        self.assertIn(linea['nombre'], self.abrir('/shop/cart').text)
        self.ajuste.usar_carrito_lateral = True
        self.assertIn(linea['nombre'], self.abrir('/impulso/carrito').text)

    def test_apagado_el_carrito_no_pone_entrega(self):
        self.ajuste.usar_envio_carrito = False
        orden = self.carrito_sin_cuenta()
        self.abrir('/shop/cart')
        self.assertFalse(orden.carrier_id)
        self.assertIsNone(orden._cierre_entrega_linea())

    def test_la_que_escogio_el_cliente_se_respeta(self):
        orden = self.llenar_el_carrito()
        for metodo in (self.retiro, self.domicilio):
            orden._set_delivery_method(metodo)
            self.abrir('/shop/cart')
            self.assertEqual(orden.carrier_id, metodo)

    def test_si_el_precio_depende_de_la_direccion_lo_dice_sin_un_numero(self):
        self.website.dcasa_flete_activo = True
        orden = self.carrito_sin_cuenta()
        self.assertTrue(orden._cierre_envio_espera_direccion())
        html = self.abrir('/shop/cart').text
        self.assertFalse(orden.carrier_id)
        self.assertIn('Lo ves al poner tu dirección', html)
        pago = html_fromstring(self.abrir(PAGINA).text)
        self.assertEqual(pago.xpath('//*[@id="o_una_estado"]')[0].get('data-sin-envio'), '1')
        self.assertFalse(pago.xpath('//input[@name="o_delivery_radio"]'))

    def test_un_servicio_no_habla_de_entrega(self):
        servicio = self.env['product.product'].create({
            'name': 'Servicio de prueba', 'type': 'service', 'list_price': 5, 'is_published': True,
            'taxes_id': [Command.clear()]})
        orden = self.env['sale.order'].create({
            'partner_id': self.cliente.id, 'website_id': self.website.id,
            'order_line': [Command.create({'product_id': servicio.id})]})
        self.assertIsNone(orden._cierre_entrega_linea())
        orden._cierre_poner_entrega()
        self.assertFalse(orden.carrier_id)
