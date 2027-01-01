"""Las dos entregas de la tienda web y el flete hasta la empresa de transporte (models/flete.py).

De fábrica está APAGADO y sin reglas de negocio: sin flete, sin nombre de empresa, sin zonas vetadas y sin hora de corte
(``TestFleteApagadoDeFabrica``). El resto de las pruebas enciende las dos entregas con valores DE PRUEBA (un flete de
$5, la empresa «Transportes Zeta», la zona «Zona Vetada» y el corte a las 12): el cliente escoge entre A «Te lo llevamos
a tu casa» (la tabla, con la casa marcada en el mapa; sin precio no se paga) y B «Lo retiras en una sucursal de…» (el
flete del ajuste, la casilla obligatoria). El flete nunca reemplaza la entrega a domicilio. «Retiro en tienda», sin
cambios."""
from datetime import datetime
from unittest.mock import patch

from odoo import Command
from odoo.addons.website_dcasa.tests.chrome_movil import ChromeMovilCase
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, new_test_user, tagged

from ..models import flete
from .common import CERCA, UbicacionCase

# Valores DE PRUEBA (los de verdad los escribe Gerencia en Ajustes › Tienda en línea; de fábrica no hay ninguno).
EMPRESA = 'Transportes Zeta'
OPCION_B = f'Lo retiras en una sucursal de {EMPRESA}'
RETIRO_B = f'Retiro en sucursal de {EMPRESA}'
ANTES = 'Antes de las 12 m.: sale hoy (lo más probable).'
DESPUES = 'Después de las 12 m.: sale mañana (lo más probable).'
ENCENDIDO = {
    'dcasa_flete_activo': True, 'dcasa_flete_transporte': 5.0, 'dcasa_flete_empresa': EMPRESA,
    'dcasa_flete_zonas_sin_entrega': 'Zona Vetada, Comarca Lejána; distrito vetado', 'dcasa_flete_hora_corte': 12,
    'dcasa_flete_texto_antes': ANTES, 'dcasa_flete_texto_despues': DESPUES,
    'dcasa_flete_texto_que': flete.QUE_DE_FABRICA, 'dcasa_flete_texto_transporte': flete.TRANSPORTE_DE_FABRICA,
    'dcasa_flete_texto_casilla': flete.CASILLA_DE_FABRICA, 'dcasa_flete_texto_resumen': flete.RESUMEN_DE_FABRICA,
    'dcasa_transporte_categ_excluidas_ids': [Command.clear()],
}


