"""El panel en el celular, cómodo y legible (auditoría del 2027-01-01, medida en un teléfono de 390×844).

Lo que se vio, con su medida, y lo que fija `static/src/scss/zzz_celular_accesible.scss`:

* Al deslizar un pedido, la fila de botones de arriba («Nuevo», el engranaje…) se queda pegada y, como la cabecera es
  transparente desde el diseño del 2026-12-31, el pedido se leía a través de ella. Pegada, lleva el fondo de la página.
* Los rótulos de los campos («Cliente», «Celular») salían en gris #8F8F8F de 12,8 px: 3,2 de contraste. Ahora, 4,5 o
  más.
* Los botones de la cabecera medían 35-37 px de alto y los íconos de llamar o escribir, 6-14 px de ancho: ahora todo lo
  que se toca mide 40 px o más.
* Bajo las líneas de la venta, «Catálogo» se salía de la pantalla (los cuatro botones iban en una sola fila).
* La flecha de «volver» y el rayo de los accesos del registro no tenían nombre para el lector de pantalla
  (`static/src/xml/nombres_accesibles.xml`).
* La flecha de «volver» de un pedido quedaba en la barra de arriba, azul marino sobre azul marino y debajo de la
  campana: ni se veía ni se podía tocar. Ahora va primera, blanca, en el sitio del logo.
* La hoja de abajo (el menú ⋮) traía una tarjeta dentro de la hoja y renglones de 41 px: ahora es una sola hoja con
  renglones de 48 px.
"""
import os

from odoo import Command
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tools.misc import file_path

from .test_inicio_por_rol import ESPERAR_JS

HOJA = 'dcasa_interfaz/static/src/scss/zzz_celular_accesible.scss'

MEDIR_JS = """
    const visible = (e) => { const c = e.getBoundingClientRect(); return c.width > 0 && c.height > 0; };
    const numeros = (color) => (color.match(/[\\d.]+/g) || []).map(Number);
    const luz = ([r, g, b]) => {
        const f = (v) => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; };
        return .2126 * f(r) + .7152 * f(g) + .0722 * f(b);
    };
    const contraste = (a, b) => {
        const [x, y] = [luz(numeros(a)), luz(numeros(b))];
        return (Math.max(x, y) + .05) / (Math.min(x, y) + .05);
    };
    const fondoDe = (e) => {
        for (; e; e = e.parentElement) {
            const c = numeros(getComputedStyle(e).backgroundColor);
            if (c.length === 3 || c[3] === 1) { return 'rgb(' + c.slice(0, 3).join(',') + ')'; }
        }
        return 'rgb(255,255,255)';
    };
    const comoda = (e, que) => {
        const c = e.getBoundingClientRect();
        if (c.height < 40 || c.width < 40) {
            throw new Error(`${que} mide ${Math.round(c.width)}×${Math.round(c.height)}: se toca mal (menos de 40)`);
        }
    };
"""


@tagged('post_install', '-at_install')
class TestCelularAccesibleEnElCodigo(TransactionCase):

    def test_la_hoja_solo_toca_el_celular_el_foco_y_el_movimiento(self):
        with open(file_path(HOJA), encoding='utf-8') as archivo:
            scss = archivo.read()
        self.assertIn('media-breakpoint-down(md)', scss)
        self.assertIn('prefers-reduced-motion: reduce', scss)
        self.assertIn(':focus-visible', scss)
        # Ninguna regla suelta: todo va dentro de una consulta de celular, de foco o de movimiento reducido.
        nivel, fuera = 0, []
        for linea in scss.splitlines():
            limpia = linea.split('//')[0].strip()
            if nivel == 0 and limpia and not limpia.startswith('@'):
                fuera.append(limpia)
            nivel += limpia.count('{') - limpia.count('}')
        self.assertEqual(fuera, [], 'reglas fuera de una consulta @media / @include')


