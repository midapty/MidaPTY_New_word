"""Una pantalla, un solo lugar en la barra lateral: lo que el mapa del panel sacó a un grupo propio no se repite en la
sección de donde salió. Pedido del dueño (2026-12-31): «toco Precios en combo en Productos y me lleva a Descuentos»."""
from pathlib import Path

from odoo.tests import HttpCase, tagged

CODIGO = """(async () => {
    const esperar = async (fn, que) => {
        for (let i = 0; i < 150; i++) {
            const r = fn();
            if (r) { return r; }
            await new Promise((ok) => setTimeout(ok, 100));
        }
        throw new Error('No apareció: ' + que);
    };
    await esperar(() => document.querySelector('nav.o_dcasa_barra'), 'la barra');
    if (document.body.classList.contains('o_dcasa_barra_colapsada')) {
        document.querySelector('.o_dcasa_barra_colapsar').click();
        await esperar(() => !document.body.classList.contains('o_dcasa_barra_colapsada'), 'la barra abierta');
    }
    const grupo = (clave) => esperar(() => document.querySelector(`.o_dcasa_barra_item[data-grupo="${clave}"]`),
                                     'el grupo ' + clave);
    const abrirConLaFlecha = async (li) => {
        const flecha = await esperar(() => li.querySelector('.o_dcasa_barra_flecha'), 'la flecha del grupo');
        if (flecha.getAttribute('aria-expanded') !== 'true') { flecha.click(); }
        await esperar(() => li.querySelector('.o_dcasa_barra_secciones'), 'lo de adentro del grupo');
    };
    // Por xmlid y no por nombre: el nombre de un menú de Odoo cambia con el idioma de la base.
    const menusDe = (li) => [...li.querySelectorAll('[data-menu-xmlid]')].map((el) => el.dataset.menuXmlid);
    const COMBO = 'dcasa_catalogo.menu_precios_combo';
    const AUTORIZAR = 'dcasa_base.menu_dcasa_descuentos_por_autorizar';

    // 1. Productos: se abre y se despliega todo lo que tenga adentro. «Precios en combo» ya no está ahí.
    const productos = await grupo('productos');
    productos.querySelector('.o_dcasa_barra_app').click();
    await esperar(() => productos.classList.contains('o_activa'), 'Productos activo');
    await abrirConLaFlecha(productos);
    for (const boton of productos.querySelectorAll('.o_dcasa_barra_grupo_btn[aria-expanded="false"]')) {
        boton.click();
    }
    await new Promise((ok) => setTimeout(ok, 300));
    if (menusDe(productos).includes(COMBO)) {
        throw new Error('«Precios en combo» sigue repetido dentro de Productos: ' + menusDe(productos).join(' | '));
    }
    if (!menusDe(productos).includes('sale.menu_products')) {
        throw new Error('Productos perdió sus pantallas: ' + menusDe(productos).join(' | '));
    }

    // 2. Pedidos ya no repite «Productos» ni «Descuentos por autorizar» (tienen su grupo), y conserva lo demás.
    const pedidos = await grupo('pedidos');
    pedidos.querySelector('.o_dcasa_barra_app').click();
    await esperar(() => pedidos.classList.contains('o_activa'), 'Pedidos activo');
    await abrirConLaFlecha(pedidos);
    // Acordeón: abrir una sección recoge a sus hermanas, así que se anota lo visto en cada paso.
    const dePedidos = new Set(menusDe(pedidos));
    for (const boton of pedidos.querySelectorAll('.o_dcasa_barra_grupo_btn[aria-expanded="false"]')) {
        boton.click();
        await new Promise((ok) => setTimeout(ok, 150));
        menusDe(pedidos).forEach((x) => dePedidos.add(x));
    }
    for (const repetido of [AUTORIZAR, COMBO, 'sale.product_menu_catalog']) {
        if (dePedidos.has(repetido)) { throw new Error('Pedidos repite lo que tiene su grupo: ' + repetido); }
    }
    if (!dePedidos.has('dcasa_base.menu_dcasa_hoy') || !dePedidos.has('sale.menu_sale_quotations')) {
        throw new Error('Pedidos perdió sus secciones: ' + [...dePedidos].join(' | '));
    }

    // 3. En Descuentos está, una sola vez, y al tocarla la barra se queda en Descuentos.
    const descuentos = await grupo('descuentos');
    await abrirConLaFlecha(descuentos);
    const enlaces = [...document.querySelectorAll(`nav.o_dcasa_barra [data-menu-xmlid="${COMBO}"]`)];
    if (enlaces.length !== 1) { throw new Error('«Precios en combo» debe salir una sola vez; sale ' + enlaces.length); }
    if (!descuentos.contains(enlaces[0])) { throw new Error('«Precios en combo» no está en Descuentos'); }
    enlaces[0].click();
    await esperar(() => descuentos.classList.contains('o_activa')
        && descuentos.querySelector('a.o_dcasa_barra_entrada.o_activa')?.dataset.menuXmlid === COMBO,
        'Descuentos activo con «Precios en combo» marcado');
    if (document.querySelectorAll('.o_dcasa_barra_lista > .o_dcasa_barra_item.o_activa').length !== 1) {
        throw new Error('debe quedar un solo grupo activo');
    }
    console.log('test successful');
})().catch((e) => console.error(e.message || String(e)));"""


@tagged('post_install', '-at_install')
class TestUnaPantallaUnLugar(HttpCase):
    browser_size = '1440x900'

    def test_precios_en_combo_sale_una_vez_y_no_cambia_de_grupo(self):
        self.browser_js('/odoo', CODIGO, login='admin', timeout=120)

    def test_la_regla_vive_en_el_mapa_y_la_usa_la_barra(self):
        raiz = Path(__file__).resolve().parents[1] / 'static/src/js'
        self.assertIn('export function sinLoQueTieneSuGrupo(panel, nodos)', (raiz / 'panel.js').read_text('utf-8'))
        self.assertIn('sinLoQueTieneSuGrupo(this.panel, this.menu.getMenuAsTree(app.id)',
                      (raiz / 'barra_lateral.js').read_text('utf-8'))