@tagged('post_install', '-at_install')
class TestFleteApagadoDeFabrica(UbicacionCase):
    """De fábrica la tienda se comporta como siempre: nada de este módulo frena ni cambia una compra."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['website']._dcasa_entregas()
        Carrier = cls.env['delivery.carrier'].sudo()
        cls.domicilio = Carrier.search([('dcasa_por_cotizar', '=', True), ('is_published', '=', True)], limit=1)
        cls.sitio = cls.env['website'].get_current_website()
        cls.producto = cls.env['product.product'].create(
            {'name': 'Producto de prueba flete apagado', 'type': 'consu', 'list_price': 300})
        diario = cls.env['account.journal'].search([('type', '=', 'bank')], limit=1)
        cls.proveedor = cls.env['payment.provider'].create(
            {'name': 'Pasarela de prueba flete apagado', 'code': 'none', 'journal_id': diario.id})
        cls.metodo = cls.env.ref('payment.payment_method_card')

    def _carrito(self, cliente):
        orden = self.env['sale.order'].create({
            'partner_id': cliente.id, 'website_id': self.sitio.id,
            'order_line': [Command.create({'product_id': self.producto.id, 'product_uom_qty': 1})]})
        orden._set_delivery_method(self.domicilio)
        return orden

    def test_de_fabrica_no_hay_reglas_de_negocio(self):
        nuevo = self.env['website'].create({'name': 'Sitio nuevo flete'})
        for sitio in (nuevo, self.sitio):
            self.assertFalse(sitio.dcasa_flete_activo, 'apagado')
            self.assertEqual(sitio.dcasa_flete_transporte, 0.0, 'sin monto inventado')
            self.assertFalse(sitio.dcasa_flete_empresa, 'sin transportista nombrado')
            self.assertFalse(sitio.dcasa_flete_zonas_sin_entrega, 'sin zona vetada')
            self.assertEqual(sitio._dcasa_flete_hora_corte(), 0, 'sin hora de corte')
            self.assertFalse(sitio.dcasa_flete_texto_antes)
            self.assertFalse(sitio.dcasa_flete_texto_despues)
            self.assertFalse(sitio.dcasa_transporte_categ_excluidas_ids)
            self.assertEqual(sitio._dcasa_flete_empresa(), 'la empresa de transporte')
        self.assertEqual(flete.FLETE_DE_FABRICA, 0.0)
        self.assertFalse(self.env['delivery.carrier'].sudo().with_context(active_test=False).search(
            [('dcasa_transporte', '=', True)]), 'apagado no se crea el método de la empresa de transporte')
        self.assertFalse(self.env['website']._dcasa_transporte_preparar(), 'ni al actualizar')

    def test_apagado_la_compra_a_domicilio_sin_casa_ni_precio_se_paga_como_siempre(self):
        """Lo que encendido se frenaría (dirección escrita, sin punto, sin precio de la tabla, sin correo): apagado no
        se frena ni cambia nada."""
        cliente = self.env['res.partner'].create({'name': 'Cliente flete apagado', 'phone': '+507 6555-0190',
                                                  'city': 'Zona Vetada'})
        orden = self._carrito(cliente)
        self.assertFalse(orden._dcasa_flete_activo())
        self.assertEqual(orden._dcasa_flete_estado(), '')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self.assertEqual(orden._dcasa_flete_bloqueo_de_la_tienda(), '')
        self.assertFalse(orden._dcasa_destino_sin_entrega())
        self.assertIn(self.domicilio, orden._get_delivery_methods(), 'la entrega a domicilio sale como siempre')
        self.assertFalse(orden._get_delivery_methods().filtered('dcasa_transporte'))
        self.assertEqual(orden._dcasa_flete_texto_compra(), '')
        self.assertEqual(orden._dcasa_flete_titulo_compra(), '')
        self.assertEqual(orden._dcasa_flete_textos(), {})
        self.assertEqual(orden._dcasa_domicilio_despacho_texto(), '')
        self.assertFalse(orden.dcasa_entrega_opcion)
        self.assertEqual(orden._dcasa_entrega_como(), self.domicilio.name, 'Mi cuenta: el nombre del método, como hoy')
        self.assertNotIn('Entrega', dict(orden._dcasa_datos()))
        self.assertFalse(orden._dcasa_flete_conservar_envio(self.domicilio))
        orden._check_cart_is_ready_to_be_paid()
        self.env['payment.transaction'].create({
            'provider_id': self.proveedor.id, 'payment_method_id': self.metodo.id, 'amount': orden.amount_total,
            'currency_id': orden.currency_id.id, 'partner_id': orden.partner_id.id, 'operation': 'online_direct',
            'sale_order_ids': [Command.set(orden.ids)]})

    def test_apagado_el_metodo_no_sale_aunque_exista_y_el_checkout_no_cambia(self):
        metodo = self.env['delivery.carrier'].sudo()._dcasa_transporte_crear()
        self.sitio.dcasa_flete_transporte = 5.0                    # con monto pero apagado: tampoco
        orden = self._carrito(self.env['res.partner'].create({'name': 'Cliente flete apagado 2'}))
        self.assertFalse(metodo._is_available_for_order(orden))
        self.assertNotIn(metodo, orden._get_delivery_methods())
        html = str(self.env['ir.ui.view']._render_template('website_sale.delivery_form', {
            'delivery_methods': orden._get_delivery_methods(), 'selected_dm_id': orden.carrier_id.id,
            'order': orden, 'website_sale_order': orden, 'website': self.sitio}))
        for nuevo in ('Te lo llevamos a tu casa', 'o_dcasa_flete', 'o_dcasa_marcar_casa', 'o_dcasa_falta_casa',
                      'o_dcasa_domicilio_despacho', 'o_dcasa_opcion_nombre'):
            self.assertNotIn(nuevo, html)
        self.assertIn('o_dcasa_por_cotizar', html, 'sin precio del punto sigue «por cotizar», como hoy')
        self.assertNotIn('o_dcasa_entrega_destino', html)
        # Con la casa marcada y precio de la tabla: «Entrega a domicilio» y «Hasta <lugar>, <distrito>», como siempre.
        cliente = self.env['res.partner'].create({'name': 'Cliente flete apagado 3', 'phone': '+507 6555-0191'})
        cliente._dcasa_poner_ubicacion(*CERCA, 'gps', precision=8, referencia='Casa 3', confirmada=True)
        con_casa = self._carrito(cliente)
        html = str(self.env['ir.ui.view']._render_template('website_sale.delivery_form', {
            'delivery_methods': con_casa._get_delivery_methods(), 'selected_dm_id': con_casa.carrier_id.id,
            'order': con_casa, 'website_sale_order': con_casa, 'website': self.sitio}))
        self.assertIn('>Entrega a domicilio</span>', html)
        self.assertIn('o_dcasa_entrega_destino', html, 'apagado sigue diciendo a dónde va')
        self.assertIn('Hasta Villa Prueba II', html)
        self.assertNotIn('o_dcasa_por_cotizar', html)
        self.assertNotIn('Te lo llevamos a tu casa', html)

    def test_al_encender_se_crea_el_metodo_una_sola_vez(self):
        Carrier = self.env['delivery.carrier'].sudo().with_context(active_test=False)
        self.assertFalse(Carrier.search([('dcasa_transporte', '=', True)]))
        ajustes = self.env['res.config.settings'].create({'dcasa_flete_activo': True, 'dcasa_flete_transporte': 7.5})
        ajustes.execute()
        self.assertTrue(self.sitio.dcasa_flete_activo)
        self.assertEqual(self.sitio.dcasa_flete_transporte, 7.5)
        metodo = Carrier.search([('dcasa_transporte', '=', True)])
        self.assertEqual(len(metodo), 1)
        self.env['res.config.settings'].create({'dcasa_flete_activo': False}).execute()
        self.env['res.config.settings'].create({'dcasa_flete_activo': True}).execute()
        self.assertEqual(Carrier.search([('dcasa_transporte', '=', True)]), metodo, 'una sola vez')

    def test_guardar_los_ajustes_apagado_no_crea_el_metodo(self):
        self.env['res.config.settings'].create({'dcasa_flete_transporte': 7.5}).execute()
        self.assertFalse(self.env['delivery.carrier'].sudo().with_context(active_test=False).search(
            [('dcasa_transporte', '=', True)]))


@tagged('post_install', '-at_install')
class TestFleteWeb(UbicacionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['website']._dcasa_entregas()
        Carrier = cls.env['delivery.carrier'].sudo()
        cls.domicilio = Carrier.search([('dcasa_por_cotizar', '=', True), ('is_published', '=', True)], limit=1)
        cls.transporte = Carrier._dcasa_transporte_crear()
        cls.retiro = Carrier.search([('dcasa_por_cotizar', '=', False), ('dcasa_transporte', '=', False),
                                     ('is_published', '=', True), ('delivery_type', '=', 'fixed')], limit=1)
        cls.sitio = cls.env['website'].get_current_website()
        cls.producto = cls.env['product.product'].create(
            {'name': 'Producto de prueba flete', 'type': 'consu', 'list_price': 300})
        diario = cls.env['account.journal'].search([('type', '=', 'bank')], limit=1)
        cls.proveedor = cls.env['payment.provider'].create(
            {'name': 'Pasarela de prueba flete', 'code': 'none', 'journal_id': diario.id})
        cls.metodo = cls.env.ref('payment.payment_method_card')

    def setUp(self):
        super().setUp()
        self.sitio.write(ENCENDIDO)

    # ------------------------------------------------------------------ ayudas
    def _cliente(self, **valores):
        self.__class__._numero = getattr(self.__class__, '_numero', 100) + 1
        datos = {'name': 'Cliente flete', 'phone': f'+507 6555-{self._numero:04d}',
                 'email': f'cliente.flete{self._numero}@example.com'}
        return self.env['res.partner'].create(dict(datos, **valores))

    def _con_casa(self, **valores):
        cliente = self._cliente(**valores)
        cliente._dcasa_poner_ubicacion(*CERCA, 'gps', precision=8, referencia='Casa 3', confirmada=True)
        return cliente

    def _carrito(self, carrier=None, cliente=None, web=True, aceptado=True, producto=None):
        orden = self.env['sale.order'].create({
            'partner_id': (cliente or self._cliente()).id,
            'website_id': self.sitio.id if web else False,
            'order_line': [Command.create({'product_id': (producto or self.producto).id, 'product_uom_qty': 1})],
        })
        orden._set_delivery_method(carrier or self.transporte)
        if aceptado:
            orden._dcasa_flete_aceptar(True)            # la casilla del paso de entrega (ver test_la_casilla_...)
        return orden

    def _envio(self, orden):
        return orden.order_line.filtered(lambda ln: ln.is_delivery and not ln.dcasa_promocion_envio_id)

    def _transaccion(self, orden):
        return self.env['payment.transaction'].create({
            'provider_id': self.proveedor.id, 'payment_method_id': self.metodo.id, 'amount': orden.amount_total,
            'currency_id': orden.currency_id.id, 'partner_id': orden.partner_id.id, 'operation': 'online_direct',
            'sale_order_ids': [Command.set(orden.ids)]})

    def _no_se_paga(self, orden, motivo):
        self.assertEqual(orden._dcasa_flete_bloqueo(), motivo)
        with self.assertRaises(ValidationError):
            orden._check_cart_is_ready_to_be_paid()     # /shop/payment/transaction (Tilopay incluido)
        with self.assertRaises(ValidationError):
            self._transaccion(orden)                    # enlace de pago, Mi cuenta, portal

    def _sin_precio_de_la_tabla(self, cliente):
        """El punto confirmado cae lejos de todo lugar de la tabla (más de 3 km): sin precio."""
        cliente.sudo().dcasa_ubic_lugar_id = False
        return cliente

    # ------------------------------------------------------------------ los ajustes y el método
    def test_los_textos_de_fabrica_y_el_metodo_de_la_empresa_de_transporte(self):
        nuevo = self.env['website'].create({'name': 'Sitio nuevo flete'})
        self.assertEqual(nuevo._dcasa_flete_texto('dcasa_flete_texto_que'),
                         'lo llevamos de la tienda a la empresa de transporte.')
        self.assertEqual(nuevo._dcasa_flete_texto('dcasa_flete_texto_casilla'),
                         'Entiendo que la empresa de transporte NO lo lleva a mi casa: lo retiro en su sucursal y le '
                         'pago su envío al retirar.')
        self.assertTrue(nuevo._dcasa_flete_texto('dcasa_flete_texto_transporte').startswith('La empresa de transporte'))
        for campo in ('dcasa_flete_texto_que', 'dcasa_flete_texto_transporte', 'dcasa_flete_texto_resumen',
                      'dcasa_flete_texto_casilla'):
            self.assertNotIn('$', nuevo[campo], 'sin cifras: se leen como el precio del envío')
        # El método: publicado, después de la entrega a domicilio y de despacho para Bodega (no es un retiro en tienda).
        self.assertEqual(self.transporte.name, 'Lo retiras en una sucursal de la empresa de transporte')
        self.assertTrue(self.transporte.is_published)
        self.assertFalse(self.transporte.dcasa_por_cotizar)
        self.assertFalse(self.transporte._dcasa_es_domicilio(), 'no lo lleva a la casa')
        self.assertFalse(self.transporte.name.lower().startswith('retiro'), 'Bodega: «Para despachar»')
        if 'dcasa_es_retiro' in self.transporte._fields:
            self.assertFalse(self.transporte.dcasa_es_retiro)
        self.assertEqual(self.env['delivery.carrier']._dcasa_transporte_crear(), self.transporte, 'una sola vez')
        self.assertEqual(self.env['website']._dcasa_transporte_preparar(), self.transporte)
        self.assertEqual(self.transporte.product_id.default_code, 'MID-ENTREGA', 'el producto de la entrega')

    # ------------------------------------------------------------------ A: te lo llevamos a tu casa
    def test_sin_precio_de_la_tabla_a_domicilio_nunca_se_vuelve_flete(self):
        """El punto confirmado sin precio de la tabla: «Te lo llevamos a tu casa» no se puede pagar y el flete no
        aparece solo (el cliente creería que pagó la entrega a su casa)."""
        cliente = self._sin_precio_de_la_tabla(self._con_casa(city='Ciudad de Prueba'))
        orden = self._carrito(self.domicilio, cliente=cliente)
        self.assertEqual(orden._dcasa_flete_estado(), 'sin_precio')
        self.assertFalse(orden.order_line.filtered('dcasa_flete_web'), 'ni flete')
        self.assertFalse(orden.amount_delivery, 'nunca el flete en lugar de la entrega a domicilio')
        self._no_se_paga(orden, 'sin_precio')
        metodos = orden._get_delivery_methods()
        self.assertNotIn(self.domicilio, metodos, 'no sale en la lista')
        self.assertIn(self.transporte, metodos)
        self.assertIn(self.retiro, metodos)
        self.assertEqual(orden._dcasa_flete_bloqueo_de_la_tienda(), 'sin_precio')
        mensaje = orden._dcasa_flete_mensaje('sin_precio')
        self.assertIn(OPCION_B, mensaje)
        self.assertIn('Retiro en tienda', mensaje)
        self.assertIn('WhatsApp', mensaje)
        # Si Odoo tiene que cambiar el método, nunca escoge solo la empresa de transporte: «Retiro en tienda».
        self.assertEqual(orden._get_preferred_delivery_method(metodos), self.retiro)
        # Con un lugar sin revisar a menos de 3 km (la tabla tampoco da precio), lo mismo.
        con_lugar = self._con_casa()
        self.env.cr.execute('UPDATE dcasa_envio_lugar SET revisado = FALSE WHERE id = %s', [self.villa.id])
        self.villa.invalidate_recordset(['revisado'])
        self.assertEqual(self._carrito(self.domicilio, cliente=con_lugar)._dcasa_flete_estado(), 'sin_precio')

    def test_a_domicilio_la_direccion_escrita_no_basta_en_ninguna_provincia(self):
        """Odoo no trae las provincias de Panamá: la dirección escrita no tiene provincia."""
        for ciudad in ('Ciudad de Prueba', 'Chitré', ''):
            cliente = self._cliente(city=ciudad)
            cliente._dcasa_poner_escrita(referencia='Casa 3')
            orden = self._carrito(self.domicilio, cliente=cliente)
            self.assertEqual(orden._dcasa_flete_estado(), 'marcar_casa', ciudad)
            self.assertIn(self.domicilio, orden._get_delivery_methods(), 'sale, con «Marca tu casa»')
            self.assertFalse(orden.order_line.filtered('dcasa_flete_web'))
            self._no_se_paga(orden, 'marcar_casa')
        self.assertIn('Sí, aceptar', orden._dcasa_flete_mensaje('marcar_casa'))
        # Un punto sin confirmar tampoco basta.
        cliente = self._con_casa()
        cliente.sudo().dcasa_ubic_confirmada = False
        self.assertEqual(self._carrito(self.domicilio, cliente=cliente)._dcasa_flete_estado(), 'marcar_casa')

    def test_a_domicilio_con_la_casa_marcada_va_la_tarifa_de_la_tabla(self):
        orden = self._carrito(self.domicilio, cliente=self._con_casa())
        envio = self._envio(orden)
        precio = self.env['dcasa.ubicacion']._precio(self.villa)
        self.assertTrue(precio['con_precio'])
        self.assertEqual(envio.price_unit, precio['total'])
        self.assertFalse(envio.dcasa_flete_web)
        self.assertEqual(envio.dcasa_envio_lugar_id, self.villa)
        self.assertEqual(orden._dcasa_flete_estado(), '')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self.assertEqual(orden._dcasa_flete_despacho_texto(), '', 'a domicilio no se habla de la empresa de transporte')
        orden._check_cart_is_ready_to_be_paid()
        self._transaccion(orden)

    def test_las_dos_entregas_piden_celular_y_correo(self):
        casos = ((self.domicilio, self._con_casa(email=False)), (self.transporte, self._cliente(phone=False)))
        for carrier, cliente in casos:
            orden = self._carrito(carrier, cliente=cliente)
            self._no_se_paga(orden, 'sin_contacto')
            self.assertIn('celular y tu correo', orden._dcasa_flete_mensaje('sin_contacto'))
        self._transaccion(self._carrito(self.retiro, cliente=self._cliente(email=False)))   # retiro: como siempre

    def test_marcar_la_casa_cambia_a_domicilio_desde_el_retiro_pero_no_desde_la_empresa_de_transporte(self):
        cliente = self._cliente()
        retiro = self._carrito(self.retiro, cliente=cliente)
        cliente._dcasa_poner_ubicacion(*CERCA, 'gps', precision=8, referencia='Casa 3', confirmada=True)
        self.assertTrue(retiro._dcasa_ubic_elegir_domicilio())
        self.assertEqual(retiro.carrier_id, self.domicilio)
        transporte = self._carrito(cliente=cliente)
        self.assertFalse(transporte._dcasa_ubic_elegir_domicilio(), 'esa opción la escogió el cliente')
        self.assertEqual(transporte.carrier_id, self.transporte)
        # Sin precio de la tabla para el punto, tampoco se pasa sola a domicilio.
        otro = self._cliente()
        lejos = self._carrito(self.retiro, cliente=otro)
        otro._dcasa_poner_ubicacion(*CERCA, 'gps', precision=8, referencia='Casa 3', confirmada=True)
        otro.sudo().dcasa_ubic_lugar_id = False
        self.assertFalse(lejos._dcasa_ubic_elegir_domicilio())

    def test_la_venta_web_que_atiende_una_vendedora_no_se_frena(self):
        """Una compra web que termina atendiendo una vendedora: ella pone el envío a mano (de cortesía, $0) y el
        cliente paga por el enlace de pago, Mi cuenta o un abono. No se le exige la casa en el mapa ni el correo."""
        orden = self._carrito(self.domicilio, cliente=self._cliente(email=False, city='Chitré'))
        self.assertEqual(orden._dcasa_flete_bloqueo(), 'marcar_casa', 'el $0 que puso la tienda sola sí se frena')
        envio = self._envio(orden)
        self.assertFalse(envio._dcasa_envio_de_persona())
        envio.with_user(self.gerencia_envios).write({'price_unit': 0, 'name': 'Envío de cortesía'})
        envio.invalidate_recordset()
        self.assertTrue(envio._dcasa_envio_de_persona())
        self.assertTrue(envio._dcasa_envio_ajeno(), 'Juan y Daniel no lo reemplazan')
        self.assertTrue(orden._dcasa_flete_atendida_por_persona())
        self.assertEqual(orden._dcasa_flete_estado(), '')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self._transaccion(orden)

    def test_fuera_del_checkout_el_mensaje_no_manda_al_paso_de_entrega(self):
        orden = self._carrito(aceptado=False)
        self.assertIn('paso de entrega', orden._dcasa_flete_mensaje('sin_aceptar'))
        with self.assertRaises(ValidationError) as checkout:
            orden._check_cart_is_ready_to_be_paid()
        self.assertIn('paso de entrega', str(checkout.exception))
        with self.assertRaises(ValidationError) as enlace:
            self._transaccion(orden)                    # enlace de pago, Mi cuenta, un abono
        self.assertNotIn('paso de entrega', str(enlace.exception))
        self.assertIn('Este pedido todavía no se puede pagar', str(enlace.exception))
        self.assertIn('WhatsApp', str(enlace.exception))
        for motivo in flete.FRENAN_EL_PAGO + ('sin_contacto', 'sin_aceptar', 'falta_flete', 'otro'):
            mensaje = orden._dcasa_flete_mensaje(motivo, fuera_del_checkout=True)
            self.assertNotIn('paso de entrega', mensaje, motivo)
            self.assertNotIn(EMPRESA, mensaje, motivo)

    def test_si_gerencia_cambia_el_monto_el_carrito_viejo_vuelve_a_sumar_el_flete(self):
        orden = self._carrito()
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self.sitio.dcasa_flete_transporte = 7.0
        self._no_se_paga(orden, 'falta_flete')
        orden._set_delivery_method(self.transporte)                # lo que hace el paso de entrega
        self.assertEqual(self._envio(orden).price_unit, 7.0)
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self._transaccion(orden)

    def test_un_envio_que_puso_una_persona_se_respeta(self):
        orden = self._carrito(self.domicilio)
        self._envio(orden).with_user(self.gerencia_envios).write({'price_unit': 40})   # una persona cotizó el traslado
        self.assertEqual(orden._dcasa_flete_estado(), '')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self._transaccion(orden)

    def test_el_envio_que_ya_calculo_juan_o_andres_se_respeta(self):
        """Flete solo si no se calcula el envío: el envío que Juan/Daniel/la Zona sumaron con
        el lugar de la tabla ya es un envío calculado; el checkout y /shop/payment no lo cambian."""
        self.env['dcasa.juan.ajustes'].sudo().obtener().cotizar_envios = True
        orden = self._carrito(self.domicilio)
        self.assertTrue(orden.sudo()._dcasa_envio_poner(self.villa, 25.0)['puesto'])
        self.assertEqual(orden._dcasa_flete_envio_calculado().dcasa_envio_lugar_id, self.villa)
        self.assertEqual(orden._dcasa_flete_estado(), '')
        self.assertEqual(self.domicilio.rate_shipment(orden)['price'], 25.0, 'el checkout no ve otro monto')
        orden._set_delivery_method(self.domicilio)                 # el checkout al elegir la entrega
        orden._recompute_cart()                                    # lo primero que hace /shop/payment
        envio = self._envio(orden)
        self.assertEqual((envio.price_unit, envio.dcasa_envio_lugar_id), (25.0, self.villa))
        self.assertFalse(orden.order_line.filtered('dcasa_flete_web'), 'ni flete')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        orden._check_cart_is_ready_to_be_paid()
        self._transaccion(orden)
        # Si ya no valen las reglas con que se sumó (Juan sin cotizar envíos), sin la casa marcada no se paga: nunca
        # el flete en su lugar.
        otra = self._carrito(self.domicilio)
        self.assertTrue(otra.sudo()._dcasa_envio_poner(self.villa, 25.0)['puesto'])
        self.env['dcasa.juan.ajustes'].sudo().obtener().cotizar_envios = False
        self.assertFalse(otra._dcasa_flete_envio_calculado())
        otra._recompute_cart()
        self.assertFalse(otra.order_line.filtered('dcasa_flete_web'))
        self.assertEqual(otra._dcasa_flete_bloqueo(), 'marcar_casa')

    def test_el_envio_calculado_a_un_lugar_de_una_zona_sin_entrega_igual_se_bloquea(self):
        self.env['dcasa.juan.ajustes'].sudo().obtener().cotizar_envios = True
        orden = self._carrito(self.domicilio)
        self.assertTrue(orden.sudo()._dcasa_envio_poner(self.villa, 25.0)['puesto'])
        self.villa.sudo().write({'dist': 'Distrito Vetado', 'prov': 'Zona Vetada'})
        self.assertTrue(orden._dcasa_destino_sin_entrega())
        self.assertFalse(orden._dcasa_flete_conservar_envio(self.domicilio))
        self._no_se_paga(orden, 'sin_entrega')

    # ------------------------------------------------------------------ B: la empresa de transporte
    def test_la_empresa_de_transporte_cobra_el_flete_del_ajuste(self):
        orden = self._carrito(cliente=self._cliente(city='Chitré'))
        envio = self._envio(orden)
        self.assertEqual(envio.price_unit, 5.0)
        self.assertTrue(envio.dcasa_flete_web)
        self.assertEqual(envio.name, f'Flete de la tienda a {EMPRESA} (lo retiras en su sucursal)')
        self.assertEqual(orden.amount_delivery, 5.0)
        self.assertEqual(orden._dcasa_flete_estado(), 'flete')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self.assertIn(self.transporte, orden._get_delivery_methods())
        self.assertIn(self.domicilio, orden._get_delivery_methods(), 'las dos opciones, para escoger')
        orden._check_cart_is_ready_to_be_paid()
        self._transaccion(orden)
        # Con la casa marcada, también puede escoger la empresa de transporte (las dos opciones).
        cerca = self._carrito(cliente=self._con_casa())
        self.assertEqual(cerca._dcasa_flete_estado(), 'flete')
        self.assertFalse((self.domicilio | self.transporte) - cerca._get_delivery_methods())

    def test_la_empresa_de_transporte_no_lleva_las_categorias_del_ajuste_ni_sus_subcategorias(self):
        Categoria = self.env['product.public.category']
        padre = Categoria.create({'name': 'Bultos de prueba'})
        hija = Categoria.create({'name': 'Bultos grandes de prueba', 'parent_id': padre.id})
        bulto = self.env['product.product'].create({'name': 'Bulto de prueba', 'type': 'consu', 'list_price': 500,
                                                    'public_categ_ids': [Command.set(hija.ids)]})
        orden = self._carrito(self.retiro, producto=bulto)
        self.assertEqual(orden._dcasa_flete_estado(self.transporte), 'flete', 'de fábrica lleva todo')
        self.sitio.dcasa_transporte_categ_excluidas_ids = [Command.link(padre.id)]
        self.assertEqual(orden._dcasa_flete_estado(self.transporte), 'no_lleva')
        self.assertNotIn(self.transporte, orden._get_delivery_methods())
        forzada = self._carrito(producto=bulto)
        self._no_se_paga(forzada, 'no_lleva')
        self.assertIn('no lleva algo de tu carrito', forzada._dcasa_flete_mensaje('no_lleva'))
        # Con eso en el carrito y sin precio de la tabla para la casa: solo «Retiro en tienda» o WhatsApp.
        cliente = self._sin_precio_de_la_tabla(self._con_casa())
        lejos = self._carrito(self.retiro, cliente=cliente, producto=bulto)
        self.assertFalse(lejos._get_delivery_methods() & (self.domicilio | self.transporte))
        self.assertEqual(lejos._dcasa_flete_bloqueo_de_la_tienda(), 'sin_precio')
        mensaje = lejos._dcasa_flete_mensaje('sin_precio')
        self.assertNotIn(EMPRESA, mensaje)
        self.assertIn('Retiro en tienda', mensaje)
        self.sitio.dcasa_transporte_categ_excluidas_ids = [Command.clear()]
        self.assertEqual(orden._dcasa_flete_estado(self.transporte), 'flete')

    def test_con_el_flete_en_cero_la_empresa_de_transporte_no_sale(self):
        orden = self._carrito()
        self.sitio.dcasa_flete_transporte = 0
        self._no_se_paga(orden, 'sin_flete')
        self.assertNotIn(self.transporte, orden._get_delivery_methods(), 'la opción no sale en el checkout')
        self.assertIn(self.retiro, orden._get_delivery_methods(), '«Retiro en tienda» sigue')
        orden._set_delivery_method(self.retiro)
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self._transaccion(orden)

    def test_un_carrito_viejo_con_el_flete_a_domicilio_no_se_paga(self):
        """Un carrito o un enlace de pago de ayer (a domicilio con el flete): no se abre un pago nuevo."""
        orden = self._carrito()
        orden.sudo().carrier_id = self.domicilio                   # a domicilio con la línea del flete
        self.assertTrue(orden._dcasa_flete_linea())
        self._no_se_paga(orden, 'marcar_casa')
        viejo = self._carrito()
        self._envio(viejo).sudo().write({'price_unit': 0})        # la empresa de transporte sin el flete
        self._no_se_paga(viejo, 'falta_flete')
        viejo._set_delivery_method(self.transporte)                  # lo que hace /shop/payment al rehacer el carrito
        self.assertEqual(viejo.amount_delivery, 5.0)
        self._transaccion(viejo)

    def test_la_empresa_de_transporte_nunca_se_escoge_sola(self):
        orden = self._carrito(self.retiro)
        self.assertEqual(orden._get_preferred_delivery_method(self.transporte | self.domicilio), self.domicilio)
        self.assertEqual(orden._get_preferred_delivery_method(self.transporte), self.transporte, 'si es la única')
        escogida = self._carrito()
        self.assertEqual(escogida._get_preferred_delivery_method(self.retiro | self.transporte), self.transporte,
                         'la que ya escogió se queda')

    # ------------------------------------------------------------------ pagos en curso
    def test_no_tumba_un_pago_en_curso(self):
        orden = self._carrito()
        tx = self._transaccion(orden)
        tx._set_pending()
        self.sitio.dcasa_flete_transporte = 0                      # Gerencia lo cambia con el pago abierto
        orden._dcasa_flete_aceptar(False)
        self.assertEqual(self._envio(orden).price_unit, 5.0, 'con un pago en curso el total no cambia')
        tx._set_done()
        self.assertEqual(tx.state, 'done')
        self.assertEqual(tx.amount, orden.amount_total)

    # ------------------------------------------------------------------ zonas sin entrega
    def test_a_una_zona_sin_entrega_no_se_envia_ni_por_la_empresa_de_transporte(self):
        cliente = self._cliente(dcasa_provincia='Zona Vetada', city='Pueblo de Prueba')
        orden = self._carrito(self.retiro, cliente=cliente)
        metodos = orden._get_delivery_methods()
        self.assertNotIn(self.domicilio, metodos)
        self.assertNotIn(self.transporte, metodos)
        self.assertIn(self.retiro, metodos)
        self.assertEqual(orden._dcasa_flete_bloqueo_de_la_tienda(), 'sin_entrega')
        mensaje = orden._dcasa_flete_mensaje('sin_entrega')
        self.assertIn('no hacemos entregas en tu zona', mensaje)
        self.assertNotIn('Zona Vetada', mensaje, 'el mensaje no nombra ninguna zona')
        self.assertFalse(orden._dcasa_ubic_elegir_domicilio(), 'marcar la casa no la pasa a domicilio')
        self._transaccion(orden)                                   # con retiro sí se paga
        for carrier in (self.domicilio, self.transporte):            # quien la fuerce (un carrito viejo)
            forzada = self._carrito(carrier, cliente=cliente)
            self.assertFalse(forzada.order_line.filtered('dcasa_flete_web'), 'ni flete')
            self._no_se_paga(forzada, 'sin_entrega')
        # Sin zonas escritas (de fábrica), se entrega en todas.
        self.sitio.dcasa_flete_zonas_sin_entrega = False
        self.assertFalse(orden._dcasa_destino_sin_entrega())
        self.assertIn(self.transporte, orden._get_delivery_methods())

    def test_la_zona_sin_entrega_por_el_lugar_de_la_tabla_sin_acentos_ni_mayusculas(self):
        palabras = flete.palabras_de_zonas(ENCENDIDO['dcasa_flete_zonas_sin_entrega'])
        self.assertEqual(palabras, ('zona vetada', 'comarca lejana', 'distrito vetado'))
        self.assertTrue(flete.nombra_zona(palabras, 'ZONA VETADA'))
        self.assertTrue(flete.nombra_zona(palabras, '', 'Comarca Lejana del Norte'))
        self.assertFalse(flete.nombra_zona(palabras, 'Otra Provincia', 'Ciudad de Prueba'))
        self.assertFalse(flete.nombra_zona((), 'Zona Vetada'), 'sin zonas escritas, ninguna')
        self.assertEqual(flete.palabras_de_zonas(''), ())
        self.villa.sudo().write({'dist': 'Distrito Vetado', 'prov': 'Otra'})
        cliente = self._cliente()
        cliente.sudo().dcasa_ubic_lugar_id = self.villa
        orden = self._carrito(self.retiro, cliente=cliente)
        self.assertTrue(orden._dcasa_destino_sin_entrega())

    # ------------------------------------------------------------------ Retiro en tienda y el panel
    def test_con_retiro_en_tienda_nada_cambia(self):
        orden = self._carrito(self.retiro, aceptado=False)
        self.assertFalse(orden.amount_delivery)
        self.assertFalse(orden.order_line.filtered('dcasa_flete_web'))
        self.assertEqual(orden._dcasa_flete_estado(), '')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self.assertEqual(orden._dcasa_flete_despacho_texto(), '')
        self.assertEqual(orden._dcasa_flete_texto_compra(), '')
        self.assertEqual(orden.dcasa_entrega_opcion, 'Retiro en tienda')
        self._transaccion(orden)

    def test_una_cotizacion_que_no_es_de_la_web_no_cambia(self):
        orden = self._carrito(self.domicilio, web=False)
        self.assertFalse(orden.amount_delivery, 'las cotizaciones del panel siguen «por cotizar» como hoy')
        self.assertEqual(orden._dcasa_flete_estado(), '')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')

    # ------------------------------------------------------------------ la casilla obligatoria
    def test_la_casilla_es_obligatoria_en_el_servidor(self):
        orden = self._carrito(aceptado=False)
        self.assertFalse(orden.dcasa_flete_aceptado)
        self._no_se_paga(orden, 'sin_aceptar')
        self.assertIn(f'Entiendo que {EMPRESA} NO lo lleva a mi casa', orden._dcasa_flete_mensaje('sin_aceptar'))
        orden._dcasa_flete_aceptar(True)
        self.assertTrue(orden.dcasa_flete_aceptado, 'queda con fecha y hora en la orden')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        tx = self._transaccion(orden)
        orden._dcasa_flete_aceptar(False)                        # la desmarca con el pago ya abierto
        tx._set_pending()
        tx._set_done()
        self.assertEqual(tx.state, 'done', 'un pago en curso no se toca')
        # A domicilio (con la casa) no hace falta.
        self._transaccion(self._carrito(self.domicilio, cliente=self._con_casa(), aceptado=False))
        confirmada = self._carrito(aceptado=False)
        confirmada.action_confirm()
        self.assertEqual(confirmada._dcasa_flete_bloqueo(), '', 'confirmada, no se le pide nada')

    def test_la_casilla_no_cambia_una_venta_confirmada_y_el_equipo_ve_la_opcion(self):
        orden = self._carrito(aceptado=False)
        orden._dcasa_flete_aceptar(True)
        self.assertTrue(orden.dcasa_flete_aceptado)
        orden._dcasa_flete_aceptar(False)
        self.assertFalse(orden.dcasa_flete_aceptado)
        orden.action_confirm()
        orden._dcasa_flete_aceptar(True)
        self.assertFalse(orden.dcasa_flete_aceptado, 'una venta confirmada no se cambia')
        vista = self.env.ref('dcasa_ubicacion.view_order_form_flete')
        self.assertIn('dcasa_flete_aceptado', vista.arch_db)
        self.assertIn('dcasa_entrega_opcion', vista.arch_db, 'el equipo ve la opción en la orden')
        self.assertEqual(orden.dcasa_entrega_opcion, RETIRO_B)
        self.assertEqual(self._carrito(self.domicilio, cliente=self._con_casa()).dcasa_entrega_opcion, 'A domicilio')

    # ------------------------------------------------------------------ los textos cortos (hora de Panamá)
    def test_los_textos_de_la_empresa_de_transporte_con_la_hora_de_panama(self):
        orden = self._carrito()
        # 16:30 UTC = 11:30 a. m. en Panamá; 17:30 UTC = 12:30 p. m. (en UTC las dos serían «después de las 12»).
        antes, despues = datetime(2026, 12, 14, 16, 30), datetime(2026, 12, 14, 17, 30)
        self.assertEqual(orden._dcasa_flete_despacho_texto(antes), ANTES)
        self.assertEqual(orden._dcasa_flete_despacho_texto(despues), DESPUES)
        textos = orden._dcasa_flete_textos(antes)
        self.assertEqual(str(textos['que']), f'<strong>$5</strong>: lo llevamos de la tienda a {EMPRESA}.')
        self.assertEqual(str(textos['transporte']), f'{EMPRESA} <strong>NO</strong> lo lleva a tu casa: lo retiras en '
                                                    'su sucursal y le pagas su envío al retirar.')
        self.sitio.dcasa_flete_texto_antes = ''                    # vacío = no sale
        self.assertEqual(orden._dcasa_flete_despacho_texto(antes), '')
        self.sitio.dcasa_flete_texto_casilla = ''                  # la casilla nunca queda sin texto
        self.assertEqual(orden._dcasa_flete_textos(antes)['casilla'],
                         flete.CASILLA_DE_FABRICA.replace('{empresa}', EMPRESA))
        self.assertEqual(self._carrito(self.domicilio, cliente=self._con_casa())._dcasa_flete_textos(), {})
        # A dice la misma hora de corte.
        self.sitio.dcasa_flete_texto_antes = ANTES
        casa = self._carrito(self.domicilio, cliente=self._con_casa())
        self.assertEqual(casa._dcasa_domicilio_despacho_texto(antes), ANTES)
        self.assertEqual(casa._dcasa_domicilio_despacho_texto(despues), DESPUES)
        # Otra hora de corte: a las 12:30 de Panamá todavía es «antes» de las 15.
        self.sitio.dcasa_flete_hora_corte = 15
        self.assertEqual(casa._dcasa_domicilio_despacho_texto(despues), ANTES)
        # Sin hora de corte (de fábrica) no sale ninguno de los dos, aunque los textos estén escritos.
        self.sitio.dcasa_flete_hora_corte = 0
        self.assertEqual(casa._dcasa_domicilio_despacho_texto(antes), '')
        self.assertEqual(orden._dcasa_flete_despacho_texto(despues), '')
        self.sitio.dcasa_flete_hora_corte = 12
        self.assertEqual(casa._dcasa_domicilio_despacho_texto(antes, carrier=self.transporte), '', 'solo bajo A')
        self.assertEqual(casa._dcasa_domicilio_despacho_texto(antes, carrier=self.retiro), '')
        self.assertEqual(self._carrito(self.domicilio, web=False)._dcasa_domicilio_despacho_texto(antes), '',
                         'una venta de mostrador no lo dice')
        casa.action_confirm()
        self.assertEqual(casa._dcasa_domicilio_despacho_texto(despues), '', 'ya comprada, la hora no se repite')
        orden.action_confirm()
        self.assertEqual(orden._dcasa_flete_despacho_texto(despues), '', 'ya comprada, la hora no se repite')
        # Pago, confirmación y correo: la opción, el flete y que la empresa de transporte no lo lleva a la casa.
        self.assertEqual(str(orden._dcasa_flete_texto_compra()),
                         f'Entrega: {RETIRO_B}.<br/>Flete <strong>$5</strong>: lo llevamos de la '
                         f'tienda a {EMPRESA}.<br/>{EMPRESA} <strong>NO</strong> lo lleva a tu casa: lo retiras en su '
                         'sucursal y le pagas su envío al retirar.')
        self.assertTrue(str(orden._dcasa_flete_texto_compra(con_titulo=False)).startswith('Flete'))
        self.assertEqual(orden._dcasa_flete_titulo_compra(), RETIRO_B)
        casa = self._carrito(self.domicilio, cliente=self._con_casa())
        self.assertEqual(str(casa._dcasa_flete_texto_compra()), 'Entrega: A domicilio (te lo llevamos a tu casa).')
        self.assertEqual(casa._dcasa_flete_titulo_compra(), 'A domicilio')

    def test_con_la_empresa_de_transporte_no_sale_la_frase_generica_del_plazo(self):
        self.sitio.dcasa_plazo_entrega = 'Tu pedido sale en máximo 1 o 2 días, según la demanda.'
        self.assertEqual(self._carrito()._dcasa_plazo_entrega_texto(), '', 'con esa opción es redundante')
        calculado = self._carrito(self.domicilio, cliente=self._con_casa())
        self.assertIn('máximo 1 o 2 días', calculado._dcasa_plazo_entrega_texto(), 'a domicilio, igual')

    def test_el_correo_de_confirmacion_dice_la_opcion(self):
        plantilla = self.env.ref('sale.mail_template_sale_confirmation')
        self.assertIn('_dcasa_flete_texto_compra', plantilla.body_html)
        self.assertFalse(flete.flete_en_correo(self.env), 'repetirlo no cambia nada')
        orden = self._carrito()
        orden.action_confirm()
        cuerpo = plantilla._render_field('body_html', orden.ids)[orden.id]
        self.assertIn(RETIRO_B, cuerpo)
        self.assertIn('lo retiras en su sucursal', cuerpo)
        self.assertNotIn('lo más probable', cuerpo, 'corto: sin la hora')
        casa = self._carrito(self.domicilio, cliente=self._con_casa())
        casa.action_confirm()
        self.assertIn('Entrega: A domicilio', plantilla._render_field('body_html', casa.ids)[casa.id])
        retiro = self._carrito(self.retiro)
        retiro.action_confirm()
        cuerpo = plantilla._render_field('body_html', retiro.ids)[retiro.id]
        self.assertNotIn(EMPRESA, cuerpo)
        self.assertNotIn('Entrega: A domicilio', cuerpo)
        # Apagado, el correo no dice nada de esto (como siempre).
        self.sitio.dcasa_flete_activo = False
        self.assertNotIn('Entrega: A domicilio', plantilla._render_field('body_html', casa.ids)[casa.id])

    def test_el_texto_nunca_lanza_un_error(self):
        orden = self._carrito()
        with patch.object(type(orden), '_dcasa_flete_cobra', side_effect=ValueError('prueba')), \
                self.assertLogs('odoo.addons.dcasa_ubicacion.models.flete', level='WARNING'):
            self.assertEqual(orden._dcasa_flete_despacho_texto(), '')
            self.assertEqual(orden._dcasa_flete_textos(), {})
        with patch.object(type(orden), '_dcasa_entrega_opcion', side_effect=ValueError('prueba')), \
                self.assertLogs('odoo.addons.dcasa_ubicacion.models.flete', level='WARNING'):
            self.assertEqual(orden._dcasa_flete_texto_compra(), '')

    # ------------------------------------------------------------------ el paso de entrega
    def _entregas(self, orden):
        return str(self.env['ir.ui.view']._render_template('website_sale.delivery_form', {
            'delivery_methods': orden._get_delivery_methods(), 'selected_dm_id': orden.carrier_id.id,
            'order': orden, 'website_sale_order': orden, 'website': self.sitio}))

    def _opcion(self, html, nombre):
        return html.split(nombre)[1].split('</li>', maxsplit=1)[0]

    def test_el_checkout_muestra_las_dos_opciones_separadas(self):
        orden = self._carrito(self.domicilio, cliente=self._con_casa(), aceptado=False)
        html = self._entregas(orden)
        self.assertIn('Te lo llevamos a tu casa', html)
        self.assertIn(OPCION_B, html)
        transporte = self._opcion(html, OPCION_B)
        self.assertEqual(transporte.count('o_dcasa_flete_linea'), 3, 'máximo 3 líneas cortas')
        self.assertIn(f'<strong>$5</strong>: lo llevamos de la tienda a {EMPRESA}.', transporte)
        self.assertIn(f'{EMPRESA} <strong>NO</strong> lo lleva a tu casa', transporte)
        self.assertIn('name="o_dcasa_flete_casilla"', transporte)
        self.assertNotIn('checked', transporte.split('name="o_dcasa_flete_casilla"')[1].split('>')[0])
        casa = self._opcion(html, 'Te lo llevamos a tu casa')
        self.assertIn('Hasta Villa Prueba II', casa)
        self.assertIn('o_dcasa_domicilio_despacho', casa, 'A lleva la hora de corte, como la empresa de transporte')
        self.assertTrue('sale hoy' in casa or 'sale mañana' in casa, casa)
        self.assertNotIn('o_dcasa_plazo_linea', casa, 'sin la frase general del plazo, que la contradecía')
        self.assertNotIn('o_dcasa_marcar_casa', casa, 'con la casa marcada se puede pagar')
        self.assertNotIn('o_dcasa_flete_casilla', casa)
        self.assertNotIn('o_dcasa_por_cotizar', casa)
        orden._dcasa_flete_aceptar(True)
        marcada = self._entregas(orden).split('name="o_dcasa_flete_casilla"')[1].split('>')[0]
        self.assertIn('checked', marcada, 'vuelve marcada si ya la marcó')
        # Sin hora de corte (de fábrica), bajo A sigue la frase general del plazo.
        self.sitio.write({'dcasa_flete_hora_corte': 0, 'dcasa_plazo_entrega': 'Frase del plazo de prueba.'})
        casa = self._opcion(self._entregas(orden), 'Te lo llevamos a tu casa')
        self.assertNotIn('o_dcasa_domicilio_despacho', casa)
        self.assertIn('Frase del plazo de prueba.', casa)

    def test_el_checkout_sin_la_casa_marcada_y_sin_precio(self):
        sin_casa = self._carrito(self.retiro, cliente=self._cliente(city='Chitré'))
        casa = self._opcion(self._entregas(sin_casa), 'Te lo llevamos a tu casa')
        self.assertIn('o_dcasa_falta_casa', casa)
        self.assertIn('marca tu casa en el mapa', casa)
        self.assertIn('Marcar mi casa en el mapa', casa)
        self.assertIn('o_dcasa_domicilio_despacho', casa)
        self.assertLess(casa.index('o_dcasa_marcar_casa'), casa.index('o_dcasa_domicilio_despacho'),
                        'primero lo que falta, luego la hora')
        cliente = self._sin_precio_de_la_tabla(self._con_casa())
        lejos = self._carrito(self.retiro, cliente=cliente)
        self.sitio.dcasa_whatsapp_number = '+507 6000-0002'        # de fábrica no hay número: el botón va a Contacto
        html = self._entregas(lejos)
        self.assertNotIn('Te lo llevamos a tu casa', html, 'sin precio no sale')
        self.assertIn('o_dcasa_flete_aviso', html)
        self.assertIn('No llegamos a domicilio hasta tu casa', html)
        self.assertIn('Corregir mi casa', html)
        self.assertIn('api.whatsapp.com', html)
        self.assertIn(OPCION_B, html)

    def test_el_formulario_pide_aceptar_la_direccion(self):
        arch = self.env.ref('dcasa_ubicacion.checkout_ubicacion').arch_db
        self.assertIn('¿Esta es tu dirección?', arch)
        self.assertIn('Sí, aceptar', arch)

    # ------------------------------------------------------------------ comisiones y envíos por pagar
    def test_el_flete_cuenta_como_envio_en_comisiones_y_envios_por_pagar(self):
        orden = self._carrito()
        linea = self._envio(orden)
        self.assertTrue(linea._dcasa_es_envio())
        self.assertFalse(linea._dcasa_es_retiro())
        self.assertFalse(linea._dcasa_envio_ajeno())
        from odoo.addons.dcasa_invoice.models.lineas import productos_de_flete
        self.assertTrue(productos_de_flete(linea.product_id), 'factura y comisiones lo leen como flete y envío')
        cuenta = self.env['account.account'].create(
            {'name': 'Envíos por pagar (prueba flete)', 'code': 'EPPFL1', 'account_type': 'liability_current'})
        self.env.company.sudo().dcasa_envio_cuenta_pasivo_id = cuenta
        self.assertEqual(linea._dcasa_cuenta_de_envio_por_pagar(), cuenta, 'se le paga al chofer que lo lleva')
        orden.action_confirm()
        factura = orden._create_invoices()
        de_envio = factura.invoice_line_ids.filtered(lambda ln: ln.sale_line_ids == linea)
        self.assertEqual(len(de_envio), 1, 'el flete se factura en su propia línea, como envío')
        self.assertTrue(de_envio.dcasa_envio_por_pagar)


@tagged('post_install', '-at_install')
class TestFleteCasillaHttp(HttpCase):
    """La casilla de la empresa de transporte se guarda en el carrito de la sesión (/dcasa/flete/aceptar)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['website']._dcasa_entregas()
        cls.env['website'].get_current_website().write(ENCENDIDO)
        cls.transporte = cls.env['delivery.carrier'].sudo()._dcasa_transporte_crear()
        cls.producto = cls.env['product.product'].create({'name': 'Mesa casilla flete', 'list_price': 90,
                                                          'type': 'consu', 'sale_ok': True, 'is_published': True})

    def test_la_casilla_se_guarda_en_el_carrito_de_la_sesion(self):
        self.authenticate(None, None)
        self.assertEqual(self.make_jsonrpc_request('/dcasa/flete/aceptar', {'aceptado': True}), {'ok': False},
                         'sin carrito no hay nada que guardar')
        self.make_jsonrpc_request('/shop/cart/add', {'product_template_id': self.producto.product_tmpl_id.id,
                                                     'product_id': self.producto.id, 'quantity': 1})
        orden = self.env['sale.order'].search([('order_line.product_id', '=', self.producto.id)], limit=1)
        orden.partner_id.sudo().write({'phone': '+507 6555-0001', 'email': 'casilla@example.com'})
        orden.sudo()._set_delivery_method(self.transporte)
        self.assertEqual(orden._dcasa_flete_bloqueo(), 'sin_aceptar')
        r = self.make_jsonrpc_request('/dcasa/flete/aceptar', {'aceptado': True})
        self.assertEqual(r, {'ok': True, 'aceptado': True})
        self.assertTrue(orden.dcasa_flete_aceptado)
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        r = self.make_jsonrpc_request('/dcasa/flete/aceptar', {'aceptado': 'true'})
        self.assertEqual(r, {'ok': True, 'aceptado': False}, 'solo un sí de verdad (booleano)')
        # Con las dos entregas apagadas no hay casilla que guardar.
        self.env['website'].get_current_website().dcasa_flete_activo = False
        self.env.flush_all()
        self.assertEqual(self.make_jsonrpc_request('/dcasa/flete/aceptar', {'aceptado': True}), {'ok': False})
        self.assertFalse(orden.dcasa_flete_aceptado)


