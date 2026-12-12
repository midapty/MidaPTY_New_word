from unittest.mock import patch

from lxml import etree

from odoo.addons.website_dcasa.models import website as modulo_website
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestTiendaConfigurada(TransactionCase):
    """Auditoría de UX: un cliente puede pagar, elegir la entrega y escribir su dirección de Panamá."""

    def setUp(self):
        super().setUp()
        self.website = self.env.ref('website.default_website')

    def test_sitio_en_espanol(self):
        espanol = self.env['res.lang']._lang_get('es_419')
        self.assertEqual(self.website.default_lang_id, espanol)
        self.assertEqual(self.website.language_ids, espanol)

    def test_pagos_sin_pasarela(self):
        pagos = self.env['payment.provider'].search([('state', '=', 'enabled'), ('is_published', '=', True)])
        self.assertEqual(set(pagos.mapped('name')),
                         {'Transferencia bancaria', 'Yappy', 'Pago en la tienda', 'Pago contra entrega'})
        for pago in pagos:
            self.assertIn('WhatsApp', str(pago.with_context(lang='es_419').pending_msg))
        # Cada uno con su propio método: si no, la tienda juntaría Yappy y transferencia en una opción.
        self.assertEqual(len(pagos.payment_method_ids), 4)
        self.assertEqual(set(pagos.payment_method_ids.mapped('name')),
                         {'Transferencia bancaria', 'Yappy', 'Pago en la tienda', 'Pago contra entrega'})

    def test_pago_en_la_tienda_aparta_y_el_contra_entrega_es_aparte(self):
        """«Pago en la tienda» aparta el pedido para pagarlo en la tienda; el pago contra entrega es otro proveedor."""
        cod = self.env.ref('delivery.payment_provider_cod')
        mensaje = str(cod.with_context(lang='es_419').pending_msg)
        self.assertEqual(cod.with_context(lang='es_419').name, 'Pago en la tienda')
        self.assertNotIn('al recibir', mensaje)
        self.assertIn('antes de que venza el apartado', mensaje)
        contra = self.env['payment.provider'].search([('dcasa_contra_entrega', '=', True)])
        self.assertEqual(len(contra), 1)
        self.assertNotEqual(contra, cod)
        self.assertNotIn('venza', str(contra.with_context(lang='es_419').pending_msg))

    def test_sin_tienda_fisica_no_hay_pago_ni_retiro_en_la_tienda(self):
        """Tommalo vende solo en línea: el pago no
        ofrece «Pago en la tienda» ni la entrega «Retiro en tienda». Quedan apagados, no borrados, y una migración
        (``_dcasa_configurar_tienda``) no los vuelve a encender."""
        Carrier = self.env['delivery.carrier'].sudo().with_context(active_test=False)
        cod = self.env.ref('delivery.payment_provider_cod').sudo()
        apagados = self.website._dcasa_aplicar_sin_tienda_fisica()
        self.assertIn('Pago en la tienda', apagados)
        self.assertIn('Retiro en tienda', apagados)
        for vuelta in ('al aplicarlo', 'después de una migración'):
            with self.subTest(vuelta=vuelta):
                pagos = self.env['payment.provider'].search([('state', '=', 'enabled'), ('is_published', '=', True)])
                self.assertEqual(set(pagos.mapped('name')),
                                 {'Transferencia bancaria', 'Yappy', 'Pago contra entrega'})
                self.assertEqual(cod.state, 'disabled')
                retiro = Carrier.search([('name', '=', 'Retiro en tienda')])
                self.assertEqual(len(retiro), 1, 'apagado, no borrado')
                self.assertFalse(retiro.active or retiro.is_published)
                entregas = self.env['delivery.carrier'].search([('is_published', '=', True)])
                self.assertNotIn('Retiro en tienda', entregas.mapped('name'))
                self.assertIn('Entrega a domicilio: te cotizamos por WhatsApp', entregas.mapped('name'))
                self.website._dcasa_configurar_tienda()
        # Se puede repetir sin duplicar nada.
        self.website._dcasa_aplicar_sin_tienda_fisica()
        self.assertEqual(Carrier.search_count([('name', '=', 'Retiro en tienda')]), 1)

    def test_el_pedido_hecho_agradece_con_tuteo(self):
        """La voz de la marca es de tú: «¡Gracias por tu compra!», no «Gracias por su orden.» de Odoo."""
        vista = self.env.ref('website_sale.confirmation')
        for idioma in ('es_419', 'en_US'):
            arco = etree.tostring(vista.with_context(lang=idioma)._get_combined_arch(), encoding='unicode')
            self.assertIn('¡Gracias por tu compra!', arco)
            self.assertNotIn('Gracias por su orden.', arco)
            self.assertNotIn('Thank you for your order.', arco)

    def test_copias_viejas_de_la_portada_se_corrigen(self):
        """``_dcasa_corregir_textos`` reemplaza, en las copias por sitio de la portada, los textos de
        ``TEXTOS_CORREGIDOS`` (vacío en Tommalo): aquí se prueba el mecanismo con textos de PRUEBA."""
        pares = [('Texto viejo de prueba uno para corregir en la portada.', 'Texto nuevo de prueba uno.'),
                 ('Otro texto viejo de prueba dos para corregir.', 'Otro texto nuevo de prueba dos.')]
        self.assertEqual(modulo_website.TEXTOS_CORREGIDOS, [], 'de fábrica no corrige nada')
        vista = self.env['ir.ui.view'].create({
            'name': 'Copia vieja de prueba', 'type': 'qweb', 'key': 'website_dcasa.prueba_portada_vieja_uno',
            'website_id': self.website.id,
            'arch_db': ('<t t-name="website_dcasa.prueba_portada_vieja_uno"><div>'
                        f'<p>{pares[0][0]}</p><p>{pares[1][0]}</p></div></t>'),
        })
        with patch.object(modulo_website, 'TEXTOS_CORREGIDOS', pares):
            self.assertEqual(self.env['website']._dcasa_corregir_textos(), 1)
            arch = vista.with_context(lang='es_419').arch_db
            self.assertNotIn('viejo de prueba', arch)
            self.assertIn('Texto nuevo de prueba uno.', arch)
            self.assertIn('Otro texto nuevo de prueba dos.', arch)
            self.assertEqual(self.env['website']._dcasa_corregir_textos(), 0, 'Se puede volver a correr')

    def test_sin_textos_a_corregir_no_hace_nada(self):
        self.assertEqual(self.env['website']._dcasa_corregir_textos(), 0)

    def test_no_promete_entregas_a_todo_panama(self):
        """Ni la portada ni el pie prometen «todo Panamá» ni zonas de otro negocio: dicen su cobertura (venta en línea,
        entrega a domicilio en Panamá) y las zonas reales son PENDIENTE (lo decide Tommalo). Lo dicen el pie (en todas
        las
        páginas) y la cobertura de la portada (website_dcasa.seccion_visitanos)."""
        cobertura = {'website.layout': 'Venta 100% en línea con entrega a domicilio en Panamá.',
                     'website.homepage': 'Lo más buscado',
                     'website_dcasa.seccion_visitanos': 'Venta 100% en línea con entrega a domicilio en Panamá'}
        for xmlid, frase in cobertura.items():
            arco = etree.tostring(self.env.ref(xmlid).with_context(lang='es_419')._get_combined_arch(),
                                  encoding='unicode')
            with self.subTest(vista=xmlid):
                self.assertNotIn('todo Panamá', arco)
                self.assertIn(frase, arco)
                self.assertNotIn('Panamá Oeste', arco, 'las zonas de las tiendas de origen no salen')
        arco = etree.tostring(self.env.ref('website_dcasa.seccion_visitanos').with_context(lang='es_419')
                              ._get_combined_arch(), encoding='unicode')
        self.assertNotIn('PENDIENTE', arco, 'lo pendiente no se muestra al cliente')
        self.assertNotIn('Delivery', arco, 'en español: Entrega a domicilio')
        self.assertIn('dcasa_zonas_entrega', arco, 'las zonas salen solo cuando la dueña las escribe')

    def test_el_checkout_pregunta_de_tu_por_la_cuenta(self):
        arco = etree.tostring(self.env.ref('website_sale.address').with_context(lang='es_419')._get_combined_arch(),
                              encoding='unicode')
        self.assertIn('¿Ya tienes cuenta?', arco)
        self.assertNotIn('Already have an account?', arco)

    def test_entregas_sin_envio_gratis_inventado(self):
        entregas = self.env['delivery.carrier'].search([('is_published', '=', True)])
        self.assertEqual(len(entregas), 2)
        self.assertTrue(all(entregas.mapped('allow_cash_on_delivery')))
        self.assertEqual(entregas.filtered('dcasa_por_cotizar').mapped('name'),
                         ['Entrega a domicilio: te cotizamos por WhatsApp'])
        self.assertFalse(self.env.ref('delivery.free_delivery_carrier').active)

    def test_direccion_de_panama(self):
        self.assertFalse(self.env.ref('base.pa').zip_required)
        self.assertFalse(self.env.ref('website_sale.address_b2b').active)

    def test_se_puede_repetir(self):
        antes = (self.env['payment.provider'].search_count([]), self.env['delivery.carrier'].search_count([]))
        self.website._dcasa_configurar_tienda()
        despues = (self.env['payment.provider'].search_count([]), self.env['delivery.carrier'].search_count([]))
        self.assertEqual(antes, despues)

    def test_whatsapp_valido(self):
        with self.assertRaises(ValidationError):
            self.website.dcasa_whatsapp_number = 'llámame'
        self.website.dcasa_whatsapp_number = '6000-0002'
        self.assertTrue(self.website._dcasa_whatsapp_url().startswith('https://api.whatsapp.com/send?phone=50760000002&'))


