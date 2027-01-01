"""«Iniciar sesión» (/web/login) en el celular, medido en Chrome: la burbuja flotante de WhatsApp no queda encima de
ningún botón ni enlace del formulario, ni al abrir la página ni al deslizarla (tapaba «Usa una llave de acceso»; falla
vista el 1 de enero de 2027). En el resto del sitio la burbuja sigue."""
from odoo.tests import tagged

from .chrome_movil import ChromeMovilCase

ALTO_CELULAR = 667

MEDIR = """
    (async () => {
        const esperar = (ms) => new Promise((ok) => setTimeout(ok, ms));
        for (let i = 0; i < 100 && document.body.getAttribute('is-ready') !== 'true'; i++) { await esperar(50); }
        // El formulario nace escondido y lo enseña el JavaScript de la página: se espera a que se vea.
        for (let i = 0; i < 100 && !document.querySelector('.oe_login_form')?.getBoundingClientRect().width
             && location.pathname.startsWith('/web/login'); i++) { await esperar(50); }
        await esperar(300);
        const burbuja = document.querySelector('.o_dcasa_wa_float');
        const visible = !!burbuja && getComputedStyle(burbuja).display !== 'none';
        const tapados = [];
        let medidos = 0;
        const form = document.querySelector('.oe_login_form');
        const zona = form ? (form.closest('.oe_website_login_container') || form.parentElement) : null;
        if (zona) {
            for (const el of zona.querySelectorAll('a, button, input:not([type=hidden])')) {
                if (!el.getBoundingClientRect().width) { continue; }
                medidos += 1;
                if (!visible) { continue; }
                // Se desliza la página hasta dejar el control a la altura de la burbuja (si la página da para tanto).
                const antes = el.getBoundingClientRect(), b = burbuja.getBoundingClientRect();
                for (const caja of [document.querySelector('#wrapwrap'), document.scrollingElement]) {
                    if (caja) { caja.scrollTop += (antes.top + antes.bottom) / 2 - (b.top + b.bottom) / 2; }
                }
                await esperar(30);
                const r = el.getBoundingClientRect();
                if (r.left < b.right && r.right > b.left && r.top < b.bottom && r.bottom > b.top) {
                    tapados.push((el.textContent || el.name || el.className).trim().slice(0, 40));
                }
            }
        }
        return { hayBurbuja: !!burbuja, visible, formulario: !!form, medidos, tapados };
    })()
"""


@tagged('post_install', '-at_install')
class TestEntradaEnElCelular(ChromeMovilCase):

    def _medir(self, ruta, ancho=390):
        with self._chrome_movil(ancho) as browser:
            if ancho < 768:
                # El alto que de verdad le queda a un teléfono con las barras del navegador a la vista: ahí el final
                # del formulario cae a la altura de la burbuja.
                browser._websocket_request('Emulation.setDeviceMetricsOverride', params={
                    'width': ancho, 'height': ALTO_CELULAR, 'deviceScaleFactor': 2, 'mobile': True})
            browser.navigate_to(self.base_url() + ruta, wait_stop=True)
            self.assertTrue(browser._wait_ready(), f'{ruta} no terminó de cargar')
            return self._evaluar(browser, MEDIR)

    def test_la_burbuja_no_tapa_los_botones_de_iniciar_sesion(self):
        medida = self._medir('/web/login')
        self.assertTrue(medida['formulario'], f'/web/login trae su formulario ({medida})')
        self.assertGreaterEqual(medida['medidos'], 3, f'Se midieron el correo, la contraseña y el botón ({medida})')
        self.assertFalse(medida['tapados'], f'La burbuja de WhatsApp no tapa nada del formulario ({medida})')

    def test_la_burbuja_sigue_en_el_resto_del_sitio(self):
        medida = self._medir('/contactus')
        if not medida['hayBurbuja']:
            self.skipTest('Con el chat de la tienda encendido, la burbuja de WhatsApp no sale en esta página')
        self.assertTrue(medida['visible'], f'Fuera de «Iniciar sesión» la burbuja se ve ({medida})')
        # Y en la computadora, «Iniciar sesión» la conserva: ahí no tapa nada.
        medida = self._medir('/web/login', ancho=1280)
        self.assertTrue(medida['visible'], f'En la computadora la burbuja sigue en /web/login ({medida})')
        self.assertFalse(medida['tapados'], medida)