BOTON_CONFIRMAR = """
    (async () => {
        const esperar = (ms) => new Promise((ok) => setTimeout(ok, ms));
        for (let i = 0; i < 100 && document.body.getAttribute('is-ready') !== 'true'; i++) { await esperar(50); }
        await esperar(800);
        const boton = () => Array.from(document.getElementsByName('website_sale_main_button'))
            .find((b) => b.offsetParent !== null);
        const apagado = () => boton().classList.contains('disabled');
        const radio = (texto) => Array.from(document.querySelectorAll('input[name="o_delivery_radio"]'))
            .find((r) => r.closest('li').textContent.includes(texto));
        const escoger = async (texto) => { radio(texto).click(); await esperar(1500); };
        const r = {elegida: document.querySelector('input[name="o_delivery_radio"]:checked')
            ?.closest('li').textContent.includes('Te lo llevamos a tu casa')};
        r.casa_sin_marcar = apagado();
        await escoger('Transportes Zeta');
        r.transporte_sin_casilla = apagado();
        radio('Transportes Zeta').closest('li').querySelector('input[name="o_dcasa_flete_casilla"]').click();
        await esperar(1500);
        r.transporte_con_casilla = apagado();
        await escoger('Retiro en tienda');
        r.retiro = apagado();
        await escoger('Te lo llevamos a tu casa');
        r.casa_otra_vez = apagado();
        return r;
    })()
"""
AGREGAR_Y_ENTREGA = """
    (async () => {
        const llamar = (url, params) => fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({jsonrpc: '2.0', method: 'call', id: 1, params})}).then((r) => r.json());
        const a = await llamar('/shop/cart/add', {product_template_id: %(plantilla)d, product_id: %(producto)d,
                                                 quantity: 1});
        await fetch('/shop/checkout');
        const b = await llamar('/shop/set_delivery_method', {dm_id: %(entrega)d});
        return (a.error || b.error) ? 'error' : 'ok';
    })()
"""