@tagged('post_install', '-at_install')
class TestPagosManualesApagados(TransactionCase):
    """Tommalo (DCASA_PAGOS_MANUALES=0): la transferencia y el Yappy manual salen apagados la primera vez, hasta que
    existan las cuentas, y una vez que Gerencia los enciende nadie los vuelve a apagar."""

    def _manuales(self):
        return self.env['payment.provider'].sudo().with_context(active_test=False).search(
            [('code', '=', 'custom'), ('name', 'in', ('Transferencia bancaria', 'Yappy'))])

    def test_sin_la_variable_nada_cambia(self):
        self.env['ir.config_parameter'].sudo().search([('key', '=', 'website_dcasa.pagos_manuales_apagados')]).unlink()
        self.env['website']._dcasa_pagos()
        self.assertEqual(set(self._manuales().mapped('state')), {'enabled'})

    def test_se_apagan_una_sola_vez_y_gerencia_los_enciende(self):
        sitio = self.env['website']
        self.env['ir.config_parameter'].sudo().search([('key', '=', 'website_dcasa.pagos_manuales_apagados')]).unlink()
        self.assertEqual(sorted(sitio._dcasa_aplicar_pagos_manuales_apagados()), ['Transferencia bancaria', 'Yappy'])
        self.assertEqual(set(self._manuales().mapped('state')), {'disabled'})
        self.assertFalse(any(self._manuales().mapped('is_published')))
        # Gerencia enciende la transferencia cuando ya tiene su cuenta: ni el arranque ni una migración la apagan
        transferencia = self._manuales().filtered(lambda p: p.name == 'Transferencia bancaria')
        transferencia.write({'state': 'enabled', 'is_published': True})
        self.assertEqual(sitio._dcasa_aplicar_pagos_manuales_apagados(), [])
        sitio._dcasa_pagos()
        self.assertEqual(transferencia.state, 'enabled')
        self.assertTrue(transferencia.is_published)
        yappy = self._manuales().filtered(lambda p: p.name == 'Yappy')
        self.assertEqual(yappy.state, 'disabled', 'el Yappy sigue apagado')

    def test_el_contra_entrega_y_las_pasarelas_no_se_tocan(self):
        antes = self.env['payment.provider'].sudo().search([('dcasa_contra_entrega', '=', True)]).mapped('state')
        self.env['ir.config_parameter'].sudo().search([('key', '=', 'website_dcasa.pagos_manuales_apagados')]).unlink()
        self.env['website']._dcasa_aplicar_pagos_manuales_apagados()
        despues = self.env['payment.provider'].sudo().search([('dcasa_contra_entrega', '=', True)]).mapped('state')
        self.assertEqual(despues, antes)


