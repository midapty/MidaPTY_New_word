"""La tienda de impulso: apagada de fábrica, y todo número sale de datos reales."""
import re
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from odoo import fields
from odoo.addons.dcasa_impulso.models.website import _MEMO
from odoo.addons.website_dcasa.tests.vitrina_apagada import apagar_vitrina
from odoo.addons.website_sale.tests.common import MockRequest
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged

TODO = ['anuncios', 'portada', 'banners', 'chips', 'relampago', 'mas_vendidos', 'nuevos', 'combos', 'volumen',
        'compra_rapida', 'upsell_ficha', 'stock_bajo', 'barra_movil', 'upsell_carrito', 'resumen_carrito',
        'envio_gratis']


class _Base:
    def _sitio(self):
        return self.env['website'].search([], limit=1)

    def _ajuste(self, **extra):
        sitio = self._sitio()
        ajuste = self.env['dcasa.impulso'].search([('website_id', '=', sitio.id)]) or \
            self.env['dcasa.impulso'].create({'website_id': sitio.id})
        ajuste.write(extra)
        return ajuste

    def _encender(self, **extra):
        valores = {'activo': True, **{'usar_' + c: True for c in TODO}}
        valores.update(extra)
        return self._ajuste(**valores)


@tagged('post_install', '-at_install')
class TestImpulsoDatos(_Base, TransactionCase):

    def test_apagado_de_fabrica(self):
        sitio = self._sitio()
        ajuste = self.env['dcasa.impulso'].create({'website_id': sitio.id}) \
            if not self.env['dcasa.impulso'].search([('website_id', '=', sitio.id)]) \
            else self.env['dcasa.impulso'].search([('website_id', '=', sitio.id)])
        if not ajuste.create_date or ajuste.create_date > fields.Datetime.now() - timedelta(seconds=5):
            self.assertFalse(ajuste.activo)
            for comp in ('anuncios', 'portada', 'relampago', 'compra_rapida', 'barra_movil', 'upsell_carrito',
                         'envio_gratis', 'stock_bajo'):
                self.assertFalse(ajuste['usar_' + comp], comp)
        ajuste.activo = False
        for comp in TODO:
            self.assertFalse(sitio._impulso_on(comp))
        self.assertFalse(sitio._impulso_on())

    def test_sin_campana_no_hay_reloj_ni_ofertas(self):
        sitio = self._sitio()
        self._encender()
        self.env['dcasa.campana'].search([]).write({'fecha_inicio': False, 'fecha_fin': False})
        self.assertFalse(sitio._impulso_campana())
        self.assertEqual(sitio._impulso_ofertas(), ([], None))

    def test_ahorro_solo_con_lista_mayor_que_lo_cobrado(self):
        sitio = self._sitio()
        p = self.env['product.template'].create({'name': 'Impulso A', 'list_price': 10.0})
        self.assertIsNone(sitio._impulso_ahorro(p, 10.0))
        self.assertIsNone(sitio._impulso_ahorro(p, 12.0))
        r = sitio._impulso_ahorro(p, 8.0)
        self.assertEqual(r['pct'], 20)
        self.assertAlmostEqual(r['ahorro'], 2.0)

    def test_precio_de_comparacion_manual_se_ignora(self):
        sitio = self._sitio()
        p = self.env['product.template'].create({'name': 'Impulso B', 'list_price': 10.0, 'compare_list_price': 99.0})
        self.assertIsNone(sitio._impulso_ahorro(p, 10.0))

    def test_estrellas_solo_con_opiniones_aprobadas(self):
        sitio = self._sitio()
        p = self.env['product.template'].create({'name': 'Impulso C', 'list_price': 5.0})
        self.assertEqual(sitio._impulso_estrellas(p), {})

    def test_existencias_pocas_solo_si_es_real(self):
        sitio = self._sitio()
        self._encender()
        p = self.env['product.template'].create({'name': 'Impulso D', 'list_price': 5.0})
        self.assertEqual(sitio._impulso_existencias(p), '')   # sin inventario controlado no se inventa
        self._ajuste(usar_stock_bajo=False)
        self.assertEqual(sitio._impulso_existencias(p), '')

    def test_umbral_de_envio_solo_si_esta_configurado(self):
        sitio = self._sitio()
        self._encender(envio_gratis_desde=0.0)
        sitio.invalidate_recordset()
        self.assertFalse(sitio._impulso_umbral_envio() and sitio._impulso_umbral_envio().get('monto') and
                         'dcasa.envio.promocion' not in self.env)

    def test_ahorro_total_del_carrito(self):
        sitio = self._sitio()
        p = self.env['product.template'].create({'name': 'Impulso E', 'list_price': 10.0, 'is_published': True})
        socio = self.env['res.partner'].create({'name': 'Cliente Impulso'})
        orden = self.env['sale.order'].create({
            'partner_id': socio.id, 'website_id': sitio.id,
            'order_line': [(0, 0, {'product_id': p.product_variant_id.id, 'product_uom_qty': 2, 'price_unit': 8.0})]})
        self.assertAlmostEqual(orden._impulso_ahorro_total(), 4.0)
        orden.order_line.price_unit = 10.0
        self.assertEqual(orden._impulso_ahorro_total(), 0.0)

    def test_validaciones(self):
        ajuste = self._ajuste()
        with self.assertRaises(ValidationError):
            ajuste.envio_gratis_desde = -1
        with self.assertRaises(ValidationError):
            ajuste.max_por_seccion = 1
        with self.assertRaises(ValidationError):
            self.env['dcasa.impulso.anuncio'].create({'impulso_id': ajuste.id, 'tipo': 'texto', 'texto': 'x',
                                                      'enlace': 'https://otro.com'})
        for malo in ('//otro.com', '/\\otro.com'):
            with self.assertRaises(ValidationError):
                self.env['dcasa.impulso.anuncio'].create({'impulso_id': ajuste.id, 'tipo': 'texto', 'texto': 'x',
                                                          'enlace': malo})

    def test_anuncio_vencido_no_sale(self):
        sitio = self._sitio()
        ajuste = self._encender()
        self.env['dcasa.impulso.anuncio'].create({
            'impulso_id': ajuste.id, 'tipo': 'texto', 'texto': 'Venció',
                'fin': fields.Datetime.now() - timedelta(days=1)})
        self.assertFalse([a for a in sitio._impulso_anuncios() if 'Venció' in str(a)])