@tagged('post_install', '-at_install')
class TestBotonConfirmarEnElNavegador(ChromeMovilCase):
    """En el teléfono: «Confirmar» se apaga con «Te lo llevamos a tu casa» sin la casa marcada (como sin marcar la
    casilla) y se enciende con otra opción que se pueda pagar (static/src/interactions/flete_casilla.js)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['website']._dcasa_entregas()
        cls.env['website'].get_current_website().write(ENCENDIDO)
        Carrier = cls.env['delivery.carrier'].sudo()
        cls.domicilio = Carrier.search([('dcasa_por_cotizar', '=', True), ('is_published', '=', True)], limit=1)
        cls.transporte = Carrier._dcasa_transporte_crear()
        cls.producto = cls.env['product.product'].create({'name': 'Mesa del botón', 'list_price': 90, 'type': 'consu',
                                                          'sale_ok': True, 'is_published': True})
        cls.usuario = new_test_user(cls.env, login='boton_flete', password='boton_flete-Clave-2026',
                                    groups='base.group_portal', name='Dani Botón')
        # Dirección escrita, sin el punto en el mapa.
        cls.usuario.partner_id.write({'street': 'Calle 50, Barrio de Prueba', 'city': 'Panamá',
                                      'country_id': cls.env.ref('base.pa').id, 'phone': '+507 6555-0909',
                                      'email': 'boton.flete@example.com'})

    def test_confirmar_se_apaga_sin_la_casa_marcada_y_sin_la_casilla(self):
        ids = {'plantilla': self.producto.product_tmpl_id.id, 'producto': self.producto.id,
               'entrega': self.domicilio.id}
        with self._chrome_movil(390) as browser:
            self.authenticate('boton_flete', 'boton_flete-Clave-2026', browser=browser)
            browser.navigate_to(self.base_url() + '/shop', wait_stop=True)
            self.assertTrue(browser._wait_ready())
            self.assertEqual(self._evaluar(browser, AGREGAR_Y_ENTREGA % ids), 'ok')
            browser.navigate_to(self.base_url() + '/shop/checkout', wait_stop=True)
            self.assertTrue(browser._wait_ready())
            r = self._evaluar(browser, BOTON_CONFIRMAR)
        self.assertEqual(r, {'elegida': True, 'casa_sin_marcar': True, 'transporte_sin_casilla': True,
                             'transporte_con_casilla': False, 'retiro': False, 'casa_otra_vez': True}, r)


@tagged('post_install', '-at_install')
class TestCoordinarYFactura(TestFleteWeb):
    """Después de pagar: «Coordinar mi entrega por WhatsApp» (website_dcasa/models/coordinar_entrega.py), el
    comprobante (el PDF del pedido) y Mi cuenta dicen la opción escogida."""

    def _pagar(self, orden):
        tx = self._transaccion(orden)
        tx._set_done()
        # Lo que hace el cierre del pago con el pedido (sin crear el cobro contable: la pasarela de prueba no tiene
        # diario; eso lo prueban dcasa_pago_tilopay y dcasa_pago_yappy).
        orden.with_context(send_email=False).action_confirm()
        self.assertEqual(orden.state, 'sale')
        return tx

    def test_con_la_empresa_de_transporte_el_boton_y_el_comprobante_lo_dicen(self):
        orden = self._carrito(cliente=self._cliente(city='Chitré'))
        self.assertEqual(orden._dcasa_coordinar_entrega(), {}, 'sin pagar, no')
        self.assertEqual(orden._dcasa_comprobante_url(), '')
        tx = self._pagar(orden)
        coordinar = orden._dcasa_coordinar_entrega()
        self.assertEqual(coordinar['boton'], 'Coordinar mi entrega por WhatsApp')
        self.assertEqual(coordinar['mensaje'],
                         f'Hola {self.sitio._dcasa_marca()}, compré por la web el pedido {orden.name} y ya pagué. '
                         f'Escogí retirarlo en una sucursal de {EMPRESA} en Chitré: quiero coordinar el envío.')
        self.assertTrue(coordinar['url'])
        url = orden._dcasa_comprobante_url()
        self.assertIn(f'/my/orders/{orden.id}', url)
        self.assertIn('report_type=pdf', url)
        self.assertIn('access_token', url)
        datos = dict(orden._dcasa_datos())
        self.assertEqual(datos['Entrega'], RETIRO_B)
        flete_linea = orden._dcasa_flete_linea()
        self.assertEqual(datos['Pagado'], f'{flete.dinero_corto(tx.amount)} (incluye el flete de '
                                          f'{flete.dinero_corto(flete_linea.price_total)})')
        self.assertEqual(tx.amount, orden.amount_total, 'el total pagado incluye el flete')
        html = self.env['ir.actions.report']._render_qweb_html('sale.action_report_saleorder', orden.ids)[0].decode()
        self.assertIn('incluye el flete de', html)
        self.assertIn(RETIRO_B, html, 'la opción sale en el comprobante')
        self.assertIn(f'Flete de la tienda a {EMPRESA}', html, 'el flete sale en el comprobante')
        self.assertFalse(orden.invoice_ids, 'nada de factura automática')

    def test_a_domicilio_el_boton_y_el_comprobante_dicen_a_domicilio(self):
        orden = self._carrito(self.domicilio, cliente=self._con_casa(city='Ciudad de Prueba'))
        self._pagar(orden)
        mensaje = orden._dcasa_coordinar_entrega()['mensaje']
        self.assertIn('Quiero coordinar la entrega a domicilio en Ciudad de Prueba', mensaje)
        self.assertTrue(mensaje.startswith(f'Hola {self.sitio._dcasa_marca()}, '), 'el saludo: el nombre del sitio')
        self.assertNotIn(EMPRESA, mensaje)
        self.assertEqual(dict(orden._dcasa_datos())['Entrega'], 'A domicilio')

    def test_con_retiro_el_boton_coordina_el_retiro(self):
        orden = self._carrito(self.retiro)
        self._pagar(orden)
        coordinar = orden._dcasa_coordinar_entrega()
        self.assertEqual(coordinar['boton'], 'Coordinar mi retiro por WhatsApp')
        self.assertTrue(coordinar['mensaje'].endswith('Quiero coordinar el retiro en la tienda.'))
        self.assertEqual(dict(orden._dcasa_datos())['Entrega'], 'Retiro en tienda')

    def test_una_cotizacion_que_no_es_de_la_web_no_lleva_boton(self):
        orden = self._carrito(self.domicilio, web=False)
        orden.action_confirm()
        self.assertEqual(orden._dcasa_coordinar_entrega(), {})
        self.assertNotIn('Entrega', dict(orden._dcasa_datos()))

    def test_mi_cuenta_dice_la_opcion_y_trae_el_boton(self):
        if 'dcasa.mi.cuenta' not in self.env:
            self.skipTest('dcasa_mi_cuenta no está instalado')
        orden = self._carrito(cliente=self._cliente(city='Chitré'))
        self._pagar(orden)
        resumen = self.env['dcasa.mi.cuenta']._mc_resumen_pedido(orden, self.sitio, tienda=True)
        self.assertEqual(resumen['entrega']['como'], RETIRO_B)
        self.assertEqual(resumen['coordinar']['boton'], 'Coordinar mi entrega por WhatsApp')
        self.assertTrue(resumen['pdf'], 'el comprobante se descarga desde Mi cuenta')
        self.assertEqual(resumen['plazo_entrega'], '', 'con esa opción, sin la frase genérica del plazo')
        casa = self._carrito(self.domicilio, cliente=self._con_casa())
        self._pagar(casa)
        resumen = self.env['dcasa.mi.cuenta']._mc_resumen_pedido(casa, self.sitio, tienda=True)
        self.assertEqual(resumen['entrega']['como'], 'A domicilio')