@tagged('post_install', '-at_install')
class TestCheckoutEnLaWeb(HttpCase):

    def test_ficha_con_agregar_como_boton_principal_y_sin_boton_de_whatsapp(self):
        """La dueña (2026-12-11): WhatsApp ya no es un botón de la ficha (queda en el pie, en la franja de avisos y en
        Andrés). El botón principal es «Agregar…» y los sellos de confianza van debajo de él."""
        producto = self.env['product.template'].create({'name': 'Lampara prueba', 'list_price': 50, 'is_published': True})
        html = self.url_open(producto.website_url).text
        self.assertNotIn('o_dcasa_wa_producto', html)
        self.assertNotIn('Pregunta por este producto por WhatsApp', html)
        self.assertEqual(html.count('id="add_to_cart"'), 1)
        self.assertIn('Agregar al carrito', html)
        self.assertLess(html.index('id="add_to_cart"'), html.index('o_dcasa_sellos'),
                        'los sellos de confianza van debajo del botón de comprar')
        self.assertIn('lang="es', html)

    def test_sin_boton_flotante_en_el_carrito(self):
        # Con «Brian de la tienda» (dcasa_brian_tienda) encendido, la burbuja flotante es la suya: aquí se prueba la de
        # WhatsApp, la que sale con Brian apagado o sin ese módulo.
        self.env['ir.config_parameter'].sudo().set_param('dcasa_brian_tienda.activo', 'False')
        self.assertIn('o_dcasa_wa_float', self.url_open('/').text)
        self.assertNotIn('o_dcasa_wa_float', self.url_open('/shop/cart').text)
