"""El diseño aprobado por el dueño el 2026-12-31: relleno de acción azul marino con letra blanca, «volver» en un botón,
la Actividad a la derecha con borde que se arrastra y hojas nuevas que solo usan las fichas de color."""
import os
import re

from odoo import Command
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tools.misc import file_path

HOJAS_NUEVAS = (
    'dcasa_interfaz/static/src/scss/zzz_moderno.scss',
    'dcasa_interfaz/static/src/scss/zzz_volver.scss',
    'dcasa_interfaz/static/src/scss/zzz_corredizo.scss',
    'dcasa_interfaz/static/src/scss/zzz_productos_graficos.scss',
    'dcasa_interfaz/static/src/scss/zzz_celular_accesible.scss',
    'dcasa_pedidos/static/src/scss/zz_pedido_moderno.scss',
    'dcasa_conversaciones/static/src/scss/zz_moderno.scss',
)


def leer(ruta):
    with open(file_path(ruta), encoding='utf-8') as archivo:
        return archivo.read()


def sin_comentarios(scss):
    return re.sub(r'//[^\n]*|/\*.*?\*/', '', scss, flags=re.S)


@tagged('post_install', '-at_install')
class TestDisenoModernoEnElCodigo(TransactionCase):

    def test_las_hojas_nuevas_no_escriben_la_marca_a_mano(self):
        """El azul marino y el dorado salen de las fichas (--dc-*): así la noche y la marca de cada negocio los
        heredan. Ni el nombre ni los colores de la marca van escritos en una hoja nueva."""
        for ruta in HOJAS_NUEVAS:
            with self.subTest(hoja=ruta):
                scss = sin_comentarios(leer(ruta))
                self.assertNotRegex(scss, r'(?i)#0F1E3D|#C9A227|#F3E3A6|#8A6D12|#A8841C')
                self.assertNotRegex(scss, r'201,\s*162,\s*39')
                self.assertIn('var(--dc-', scss)

    def test_el_dorado_de_detalle_existe_de_dia_y_de_noche(self):
        for ruta in ('dcasa_interfaz/static/src/scss/tokens.scss',
                     'dcasa_interfaz/static/src/oscuro/tokens.dark.scss'):
            fichas = leer(ruta)
            for ficha in ('--dc-oro:', '--dc-en-oro:', '--dc-borde-suave:', '--dc-fondo-suave:'):
                self.assertIn(ficha, fichas, f'{ruta}: falta {ficha}')

    def test_el_panel_de_actividad_va_al_lado_solo_si_cabe(self):
        js = leer('dcasa_interfaz/static/src/js/actividad.js')
        self.assertIn('export const ANCHO_PANEL_AL_LADO = 1280;', js)
        self.assertIn('return disposicionDelPanel(disposicion, browser.innerWidth, abajo);', js)

    def test_los_paneles_corredizos_tienen_limites_y_recuerdan_el_ancho(self):
        js = leer('dcasa_interfaz/static/src/js/corredizo.js')
        for trozo in ('".o-mail-Form-chatter.o-aside"', '"--dc-actividad-ancho"', '"dcasa.actividad_ancho"',
                      '".o_dcj.o_dcj_ficha_abierta .o_dcj_ficha"', '"--dcj-col-ficha"', '"dcasa.ficha_ancho"',
                      'export function anchoPermitido(', 'localStorage.setItem'):
            self.assertIn(trozo, js)
        self.assertIn('var(--dc-actividad-ancho, 400px)', leer('dcasa_interfaz/static/src/scss/zzz_corredizo.scss'))
        ficha = leer('dcasa_conversaciones/static/src/scss/panel.scss')
        self.assertEqual(ficha.count('var(--dcj-col-ficha, 320px)'), 2)

    def test_volver_es_el_mismo_enlace_de_odoo(self):
        """Solo cambia cómo se ve la miga de «volver»: no se toca la plantilla (misma tecla rápida, mismo destino)."""
        scss = leer('dcasa_interfaz/static/src/scss/zzz_volver.scss')
        self.assertIn('.breadcrumb-item.o_back_button', scss)
        self.assertIn('media-breakpoint-up(md)', scss)