@tagged('post_install', '-at_install')
class TestCelularAccesibleEnElNavegador(HttpCase):
    browser_size = '390x844'
    touch_enabled = True

    def test_el_pedido_en_el_celular_se_toca_y_se_lee_bien(self):
        if os.environ.get('DCASA_SIN_NAVEGADOR'):
            self.skipTest('sin navegador')
        cliente = self.env['res.partner'].create({
            'name': 'Cliente Celular Accesible', 'phone': '+507 6000-0000', 'email': 'celular@example.com'})
        producto = self.env['product.product'].create({'name': 'ZZ PRODUCTO CELULAR', 'list_price': 10.0})
        orden = self.env['sale.order'].create({
            'partner_id': cliente.id,
            'order_line': [Command.create({'product_id': producto.id, 'product_uom_qty': 1})]})
        codigo = '(async () => {' + ESPERAR_JS + MEDIR_JS + """
            const hoja = await esperar(() => document.querySelector('.o_form_view .o_form_sheet'), 'el pedido');
            const cabecera = document.querySelector('.o_action_manager .o_control_panel');

            // 1. Pegada arriba al deslizar, la cabecera tapa lo que pasa por debajo.
            cabecera.classList.add('o_mobile_sticky');
            const fondo = numeros(getComputedStyle(cabecera).backgroundColor);
            if (fondo.length === 4 && fondo[3] < 1) {
                throw new Error('la cabecera pegada es transparente: el pedido se lee a través de los botones');
            }
            cabecera.classList.remove('o_mobile_sticky');

            // 2. Los botones de la cabecera y de la barra de estado se tocan con comodidad.
            const botones = [...document.querySelectorAll(
                '.o_control_panel .btn, .o_form_statusbar .o_statusbar_buttons > .btn')].filter(visible);
            if (botones.length < 4) { throw new Error('faltan botones en la cabecera: ' + botones.length); }
            for (const b of botones) {
                comoda(b, 'el botón «' + (b.textContent.trim() || b.getAttribute('aria-label') || b.className) + '»');
            }

            // 2b. Los botones de solo ícono dicen qué son (lector de pantalla).
            for (const b of botones) {
                if (!b.textContent.trim() && !b.getAttribute('aria-label') && !b.getAttribute('title')
                        && !b.querySelector('[aria-label]')) {
                    throw new Error('un botón de solo ícono no tiene nombre: ' + b.className);
                }
            }
            // 2c. «Volver»: en la barra de arriba, a la vista (blanca sobre el azul), sin nada encima y cómoda.
            const volver = document.querySelector('.o_main_navbar button.o_back_button');
            if (!volver) { throw new Error('no está la flecha de volver'); }
            if (volver.getAttribute('aria-label') !== 'Volver') {
                throw new Error('la flecha de volver no tiene nombre');
            }
            comoda(volver, 'la flecha de volver');
            const cajaVolver = volver.getBoundingClientRect();
            const encima = document.elementFromPoint(cajaVolver.left + cajaVolver.width / 2,
                                                     cajaVolver.top + cajaVolver.height / 2);
            if (!volver.contains(encima)) {
                throw new Error('la flecha de volver está tapada por ' + (encima && encima.className));
            }
            const seVe = contraste(getComputedStyle(volver).color, fondoDe(volver));
            if (seVe < 3) { throw new Error('la flecha de volver no se ve: contraste ' + seVe.toFixed(2)); }

            // 3. Los rótulos de los campos se leen (AA: 4,5).
            const rotulos = [...hoja.querySelectorAll('.o_group .o_form_label')].filter(visible);
            if (!rotulos.length) { throw new Error('no hay rótulos que medir'); }
            for (const r of rotulos) {
                const c = contraste(getComputedStyle(r).color, fondoDe(r));
                if (c < 4.5) {
                    throw new Error(`el rótulo «${r.textContent.trim()}» tiene contraste ${c.toFixed(2)} (pide 4,5)`);
                }
            }

            // 4. Llamar y escribir al cliente: íconos que se pueden tocar.
            const enlaces = [...hoja.querySelectorAll('.o_field_phone a, .o_field_email a')].filter(visible);
            if (!enlaces.length) { throw new Error('no salieron los íconos de llamar o escribir'); }
            for (const a of enlaces) { comoda(a, 'el ícono «' + (a.textContent.trim() || a.className) + '»'); }

            // 5. Los botones bajo las líneas caben en la pantalla.
            for (const b of [...hoja.querySelectorAll('.o_x2m_control_panel .btn')].filter(visible)) {
                const c = b.getBoundingClientRect();
                if (c.right > window.innerWidth + 1 || c.left < -1) {
                    throw new Error('«' + b.textContent.trim() + '» se sale de la pantalla');
                }
            }

            // 6. El menú ⋮ abre una sola hoja (sin tarjeta adentro) con renglones altos.
            const tres = [...document.querySelectorAll('.o_form_statusbar .o_statusbar_buttons .dropdown-toggle')]
                .filter(visible)[0];
            if (!tres) { throw new Error('no está el menú ⋮ del pedido'); }
            tres.click();
            const menu = await esperar(() => document.querySelector('.o_bottom_sheet .dropdown-menu'),
                                       'la hoja de abajo');
            await new Promise((ok) => setTimeout(ok, 600));
            const estilo = getComputedStyle(menu);
            if (estilo.boxShadow !== 'none') { throw new Error('la hoja trae una tarjeta con sombra adentro'); }
            const renglones = [...menu.querySelectorAll('.dropdown-item')].filter(visible);
            if (renglones.length < 3) { throw new Error('el menú ⋮ salió con ' + renglones.length + ' opciones'); }
            for (const r of renglones) {
                const alto = r.getBoundingClientRect().height;
                if (alto < 44) { throw new Error(`«${r.textContent.trim()}» mide ${Math.round(alto)} px de alto`); }
            }
            if (document.documentElement.scrollWidth > window.innerWidth + 1) {
                throw new Error('la página se sale de lado');
            }
            console.log('test successful');
        })();"""
        self.browser_js(f'/odoo/action-sale.action_quotations/{orden.id}', codigo, login='admin')
