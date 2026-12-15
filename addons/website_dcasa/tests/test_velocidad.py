"""Velocidad en el celular (2026-12-13): los estilos de las pantallas internas van en su propio paquete.

La portada, la tienda, las categorías y las fichas (las páginas que más visitas reciben) solo bajan
``web.assets_frontend``;
el carrito, el pago, la cuenta, Socios, el cuarto y las páginas de ubicación bajan además
``website_dcasa.assets_internas``.
Cualquier ruta que no se conozca baja los dos: nunca queda una pantalla sin estilos.
"""
import re
from types import SimpleNamespace
from unittest.mock import patch

from odoo.tests import HttpCase, TransactionCase, tagged

# Hojas que salen del paquete común y viven en el de las pantallas internas.
HOJAS_INTERNAS = (
    '/website_dcasa/static/src/scss/pago.scss',
    '/website_dcasa/static/src/scss/plazo_entrega.scss',
    '/dcasa_abono_precio/static/src/scss/abono.scss',
    '/dcasa_pago_yappy/static/src/scss/yappy.scss',
    '/dcasa_pago_tilopay/static/src/scss/tilopay.scss',
    '/dcasa_ubicacion/static/src/scss/ubicacion.scss',
    '/dcasa_mi_cuenta/static/src/scss/mi_cuenta.scss',
    '/dcasa_socios/static/src/scss/socios.scss',
    '/dcasa_socios/static/src/scss/premios.scss',
    '/dcasa_camila/static/src/frontend/novedades.scss',
    '/dcasa_cuarto/static/src/scss/cuarto.scss',
)
# Hojas que SIGUEN en el paquete común porque se ven en todas las páginas.
HOJAS_COMUNES = (
    '/website_dcasa/static/src/scss/tokens.scss',
    '/website_dcasa/static/src/scss/dcasa.scss',
    '/dcasa_ubicacion/static/src/scss/ubicacion_chat.scss',
        # el chat de la tienda (.o_dcbt_ind) sale en cualquier página
    '/dcasa_impulso/static/src/scss/impulso.scss',
    '/dcasa_brian_tienda/static/src/scss/brian_tienda.scss',
)


def _css(env, paquete):
    paquete = env['ir.qweb']._get_asset_bundle(paquete, css=True, js=False)
    paquete.preprocess_css()
    assert not paquete.css_errors, paquete.css_errors
    return ''.join(adjunto.raw.decode() for adjunto in paquete.css())


@tagged('post_install', '-at_install')
class TestPaquetesDeEstilos(TransactionCase):

    def test_las_hojas_internas_no_estan_en_el_paquete_comun_y_si_en_el_interno(self):
        comun = _css(self.env, 'web.assets_frontend')
        internas = _css(self.env, 'website_dcasa.assets_internas')
        for hoja in HOJAS_INTERNAS:
            if hoja.split('/')[1] not in self.env['ir.module.module']._installed():
                continue
            self.assertIn(f'/* {hoja} */', internas, f'{hoja} debe ir en website_dcasa.assets_internas')
            self.assertNotIn(f'/* {hoja} */', comun, f'{hoja} ya no debe ir en web.assets_frontend')
        for hoja in HOJAS_COMUNES:
            if hoja.split('/')[1] not in self.env['ir.module.module']._installed():
                continue
            self.assertIn(f'/* {hoja} */', comun, f'{hoja} debe seguir en web.assets_frontend')

    def test_los_tokens_no_generan_css_y_los_dos_paquetes_los_ven(self):
        """tokens.scss solo tiene variables; pago.scss (en el paquete interno) usa los $bc-* de la marca."""
        comun = _css(self.env, 'web.assets_frontend')
        parte = comun.split('/* /website_dcasa/static/src/scss/tokens.scss */', 1)[1]
        self.assertRegex(parte[:40].strip(), r'^/\*', 'tokens.scss no pinta reglas (solo variables)')
        internas = _css(self.env, 'website_dcasa.assets_internas')
        self.assertIn('.o_dcasa_pago', internas)
        self.assertNotIn('.o_dcasa_pago{', comun.replace(' ', ''))

    def test_el_chat_de_la_tienda_conserva_el_estilo_del_numero_de_casa(self):
        comun = _css(self.env, 'web.assets_frontend').replace(' ', '')
        self.assertIn('.o_dcbt_ind.o_dcbt_ind_campo{', comun)

    def test_el_paquete_interno_se_calienta_con_los_demas(self):
        from odoo.addons.dcasa_base.models.calentar import PAQUETES_DEL_SITIO
        self.assertIn(('website_dcasa.assets_internas', 'css'), PAQUETES_DEL_SITIO)


@tagged('post_install', '-at_install')
class TestPaginasLigeras(TransactionCase):

    def _ligera(self, ruta, objeto=None):
        sitio = self.env['website'].search([], limit=1)
        pedido = SimpleNamespace(httprequest=SimpleNamespace(path=ruta))
        with patch('odoo.addons.website_dcasa.models.website.request', pedido):
            return sitio._dcasa_pagina_ligera(objeto)

    def test_cuales_son_ligeras(self):
        producto = self.env['product.template'].new({'name': 'Algo'})
        for ruta in ('/', '/shop', '/shop/category/belleza-1', '/shop/page/2'):
            self.assertTrue(self._ligera(ruta), ruta)
        self.assertTrue(self._ligera('/shop/algo-12', producto), 'la ficha de un producto')

    def test_el_resto_baja_los_estilos_internos(self):
        for ruta in ('/shop/cart', '/shop/checkout', '/shop/address', '/shop/payment', '/shop/confirmation', '/my',
                     '/my/orders/5', '/mi-cuenta', '/socios', '/socios/premios', '/cuarto', '/contactus', '/terminos',
                     '/promociones', '/ruta-desconocida', '/shop/algo-12'):
            self.assertFalse(self._ligera(ruta), ruta)
        self.assertFalse(self._ligera('/shop/algo-12', self.env['res.partner'].new({})), 'solo un producto es ficha')

    def test_sin_peticion_no_es_ligera(self):
        sitio = self.env['website'].search([], limit=1)
        with patch('odoo.addons.website_dcasa.models.website.request', None):
            self.assertFalse(sitio._dcasa_pagina_ligera())


@tagged('post_install', '-at_install')
class TestPaquetesEnLasPaginas(HttpCase):

    def _hojas(self, ruta):
        html = self.url_open(ruta).text
        return re.findall(r'href="[^"]*/web/assets/[^"]*/([a-z_.]+)\.min\.css"', html)

    def test_la_portada_y_la_tienda_solo_bajan_un_css(self):
        for ruta in ('/', '/shop'):
            self.assertEqual(self._hojas(ruta), ['web.assets_frontend'], ruta)

    def test_la_ficha_de_producto_solo_baja_un_css(self):
        producto = self.env['product.template'].search([('is_published', '=', True), ('sale_ok', '=', True)], limit=1)
        if not producto:
            self.skipTest('no hay productos publicados')
        self.assertEqual(self._hojas(producto.website_url), ['web.assets_frontend'])

    def test_las_pantallas_internas_bajan_los_dos(self):
        for ruta in ('/shop/cart', '/socios', '/contactus', '/terminos'):
            self.assertEqual(self._hojas(ruta), ['web.assets_frontend', 'website_dcasa.assets_internas'], ruta)