@tagged('post_install', '-at_install')
class TestDisenoModernoEnElNavegador(HttpCase):

    def test_volver_actividad_a_la_derecha_y_boton_principal(self):
        if os.environ.get('DCASA_SIN_NAVEGADOR'):
            self.skipTest('sin navegador')
        cliente = self.env['res.partner'].create({'name': 'Cliente Diseño Moderno'})
        producto = self.env['product.product'].create({'name': 'Producto diseño moderno', 'list_price': 10.0})
        self.env['sale.order'].create({
            'partner_id': cliente.id,
            'order_line': [Command.create({'product_id': producto.id, 'product_uom_qty': 1})]})
        cuerpo = r"""
(async () => {
    const esperar = async (cond, que) => {
        for (let i = 0; i < 150; i++) {
            const r = cond();
            if (r) { return r; }
            await new Promise((s) => setTimeout(s, 100));
        }
        throw new Error('No apareció: ' + que);
    };
    const ancha = window.innerWidth >= 1280;
    try {
        window.localStorage.removeItem('dcasa.actividad_visible');
        window.localStorage.removeItem('dcasa.actividad_ancho');
    } catch (e) { /* sin almacenamiento */ }
    // 1. La lista: un solo botón relleno (azul marino, letra blanca).
    const nuevo = await esperar(() => document.querySelector('.o_list_view .o_control_panel .o_list_button_add, '
        + '.o_control_panel .o_list_button_add, .o_control_panel .btn-primary'), 'el botón principal de la lista');
    const estilo = getComputedStyle(nuevo);
    if (estilo.backgroundColor !== 'rgb(15, 30, 61)' || estilo.color !== 'rgb(255, 255, 255)') {
        throw new Error(`el botón principal va en azul marino con letra blanca: ${estilo.backgroundColor} / `
                        + estilo.color);
    }
    // 2. Se abre el pedido: «volver» es un botón con el nombre de la lista, a la izquierda del título.
    (await esperar(() => document.querySelector('.o_data_row .o_data_cell'), 'la fila del pedido')).click();
    await esperar(() => document.querySelector('.o_form_view .o_form_sheet'), 'el formulario del pedido');
    const volver = await esperar(() => document.querySelector('.o_control_panel .breadcrumb-item.o_back_button > a'),
                                 'el botón de volver');
    const cajaVolver = volver.getBoundingClientRect();
    if (cajaVolver.height < 36 || cajaVolver.width < 60) { throw new Error('«volver» debe ser un botón cómodo'); }
    if (!volver.textContent.trim()) { throw new Error('«volver» dice a dónde vuelve'); }
    if (getComputedStyle(volver, '::before').content === 'none') { throw new Error('«volver» lleva su flecha'); }
    // 3. La Actividad: a la derecha del pedido si la pantalla es ancha; debajo si no.
    (await esperar(() => document.querySelector('.o_dcasa_actividad_boton'), 'el botón Actividad')).click();
    const panel = await esperar(() => document.querySelector('.o-mail-Form-chatter'), 'el panel de actividad');
    const hoja = document.querySelector('.o_form_view .o_form_sheet').getBoundingClientRect();
    const cajaPanel = panel.getBoundingClientRect();
    if (ancha !== panel.classList.contains('o-aside')) {
        throw new Error(ancha ? 'en pantalla ancha la actividad va al lado' : 'en pantalla angosta va debajo');
    }
    if (ancha) {
        if (cajaPanel.left < hoja.right - 1) { throw new Error('la actividad va a la derecha del pedido'); }
        if (Math.abs(cajaPanel.width - 400) > 2) { throw new Error('nace con 400 px: ' + cajaPanel.width); }
        // 4. Se arrastra el borde: el panel crece y se recuerda.
        const y = cajaPanel.top + 80;
        const evento = (tipo, x) => new PointerEvent(
            tipo, {bubbles: true, cancelable: true, button: 0, clientX: x, clientY: y});
        panel.dispatchEvent(evento('pointerdown', cajaPanel.left + 4));
        document.dispatchEvent(evento('pointermove', cajaPanel.left - 100));
        document.dispatchEvent(evento('pointerup', cajaPanel.left - 100));
        await esperar(() => Math.abs(panel.getBoundingClientRect().width - 500) <= 3,
                      'el panel más ancho tras arrastrar');
        if (window.localStorage.getItem('dcasa.actividad_ancho') !== '500') {
            throw new Error('no recordó el ancho: ' + window.localStorage.getItem('dcasa.actividad_ancho'));
        }
        window.localStorage.removeItem('dcasa.actividad_ancho');
    }
    if (document.documentElement.scrollWidth > window.innerWidth + 1) { throw new Error('la página se sale de lado'); }
    window.localStorage.removeItem('dcasa.actividad_visible');
    // 5. «Volver» regresa a la lista.
    volver.click();
    await esperar(() => document.querySelector('.o_list_view'), 'la lista al volver');
    console.log('test successful');
})();
"""
        for tamano in ('1440x900', '1100x800'):
            with self.subTest(tamano=tamano):
                self.browser_size = tamano
                self.browser_js('/odoo/action-sale.action_quotations_with_onboarding', cuerpo,
                                login='admin')


@tagged('post_install', '-at_install')
class TestSinOdooBot(TransactionCase):

    def test_el_contacto_del_sistema_no_se_llama_odoobot(self):
        sistema = self.env.ref('base.partner_root')
        self.assertEqual(sistema.name, 'Sistema')
        self.assertFalse(sistema.image_1920, 'sin el dibujo de fábrica')

    def test_un_nombre_puesto_a_mano_no_se_pisa(self):
        sistema = self.env.ref('base.partner_root')
        sistema.name = 'Avisos de la tienda'
        self.env['res.partner']._dcasa_sin_odoobot()
        self.assertEqual(sistema.name, 'Avisos de la tienda')
        sistema.name = 'OdooBot'
        self.env['res.partner']._dcasa_sin_odoobot()
        self.assertEqual(sistema.name, 'Sistema')

    def test_los_textos_de_conversaciones_no_nombran_a_odoo(self):
        for ruta in ('dcasa_conversaciones/static/src/xml/ficha.xml',
                     'dcasa_conversaciones/static/src/xml/cotizacion.xml',
                     'dcasa_conversaciones/static/src/xml/adjuntar.xml'):
            visible = re.sub(r'<!--.*?-->', '', leer(ruta), flags=re.S)
            self.assertNotRegex(visible, r'>[^<]*Odoo[^<]*<', ruta)
