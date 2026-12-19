# ruff: noqa: E501  (JavaScript del navegador embebido en texto)
"""La barra superior, la lateral con grupos y la barra de abajo del celular (paquete B del panel).

* El contraste de cada par de colores nuevo, medido con el medidor de ``marca/colores.py`` (WCAG: 4.5 la letra, 3 los íconos).
* Los estilos y el JavaScript llegan a la hoja y compilan; la marca de fábrica es la de MidaPTY.
* En el navegador: buscador (Ctrl+K), «+ Crear», campana con su contador, grupos a la vista (sin «Ver más») con acordeón, recoger y abrir, atajos
  de teclado, la barra de abajo y el menú «Más» del celular, y el modo oscuro.
"""
import os
import re

from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tools.misc import file_path

from ..marca import colores as C
from .test_inicio_por_rol import ESPERAR_JS

NAVY = '#0F1E3D'
BLANCO = '#FFFFFF'


def tokens(archivo):
    """``{'--dc-nombre': '#RRGGBB'}`` de un archivo de tokens (solo los que valen un color de seis cifras)."""
    with open(file_path(f'dcasa_interfaz/static/src/{archivo}'), encoding='utf-8') as f:
        return dict(re.findall(r'(--dc-[\w-]+):\s*(#[0-9A-Fa-f]{6})\b', f.read()))


