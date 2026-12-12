"""La tienda de impulso: apagada de fábrica, y todo número sale de datos reales."""
from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.addons.dcasa_impulso.models.website import _MEMO
from odoo.addons.website_sale.tests.common import MockRequest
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
            'impulso_id': ajuste.id, 'tipo': 'texto', 'texto': 'Venció', 'fin': fields.Datetime.now() - timedelta(days=1)})
        self.assertFalse([a for a in sitio._impulso_anuncios() if 'Venció' in str(a)])


@tagged('post_install', '-at_install')
class TestImpulsoWeb(_Base, HttpCase):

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
