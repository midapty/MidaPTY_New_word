"""La barra de abajo del celular (pedido del dueño, 2026-12-21): nunca dos «Agregar al carrito» a la vez en pantalla.
Sale solo cuando el botón de la ficha ya no se ve, y se esconde al volver a verlo."""
from odoo.addons.website_dcasa.tests.chrome_movil import ChromeMovilCase
from odoo.tests import tagged

MEDIR = """
    (async () => {
        const esperar = (ms) => new Promise((ok) => setTimeout(ok, ms));
        for (let i = 0; i < 200 && document.body.getAttribute('is-ready') !== 'true'; i++) { await esperar(50); }
        await esperar(400);
        const barra = document.querySelector('.o_impulso_barra_movil');
        const visible = () => barra.classList.contains('is-visible') && getComputedStyle(barra).display !== 'none';
        const arriba = visible();
        window.scrollTo(0, document.body.scrollHeight);
        await esperar(400);
        const abajo = visible();
        window.scrollTo(0, 0);
        await esperar(400);
        return { arriba, abajo, deNuevoArriba: visible() };
    })()
"""


@tagged('post_install', '-at_install')
class TestBarraMovil(ChromeMovilCase):

    def test_la_barra_sale_solo_cuando_el_boton_no_se_ve(self):
        sitio = self.env['website'].search([], limit=1)
        ajuste = self.env['dcasa.impulso'].search([('website_id', '=', sitio.id)]) or \
            self.env['dcasa.impulso'].create({'website_id': sitio.id})
        ajuste.write({'activo': True, 'usar_barra_movil': True})
        producto = self.env['product.template'].create({
            'name': 'Producto barra de prueba', 'list_price': 10, 'is_published': True,
            'description_ecommerce': '<p>' + 'Texto de relleno. ' * 400 + '</p>'})
        with self._chrome_movil(390) as browser:
            browser.navigate_to(self.base_url() + producto.website_url, wait_stop=True)
            self.assertTrue(browser._wait_ready())
            m = self._evaluar(browser, MEDIR)
        self.assertFalse(m['arriba'], 'con el botón a la vista no hay segunda barra')
        self.assertTrue(m['abajo'], 'al bajar, la barra aparece')
        self.assertFalse(m['deNuevoArriba'], 'al volver arriba, se esconde')