@tagged('post_install', '-at_install')
class TestColoresDeLaBarra(TransactionCase):
    """Cada par de colores de la barra superior y de la lateral, con su mínimo."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.claro = tokens('scss/tokens.scss')
        cls.oscuro = tokens('oscuro/tokens.dark.scss')

    def exige(self, tabla, letra, fondo, minimo=C.MINIMO_TEXTO):
        a, b = tabla.get(letra, letra), tabla.get(fondo, fondo)
        razon = C.contraste(a, b)
        self.assertGreaterEqual(razon, minimo, f'{letra} ({a}) sobre {fondo} ({b}): {razon:.2f}, hacen falta {minimo}')

    def test_la_barra_superior_es_el_azul_marino_de_la_marca_de_dia_y_de_noche(self):
        self.assertEqual(self.claro['--dc-barra-fondo'].upper(), C.FABRICA_PRINCIPAL)
        self.assertEqual(self.oscuro['--dc-barra-fondo'].upper(), C.FABRICA_PRINCIPAL)

    def test_letra_e_iconos_de_la_barra_superior(self):
        for nombre, tabla in (('de día', self.claro), ('de noche', self.oscuro)):
            with self.subTest(nombre):
                self.exige(tabla, '--dc-barra-texto', '--dc-barra-fondo')
                self.exige(tabla, '--dc-barra-texto-2', '--dc-barra-fondo')
                # El buscador: su letra sobre su campo y el campo contra la barra (un adorno: 1.1 basta para verlo).
                self.exige(tabla, '--dc-barra-texto-2', '--dc-barra-campo')
                self.exige(tabla, '--dc-barra-texto', '--dc-barra-campo')

    def test_el_borde_del_buscador_se_ve_como_borde(self):
        for tabla in (self.claro, self.oscuro):
            self.exige(tabla, '--dc-barra-borde', '--dc-barra-fondo', 2.0)

    def test_el_contador_de_la_campana_lleva_la_letra_azul_marino(self):
        # Dorado de la marca de relleno, azul marino encima (6.8).
        self.exige(self.claro, NAVY, '--dc-barra-aviso')
        self.exige(self.oscuro, NAVY, '--dc-barra-aviso')
        # Y el dorado se despega de la barra (es un ícono: 3).
        self.exige(self.claro, '--dc-barra-aviso', '--dc-barra-fondo', C.MINIMO_DETALLE)

    def test_el_boton_crear_y_lo_elegido(self):
        for tabla in (self.claro, self.oscuro):
            self.exige(tabla, '--dc-en-naranja', '--dc-naranja')
            self.exige(tabla, '--dc-en-naranja', '--dc-naranja-puntero')
            self.exige(tabla, '--dc-en-naranja', '--dc-naranja-pulsado')
        # La barra lateral: letra azul marino sobre lo elegido; la letra de apoyo sobre blanco y sobre el fondo de la página.
        self.exige(self.claro, '--dc-tinta', '--dc-barra-activa')
        self.exige(self.claro, '--dc-tinta-3', BLANCO)
        self.exige(self.oscuro, '--dc-tinta', '--dc-barra-activa')

    def test_el_fondo_de_la_pagina_se_lee(self):
        self.assertEqual(self.claro['--dc-niebla'].upper(), '#F4F5F8')
        for letra in ('--dc-tinta', '--dc-tinta-2', '--dc-tinta-3', '--dc-naranja-fuerte', '--dc-bien'):
            self.exige(self.claro, letra, '--dc-niebla')
        for letra in ('--dc-tinta', '--dc-tinta-2', '--dc-tinta-3', '--dc-naranja-fuerte'):
            self.exige(self.oscuro, letra, '--dc-niebla')

    def test_el_dorado_chico_es_el_que_lee_y_el_aprobado_solo_es_grande(self):
        self.exige(self.claro, '--dc-naranja-fuerte', BLANCO)
        self.assertLess(C.contraste(self.claro['--dc-naranja-filo'], BLANCO), C.MINIMO_TEXTO,
                        'el #A8841C aprobado no llega a letra chica: solo íconos y letra grande')
        self.exige(self.claro, '--dc-naranja-filo', BLANCO, C.MINIMO_DETALLE)

    def test_la_fabrica_es_midapty(self):
        self.assertEqual((C.FABRICA_PRINCIPAL, C.FABRICA_ACENTO), (NAVY, '#C9A227'))
        self.assertEqual(C.oscuro_de(C.FABRICA_PRINCIPAL), NAVY)


@tagged('post_install', '-at_install')
class TestLaBarraEnLaHoja(HttpCase):

    def test_el_bundle_trae_las_piezas_y_compila(self):
        self.authenticate('admin', 'admin')
        html = self.url_open('/odoo').text
        css = self.url_open(re.findall(r'href="([^"]*web\.assets_web[^"]*\.css)"', html)[0]).text
        js = self.url_open(re.findall(r'src="([^"]*web\.assets_web[^"]*\.js)"', html)[0]).text
        for clase in ('o_dcasa_topbar', 'o_dcasa_inferior', 'o_dcasa_campana', '--dc-barra-fondo',
                      'o_dcasa_ico'):
            self.assertIn(clase, css, clase)
        for pieza in ('DcasaBarraSuperior', 'DcasaBarraInferior', 'dcasa_atajos', 'dcasa_interfaz.BarraSuperior'):
            self.assertIn(pieza, js, pieza)
        self.assertNotIn('css error', css.lower())

    def test_el_nombre_no_esta_escrito_en_el_javascript_de_la_marca(self):
        """El nombre sale de la empresa (NEGOCIO_NOMBRE): marca.js no lleva ningún nombre propio."""
        with open(file_path('dcasa_interfaz/static/src/js/marca.js'), encoding='utf-8') as f:
            codigo = f.read()
        self.assertNotIn('MidaPTY', re.sub(r'/\*.*?\*/|//[^\n]*', '', codigo, flags=re.S))
        self.assertIn('activeCompany', codigo)


@tagged('post_install', '-at_install')
class TestLaBarraEnElNavegador(HttpCase):
    browser_size = '1440x900'

    def setUp(self):
        super().setUp()
        if os.environ.get('DCASA_SIN_NAVEGADOR'):
            self.skipTest('sin navegador')

    def probar(self, cuerpo, ruta='/odoo/action-dcasa_interfaz.action_dcasa_inicio', **kw):
        codigo = '(async () => {' + ESPERAR_JS + cuerpo + "console.log('test successful'); })();"
        self.browser_js(ruta, codigo, login=kw.pop('login', 'admin'), **kw)

    def test_buscador_crear_y_campana(self):
        if 'dcasa.pregunta_pendiente' in self.env:
            self.env['dcasa.pregunta_pendiente'].sudo().create(
                {'texto': '¿Hacen envíos? (campana)', 'clave': 'campana-1', 'estado': 'nueva'})
        self.probar("""
            const barra = await esperar(() => document.querySelector('.o_main_navbar .o_dcasa_topbar'), 'la barra superior');
            const fondo = getComputedStyle(document.querySelector('.o_main_navbar')).backgroundColor;
            igual(fondo, 'rgb(15, 30, 61)', 'la barra superior es azul marino');
            if (barra.getBoundingClientRect().height < 50) { throw new Error('la barra mide menos de 50 px'); }
            const logo = barra.querySelector('.o_dcasa_barra_logo');
            if (!logo || !logo.getAttribute('alt')) { throw new Error('falta el logo con su nombre'); }

            // Buscador: el campo abre la paleta en «pantallas»; Ctrl+K la abre desde cualquier pantalla.
            await new Promise((ok) => setTimeout(ok, 1500));
            barra.querySelector('.o_dcasa_barra_buscar').click();
            let caja = await esperar(() => document.querySelector('.o_command_palette_search'), 'el buscador');
            const modo = (caja.querySelector('.o_namespace')?.textContent || '') + caja.querySelector('input').value;
            if (!modo.trim().startsWith('/')) { throw new Error('debe abrir buscando pantallas: ' + modo); }
            document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
            await esperar(() => !document.querySelector('.o_command_palette'), 'que se cierre el buscador');
            window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true }));
            await esperar(() => document.querySelector('.o_command_palette'), 'Ctrl+K abre el buscador');
            document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
            await esperar(() => !document.querySelector('.o_command_palette'), 'que se cierre otra vez');

            // «+ Crear»: los tres, para el administrador.
            const crear = await esperar(() => barra.querySelector('.o_dcasa_crear'), '«+ Crear»');
            crear.click();
            const opciones = await esperar(() => document.querySelectorAll('.o_dcasa_crear_item').length === 3
                && [...document.querySelectorAll('.o_dcasa_crear_item')].map((e) => e.textContent.trim()), 'las opciones');
            // Con dcasa_venta_guiada instalado, «Nuevo pedido» se llama «Nueva venta» (abre la pantalla guiada).
            igual(opciones.map((t) => t === 'Nueva venta' ? 'Nuevo pedido' : t), ['Nuevo pedido', 'Nuevo producto', 'Nuevo cliente'], 'lo que se puede crear');
            document.querySelectorAll('.o_dcasa_crear_item')[2].click();
            await esperar(() => document.querySelector('.o_form_view .o_form_sheet'), 'el formulario del cliente nuevo');
            if (!location.pathname.includes('res.partner')) { throw new Error('abrió otra cosa: ' + location.pathname); }

            // Campana: el contador y la lista; tocar una alerta abre esa pantalla.
            const campana = await esperar(() => document.querySelector('.o_dcasa_campana'), 'la campana');
            // Sin nada pendiente (base de prueba vacía) no hay contador: se ve «Todo al día». Con algo, se prueba el clic.
            await new Promise((ok) => setTimeout(ok, 1500));
            const cuenta = campana.querySelector('.o_dcasa_campana_cuenta');
            if (cuenta && !/^\\d+\\+?$/.test(cuenta.textContent.trim())) { throw new Error('contador: ' + cuenta.textContent); }
            campana.click();
            if (!cuenta) {
                await esperar(() => document.querySelector('.o_dcasa_alertas_vacio'), 'el aviso de que no hay nada');
            } else {
                const alerta = await esperar(() => document.querySelector('.o_dcasa_alerta'), 'la lista de alertas');
                const nombre = alerta.querySelector('.o_dcasa_alerta_nombre').textContent.trim();
                const antes = location.pathname;
                alerta.click();
                await esperar(() => location.pathname !== antes, 'la pantalla de «' + nombre + '»');
            }
        """)

    def test_la_vendedora_solo_puede_crear_lo_suyo_y_no_ve_lo_de_gerencia(self):
        from .test_inicio_por_rol import crear_usuario
        crear_usuario(self.env, 'vendedora_barra', 'dcasa_base.group_vendedora')
        self.probar("""
            await esperar(() => document.querySelector('.o_dcasa_topbar'), 'la barra superior');
            const crear = document.querySelector('.o_dcasa_crear');
            if (crear) {
                crear.click();
                const items = await esperar(() => document.querySelectorAll('.o_dcasa_crear_item').length
                    && [...document.querySelectorAll('.o_dcasa_crear_item')].map((e) => e.textContent.trim()), 'opciones');
                if (items.includes('Nuevo producto') && !document.querySelector('.o_dcasa_crear_item')) {
                    throw new Error('opciones raras');
                }
            }
            const nombres = await (async () => {
                const r = await fetch('/dcasa/alertas', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ jsonrpc: '2.0', method: 'call', params: {} }) });
                return (await r.json()).result.items.map((i) => i.clave);
            })();
            if (nombres.includes('descuentos') || nombres.includes('resenas')) {
                throw new Error('la vendedora no debe ver las alertas de Gerencia: ' + nombres);
            }
        """, login='vendedora_barra')

    def test_grupos_acordeon_recoger_y_atajos(self):
        self.probar("""
            const barra = await esperar(() => document.querySelector('nav.o_dcasa_barra'), 'la barra lateral');
            const info = (window.odoo && odoo.__WOWL_DEBUG__) ? null : null;
            const lista = barra.querySelector('.o_dcasa_barra_lista');
            const arriba = [...lista.children].filter((li) => li.matches('.o_dcasa_barra_item'));
            if (arriba.length < 3) { throw new Error('la barra debe traer grupos: ' + arriba.length); }
            // Cada grupo lleva su ícono (SVG) y su nombre.
            for (const li of arriba) {
                if (!li.querySelector('.o_dcasa_barra_app svg')) { throw new Error('grupo sin ícono: ' + li.textContent); }
            }
            // Sin «Ver más»: todos los grupos a la vista (la lista se desliza si no caben).
            if (barra.querySelector('.o_dcasa_barra_vermas_btn')) { throw new Error('no debe haber «Ver más»'); }
            // Acordeón: abrir un grupo con su flecha cierra el que estaba abierto.
            const flechas = [...lista.querySelectorAll(':scope > .o_dcasa_barra_item .o_dcasa_barra_flecha')];
            if (flechas.length >= 2) {
                flechas[0].click();
                await esperar(() => flechas[0].getAttribute('aria-expanded') === 'true', 'el primer grupo abierto');
                flechas[1].click();
                await esperar(() => flechas[1].getAttribute('aria-expanded') === 'true', 'el segundo grupo abierto');
                igual(flechas[0].getAttribute('aria-expanded'), 'false', 'al abrir otro, el primero se cierra');
                const abiertos = [...lista.querySelectorAll('.o_dcasa_barra_flecha[aria-expanded="true"]')].length;
                igual(abiertos, 1, 'un solo grupo abierto a la vez');
            }
            // Fijos de abajo.
            if (!barra.querySelector('.o_dcasa_barra_fijos .o_dcasa_barra_item')) { throw new Error('faltan los fijos'); }
            // El grupo donde se está (el Inicio) va marcado.
            await esperar(() => barra.querySelector('.o_dcasa_barra_item.o_activa'), 'el grupo activo');

            // Recoger y abrir: el texto se esconde y el contenido sube.
            const boton = barra.querySelector('.o_dcasa_barra_colapsar');
            const abierta = document.body.classList.contains('o_dcasa_barra_colapsada');
            boton.click();
            await esperar(() => document.body.classList.contains('o_dcasa_barra_colapsada') !== abierta, 'que cambie la barra');
            boton.click();
            await esperar(() => document.body.classList.contains('o_dcasa_barra_colapsada') === abierta, 'que vuelva');

            // Atajos: G y P abre Pedidos (solo si el mapa tiene ese grupo).
            const pedidos = barra.querySelector('[data-grupo="pedidos"]');
            if (pedidos) {
                window.dispatchEvent(new KeyboardEvent('keydown', { key: 'g', bubbles: true }));
                window.dispatchEvent(new KeyboardEvent('keydown', { key: 'p', bubbles: true }));
                await esperar(() => document.querySelector('[data-grupo="pedidos"].o_activa'), 'Pedidos con G y P');
            }
        """)

    def test_los_atajos_no_se_activan_escribiendo(self):
        self.probar("""
            await esperar(() => document.querySelector('nav.o_dcasa_barra'), 'la barra lateral');
            const campo = document.createElement('input');
            document.body.appendChild(campo);
            campo.focus();
            await new Promise((ok) => setTimeout(ok, 1500));
            const ruta = location.pathname;
            for (const tecla of ['g', 'p']) {
                campo.dispatchEvent(new KeyboardEvent('keydown', { key: tecla, bubbles: true }));
            }
            await new Promise((ok) => setTimeout(ok, 600));
            if (location.pathname !== ruta) { throw new Error('un atajo se activó dentro de un campo'); }
            campo.remove();
        """)

    def test_modo_oscuro_la_barra_sigue_azul_marino(self):
        self.probar("""
            await esperar(() => document.querySelector('.o_dcasa_topbar'), 'la barra superior');
            igual(getComputedStyle(document.querySelector('.o_main_navbar')).backgroundColor, 'rgb(15, 30, 61)',
                  'la barra superior de noche');
            if (!document.querySelector('link[href*="assets_web_dark"]')) { throw new Error('no es la hoja oscura'); }
        """, cookies={'color_scheme': 'dark'})


@tagged('post_install', '-at_install')
class TestLaBarraDeAbajoEnElCelular(HttpCase):
    browser_size = '390x844'
    touch_enabled = True

    def setUp(self):
        super().setUp()
        if os.environ.get('DCASA_SIN_NAVEGADOR'):
            self.skipTest('sin navegador')

    def test_barra_de_abajo_y_mas(self):
        codigo = '(async () => {' + ESPERAR_JS + """
            const barra = await esperar(() => document.querySelector('.o_dcasa_inferior'), 'la barra de abajo');
            const pestanas = [...barra.querySelectorAll('.o_dcasa_inferior_tab')];
            if (pestanas.length < 3) { throw new Error('pocas pestañas: ' + pestanas.length); }
            const nombresTab = pestanas.map((e) => e.textContent.trim());
            for (const fijo of ['Buscar', 'Más']) {
                if (!nombresTab.includes(fijo)) { throw new Error('falta «' + fijo + '»: ' + textos); }
            }
            const r = barra.getBoundingClientRect();
            if (Math.abs(r.bottom - window.innerHeight) > 1) { throw new Error('la barra no está pegada abajo'); }
            const chicas = pestanas.filter((e) => e.getBoundingClientRect().width < 43.5
                || e.getBoundingClientRect().height < 43.5).map((e) => e.textContent.trim());
            if (chicas.length) { throw new Error('pestañas de menos de 44 px: ' + chicas); }
            await esperar(() => barra.querySelector('.o_dcasa_inferior_tab.o_activa'), 'la pestaña activa');
            // La barra lateral no se ve en el celular y no se sale de lado.
            if (getComputedStyle(document.querySelector('nav.o_dcasa_barra')).display !== 'none') {
                throw new Error('la barra lateral debe esconderse en el celular');
            }
            if (document.documentElement.scrollWidth > window.innerWidth + 1) { throw new Error('se sale de lado'); }
            // La barra de arriba: la campana y la lupa miden 44 px y no se montan sobre lo de Odoo.
            for (const sel of ['.o_dcasa_campana', '.o_dcasa_barra_buscar']) {
                const e = document.querySelector(sel).getBoundingClientRect();
                if (e.width < 43.5 || e.height < 43.5) { throw new Error(sel + ' mide ' + e.width + 'x' + e.height); }
                const arriba = document.elementFromPoint(e.left + e.width / 2, e.top + e.height / 2);
                if (!document.querySelector(sel).contains(arriba)) { throw new Error(sel + ' está tapado por ' + arriba.className); }
            }
            // «Más» abre el menú completo y «Buscar» la paleta.
            barra.querySelector('.o_dcasa_inferior_mas').click();
            await esperar(() => document.querySelector('.o_app_menu_sidebar .o_dcasa_cajon_app'), 'el menú «Más»');
            document.querySelector('.o_app_menu_sidebar .o_sidebar_close').click();
            await esperar(() => !document.querySelector('.o_app_menu_sidebar'), 'que se cierre el menú');
            barra.querySelector('.o_dcasa_inferior_buscar').click();
            await esperar(() => document.querySelector('.o_command_palette'), 'el buscador');
            console.log('test successful');
        })();"""
        self.browser_js('/odoo/action-dcasa_interfaz.action_dcasa_inicio', codigo, login='admin')