@tagged('post_install', '-at_install')
class TestImpulsoTitulo(_Base, TransactionCase):

    def test_la_pantalla_se_llama_tienda_de_impulso_no_como_el_sitio(self):
        """La pestaña del navegador y la ruta de pantallas dicen «Tienda de impulso», no el nombre del sitio."""
        ajuste = self._ajuste()
        self.assertEqual(ajuste.display_name, 'Tienda de impulso')
        accion = self.env['dcasa.impulso'].action_abrir()
        self.assertEqual(accion['name'], 'Tienda de impulso')


@tagged('post_install', '-at_install')
class TestImpulsoWeb(_Base, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        apagar_vitrina(cls.env)

    def test_hora_del_servidor_sin_cache(self):
        r = self.url_open('/impulso/hora')
        self.assertEqual(r.status_code, 200)
        self.assertIn('no-store', r.headers.get('Cache-Control', ''))
        self.assertIn('ahora', r.json())

    def test_apagado_no_pinta_nada(self):
        self._ajuste(activo=False)
        for ruta in ('/', '/shop'):
            r = self.url_open(ruta)
            self.assertEqual(r.status_code, 200, ruta)
            self.assertNotIn('o_impulso_', r.text, ruta)

    def test_encendido_todo_responde(self):
        self._encender(envio_gratis_desde=50.0)
        for ruta in ('/', '/shop', '/shop/cart', '/mi-cuenta'):
            r = self.url_open(ruta)
            self.assertEqual(r.status_code, 200, ruta)
        # nunca un reloj sin fecha de fin real ni «Quedan» inventado
        self.assertNotIn('data-impulso-fin=""', self.url_open('/').text)


@tagged('post_install', '-at_install')
class TestImpulsoYElCarruselDeLaPortada(_Base, HttpCase):
    """La portada de impulso va DEBAJO del carrusel de fotos (website_dcasa); la tira de beneficios solo dice lo real; y
    el
    carrusel muestra el ahorro solo cuando el precio de lista es de verdad mayor que el cobrado."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        apagar_vitrina(cls.env)

    def _sin_carrusel(self):
        """El carrusel apagado (encendido y con la lista vacía pondría solo las novedades)."""
        self.env['dcasa.portada.diapositiva'].search([]).unlink()
        self.env['dcasa.portada.ajustes']._dcasa_del_sitio(self._sitio(), crear=True).activo = False

    def _con_carrusel(self):
        sitio = self._sitio()
        self.env['dcasa.portada.ajustes']._dcasa_del_sitio(sitio, crear=True).activo = True
        producto = self.env['product.template'].create({
            'name': 'ZZIMPULSO CARRUSEL', 'type': 'consu', 'sale_ok': True, 'is_published': True, 'list_price': 10.0,
            'image_1920': _foto_png()})
        self.env['dcasa.portada.diapositiva'].search([]).unlink()
        self.env['dcasa.portada.diapositiva'].create({'website_id': sitio.id, 'product_tmpl_id': producto.id})
        return sitio, producto

    def test_novedades_del_hero_con_los_dias_de_nuevos_de_impulso(self):
        """La etiqueta «Novedades» del hero usa los mismos días que la sección «Nuevos»."""
        sitio = self._sitio()
        self._encender(dias_nuevos=7)
        self.assertEqual(sitio._dcasa_hero_dias_novedad(), 7)
        producto = self.env['product.template'].create({
            'name': 'ZZIMPULSO NOVEDAD', 'type': 'consu', 'sale_ok': True, 'is_published': True, 'list_price': 10.0,
            'image_1920': _foto_png()})
        self.assertTrue(sitio._dcasa_hero_son_novedades(producto))
        self.env.flush_all()
        self.cr.execute("UPDATE product_template SET create_date = create_date - INTERVAL '10 day' WHERE id = %s",
                        (producto.id,))
        self.env.invalidate_all()
        self.assertFalse(sitio._dcasa_hero_son_novedades(producto), 'con 10 días ya no es nuevo si el ajuste dice 7')
        self._ajuste(dias_nuevos=30)
        self.assertTrue(sitio._dcasa_hero_son_novedades(producto))

    def test_el_carrusel_va_arriba_y_la_portada_de_impulso_debajo(self):
        self._con_carrusel()
        self._encender()
        texto = self.url_open('/').text
        self.assertIn('o_dcasa_hero_vitrina', texto)
        self.assertIn('o_impulso_portada', texto)
        self.assertLess(texto.index('o_dcasa_hero_vitrina'), texto.index('class="o_impulso_portada"'),
                        'el hero con las fotos va primero')

    def test_sin_carrusel_la_portada_de_impulso_sigue_igual(self):
        self._sin_carrusel()
        self._encender()
        r = self.url_open('/')
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('o_dcasa_hero_vitrina', r.text)
        self.assertIn('class="o_impulso_portada"', r.text)

    def test_la_primera_foto_de_la_portada_es_la_lcp_y_solo_ella_lleva_prioridad(self):
        """Velocidad: sin carrusel, la 1.ª tarjeta carga ansiosa con fetchpriority=high, las 3 siguientes ansiosas y el
        resto perezosas; con carrusel (su foto es la LCP) ninguna tarjeta pide prioridad."""
        for n in range(8):
            self.env['product.template'].create({
                'name': f'ZZVELOCIDAD {n}', 'type': 'consu', 'sale_ok': True, 'is_published': True,
                    'list_price': 10.0 + n,
                'image_1920': _foto_png()})
        self._sin_carrusel()
        self._encender()
        texto = self.url_open('/').text
        portada = texto.split('class="o_impulso_portada"', 1)[1]
        tarjetas = re.findall(r'<img[^>]*width="512"[^>]*>', portada)
        self.assertGreaterEqual(len(tarjetas), 5, 'la portada debe tener al menos 5 fotos de tarjeta')
        self.assertEqual(portada.count('fetchpriority="high"'), 1, 'solo la imagen LCP lleva fetchpriority=high')
        self.assertIn('fetchpriority="high"', tarjetas[0])
        self.assertTrue(all('loading="eager"' in t for t in tarjetas[:4]), tarjetas[:4])
        self.assertTrue(all('loading="lazy"' in t for t in tarjetas[4:]), tarjetas[4:])
        self._con_carrusel()
        self.assertNotIn('fetchpriority="high"', self.url_open('/').text.split('class="o_impulso_portada"', 1)[1],
                         'con carrusel arriba, las tarjetas no piden prioridad')

    def test_la_tira_de_beneficios_solo_dice_lo_real(self):
        sitio = self._sitio()
        self._encender(usar_tarjetas=False, usar_envio_gratis=False, envio_gratis_desde=0.0)
        sitio.dcasa_whatsapp_number = False
        sitio.company_id.phone = False
        self.env['payment.provider'].sudo().search([]).write({'state': 'disabled'})
        self.assertNotIn('o_impulso_beneficios', self.url_open('/').text, 'sin ningún dato real no hay tira')
        sitio.dcasa_whatsapp_number = '+507 6000-0002'
        texto = self.url_open('/').text
        self.assertIn('o_impulso_beneficios', texto)
        self.assertIn('Escríbenos por WhatsApp', texto)
        self.assertNotIn('fa-truck', texto.split('o_impulso_beneficios_lista', 1)[1].split('</ul>', 1)[0],
                         'sin umbral de envío guardado no se promete envío gratis')

    def test_el_ahorro_del_carrusel_sale_solo_con_dato_real(self):
        sitio, producto = self._con_carrusel()
        ahorro = {'lista': 10.0, 'ahorro': 2.0, 'pct': 20}
        pedido = SimpleNamespace(pricelist=object())
        self._encender()
        with patch.object(type(sitio), '_impulso_ahorro', return_value=ahorro), \
                patch('odoo.addons.dcasa_impulso.models.website.request', pedido):
            self.assertEqual(sitio._dcasa_hero_extra(producto, {'precio': 8.0, 'desde': False}), {'ahorro': ahorro})
            self.assertEqual(sitio._dcasa_hero_extra(producto, {'precio': 8.0, 'desde': True}), {},
                'con «Desde» no hay '
                'un solo precio')
            self.assertEqual(sitio._dcasa_hero_extra(producto, {'precio': 0.0, 'desde': False}), {})
            self._ajuste(usar_tarjetas=False)
            self.assertEqual(sitio._dcasa_hero_extra(producto, {'precio': 8.0, 'desde': False}), {})
        # Sin diferencia real entre la lista y lo cobrado, la página no muestra insignia ni tachado.
        self._encender()
        texto = self.url_open('/').text
        self.assertNotIn('o_dcasa_vitrina_insignia', texto)
        self.assertNotIn('o_dcasa_vitrina_lista', texto)


def _foto_png():
    import base64
    import io

    from PIL import Image
    salida = io.BytesIO()
    Image.new('RGB', (600, 600), (240, 240, 240)).save(salida, 'PNG')
    return base64.b64encode(salida.getvalue())


class TestPostcompraConVariantes(_Base, TransactionCase):
    """«¿Se te olvidó algo?»: un complemento con variantes no se puede sumar a ciegas, pero tampoco desaparece."""

    def _producto(self, nombre, con_variantes):
        valores = {'name': nombre, 'list_price': 10.0, 'is_published': True, 'website_id': False, 'sale_ok': True}
        if con_variantes:
            atributo = self.env['product.attribute'].create({
                'name': 'Talla ' + nombre, 'create_variant': 'always',
                'value_ids': [(0, 0, {'name': 'S'}), (0, 0, {'name': 'M'})]})
            valores['attribute_line_ids'] = [(0, 0, {
                'attribute_id': atributo.id, 'value_ids': [(6, 0, atributo.value_ids.ids)]})]
        return self.env['product.template'].create(valores)

    def _html(self, productos):
        sitio = self._sitio()
        with MockRequest(sitio.env, website=sitio) as peticion:
            setattr(peticion, _MEMO, {})  # el mock devuelve un Mock en vez de «no existe»
            return str(self.env['ir.qweb']._render('dcasa_impulso.impulso_postcompra_lista', {
                'website': sitio, 'request': peticion, 'imp_post': productos}))

    def test_con_variantes_sale_con_enlace_a_la_ficha(self):
        simple = self._producto('Complemento simple', False)
        variantes = self._producto('Complemento con tallas', True)
        html = self._html(simple | variantes)
        self.assertIn('Complemento con Tallas', html, 'El producto con variantes no puede desaparecer.')
        self.assertIn('Elegir opciones', html)
        self.assertIn(variantes.website_url, html)
        self.assertIn('Complemento Simple', html)
        self.assertEqual(html.count('/impulso/postcompra/agregar'), 1,
                         'Solo el producto sin variantes lleva el botón de agregar directo.')

    def test_solo_con_variantes_la_seccion_no_queda_vacia(self):
        variantes = self._producto('Solo con tallas', True)
        html = self._html(variantes)
        self.assertIn('o_impulso_upsell_item', html)
        self.assertNotIn('/impulso/postcompra/agregar', html)


@tagged('post_install', '-at_install')
class TestEnvioGratisDelSitio(_Base, TransactionCase):
    """«Envío gratis en todo Panamá» (website_dcasa) se anuncia aunque la tienda de impulso esté apagada."""

    def test_un_solo_anuncio_y_sin_desde_cuanto(self):
        sitio = self._sitio()
        self._ajuste(activo=False)
        self.assertEqual(sitio._impulso_anuncios(), [])
        sitio.dcasa_envio_gratis = True
        self.assertEqual([a['texto'] for a in sitio._impulso_anuncios()], ['Envío gratis en todo Panamá'])
        self._encender()
        self.assertIsNone(sitio._impulso_umbral_envio(), '«gratis desde $50» contradice «gratis siempre»')
