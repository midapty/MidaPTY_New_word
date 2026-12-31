/**
 * Barra lateral de MidaPTY: la navegación principal de Odoo, a la izquierda, con la organización de un panel de tienda
 * (Inicio, Pedidos, Envíos, Productos, Clientes…) y no con la lista de apps de Odoo.
 *
 * Cómo está armada (el mapa viene de `panel.js`; ver panel_shopify.md §3):
 *  · GRUPOS con ícono (Lucide), TODOS a la vista: si no caben, la lista se desliza (sin «Ver más», pedido del dueño del
 *    2026-12-19: «me genera ruido»). Abajo, fijos: Guía, Brian y Ajustes.
 *  · Acordeón en todos los niveles: abrir un grupo cierra el que estaba abierto, y abrir una sección cierra sus hermanas
 *    (pedido del dueño del 2026-12-19: «si toco otro menú, que se cierre el anterior»).
 *  · Un grupo con una sola entrada muestra sus secciones; uno con varias (Productos: catálogo, inventario, compras) muestra
 *    sus entradas y, bajo la abierta, sus secciones. Se pueden desplegar a cualquier profundidad (acordeón).
 *  · Se recoge a una franja de íconos y recuerda la preferencia. Abierta por defecto en pantallas anchas.
 *
 * Accesible: <nav> con nombre, aria-current en lo activo, aria-expanded en lo que se despliega, foco visible y enlaces
 * reales (Ctrl/⌘ + clic abre en otra pestaña). La búsqueda global vive en la barra superior (barra_superior.js).
 *
 * Lo que usa de Odoo (contrato): `WebClient.components`, la plantilla `web.WebClient`, el servicio `menu`.
 */
import { Component, onWillUnmount, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { router } from "@web/core/browser/router";
import { useBus, useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { WebClient } from "@web/webclient/webclient";
import { logoDelPanel, nombreDelPanel } from "./marca";
import { estiloDeIcono, iconoEnLinea } from "./iconos_panel";
import { armarPanel, dondeEstoy, seccionesPropias, sinLoQueTieneSuGrupo } from "./panel";

const CLAVE = "dcasa.barra_lateral.modo";
// Espera antes de recoger la barra al salir el mouse (evita que se cierre por un roce).
const ESPERA_RECOGER = 350;
const ESPERA_ABRIR = 120;
// Desde este ancho la barra nace abierta; en pantallas más angostas, como franja de íconos.
const ANCHO_ABIERTA = 1200;

function leerModo() {
    try {
        const guardado = browser.localStorage.getItem(CLAVE);
        if (guardado === "fija" || guardado === "auto") {
            return guardado;
        }
    } catch {
        // Sin almacenamiento: se decide por el ancho.
    }
    return browser.innerWidth >= ANCHO_ABIERTA ? "fija" : "auto";
}

/** El mismo menú si ya tiene acción; si no, su primer descendiente con acción (en el orden del menú). */
export function primeroConAccion(item) {
    if (!item || item.actionID || !item.childrenTree || !item.childrenTree.length) {
        return item;
    }
    for (const hijo of item.childrenTree) {
        const hallado = primeroConAccion(hijo);
        if (hallado && hallado.actionID) {
            return hallado;
        }
    }
    return item;
}

export class DcasaBarraLateral extends Component {
    static template = "dcasa_interfaz.BarraLateral";
    static props = {};

    setup() {
        this.menu = useService("menu");
        this.action = useService("action");
        this.command = useService("command");
        // Menús especiales del sitio web (propiedades, SEO, editor HTML…): se abren como ventanas.
        this.menusSitio = this.env.services.website_custom_menus || null;
        this.state = useState({
            modo: leerModo(), encima: false, abiertos: {}, version: 0, elegido: null,
            gruposAbiertos: {},
        });
        this.aplicarAncho();
        const refrescar = () => this.state.version++;
        useBus(this.env.bus, "MENUS:APP-CHANGED", refrescar);
        useBus(this.env.bus, "ACTION_MANAGER:UI-UPDATED", refrescar);
        const sistemaSitio = registry.category("website_systray");
        useBus(sistemaSitio, "CONTENT-UPDATED", refrescar);
        useBus(sistemaSitio, "EDIT-WEBSITE", refrescar);
        onWillUnmount(() => clearTimeout(this.temporizador));
    }

    /** En modo automático la barra es una franja de íconos que se abre sola al acercar el mouse. */
    get expandida() {
        return this.state.modo === "fija" || this.state.encima;
    }

    get colapsada() {
        return !this.expandida;
    }

    entrar() {
        if (this.state.modo !== "auto") {
            return;
        }
        clearTimeout(this.temporizador);
        this.temporizador = setTimeout(() => (this.state.encima = true), ESPERA_ABRIR);
    }

    salir() {
        if (this.state.modo !== "auto") {
            return;
        }
        clearTimeout(this.temporizador);
        this.temporizador = setTimeout(() => (this.state.encima = false), ESPERA_RECOGER);
    }

    recoger() {
        clearTimeout(this.temporizador);
        this.state.encima = false;
    }

    get apps() {
        this.state.version;
        return this.menu.getApps();
    }

    get appActual() {
        this.state.version;
        return this.menu.getCurrentApp();
    }

    /** El mapa del panel: `{grupos, visibles}` (ver panel.js). */
    get panel() {
        this.state.version;
        return armarPanel(this.menu);
    }

    get gruposPrincipales() {
        return this.panel.grupos.filter((g) => !g.fijo);
    }

    get gruposFijos() {
        return this.panel.grupos.filter((g) => g.fijo);
    }

    /** Dónde se está: `{grupo, entrada}`. */
    get donde() {
        this.state.version;
        return dondeEstoy(this.menu, this.panel, this.accionActual, this.state.elegido);
    }

    /** Todos los grupos van a la vista (sin «Ver más»): si no caben, la lista se desliza. */
    get gruposVisibles() {
        return this.gruposPrincipales;
    }

    // El mapa se arma de nuevo en cada pintada: se compara por clave y por id, no por objeto.
    esGrupoActual(grupo) {
        return this.donde.grupo?.clave === grupo.clave;
    }

    esEntradaActual(entrada) {
        return this.donde.entrada?.id === entrada.id;
    }

    /** Un grupo se despliega solo si lo elegiste con la flecha o si estás dentro (y tiene algo que mostrar). */
    grupoAbierto(grupo) {
        const elegido = this.state.gruposAbiertos[grupo.clave];
        return elegido === undefined ? this.esGrupoActual(grupo) : elegido;
    }

    tieneHijos(grupo) {
        return grupo.entradas.length > 1 || this.secciones(grupo.entradas[0]).length > 0;
    }

    alternarGrupo(grupo) {
        const abrir = !this.grupoAbierto(grupo);
        if (abrir) {
            this.cerrarOtrosGrupos(grupo);
        }
        this.state.gruposAbiertos[grupo.clave] = abrir;
    }

    /** Acordeón de grupos: solo uno abierto a la vez (el que se toca); los demás se recogen, también el actual. */
    cerrarOtrosGrupos(grupo) {
        for (const otro of this.panel.grupos) {
            if (otro.clave !== grupo.clave) {
                this.state.gruposAbiertos[otro.clave] = false;
            }
        }
    }

    /** Tocar un grupo abre su primera pantalla (como el menú de un panel de tienda) y lo despliega. */
    abrirGrupo(grupo, ev) {
        // Sin mouse (pantalla táctil) o con la barra recogida: tocar el grupo despliega la barra.
        if (this.state.modo === "auto" && !this.state.encima && ev && ev.pointerType === "touch") {
            ev.preventDefault();
            this.state.encima = true;
            return;
        }
        this.cerrarOtrosGrupos(grupo);
        this.state.gruposAbiertos[grupo.clave] = true;
        this.abrirEntrada(grupo.entradas[0], ev);
    }

    abrirEntrada(entrada, ev) {
        this.abrir(entrada.menu, ev);
        // Entrar a una app no elige una sección: se marca la que corresponda a su acción.
        this.state.elegido = null;
    }

    /** El ícono del grupo o de la entrada: en línea (SVG) o, si no está en el juego, una máscara con el archivo. */
    iconoSvg(icono) {
        return iconoEnLinea(icono);
    }

    estiloIcono(icono) {
        return estiloDeIcono(icono);
    }

    get accionActual() {
        this.state.version;
        // La acción abierta según la dirección (/odoo/action-552 o /odoo/ventas): es lo que el
        // usuario ve y comparte, y no depende de detalles internos del gestor de acciones.
        const actual = this.env.services.action.currentController?.action?.id;
        if (actual) {
            return actual;
        }
        const enRuta = router.current?.action;
        return typeof enRuta === "number" ? enRuta : Number(enRuta) || undefined;
    }

    esAppActual(app) {
        return this.appActual?.id === app.id;
    }

    secciones(app) {
        this.state.version;
        // Un grupo con sus secciones ya ordenadas en el mapa (Ventas): se pinta eso y no el árbol de Odoo.
        if (app.secciones) {
            return seccionesPropias(this.menu, this.panel, app);
        }
        // Lo que tiene su propio grupo en la barra no se repite aquí adentro (una pantalla, un solo lugar).
        const arbol = sinLoQueTieneSuGrupo(this.panel, this.menu.getMenuAsTree(app.id).childrenTree || []);
        if (this.menusSitio && app.xmlid === "website.menu_website_configuration") {
            // Igual que la barra de Odoo: solo los menús del sitio que aplican a la página abierta.
            return this.menusSitio.addCustomMenus(arbol).filter((s) => s.childrenTree.length || s.actionID);
        }
        return arbol;
    }

    esEspecial(item) {
        return Boolean(this.menusSitio && item.xmlid && this.menusSitio.get(item.xmlid));
    }

    esActiva(item) {
        if (!item.actionID || item.actionID !== this.accionActual || this.esEspecial(item)) {
            return false;
        }
        // Varios menús pueden compartir la acción: se marca el que el usuario eligió.
        const elegido = this.state.elegido;
        return !elegido || elegido.actionID !== item.actionID || elegido.id === item.id;
    }

    contieneActiva(seccion) {
        return (seccion.childrenTree || []).some((hijo) => this.esActiva(hijo) || this.contieneActiva(hijo));
    }

    abierto(seccion) {
        const elegido = this.state.abiertos[seccion.id];
        return elegido === undefined ? this.contieneActiva(seccion) : elegido;
    }

    alternar(seccion, hermanos = []) {
        const abrir = !this.abierto(seccion);
        if (abrir) {
            // Acordeón: al abrir un grupo se recogen sus hermanos.
            for (const otro of hermanos) {
                if (otro.id !== seccion.id) {
                    this.state.abiertos[otro.id] = false;
                }
            }
        }
        this.state.abiertos[seccion.id] = abrir;
    }

    enlace(item) {
        return item.actionID ? `/odoo/action-${item.actionID}` : "/odoo";
    }

    /** El logo de la empresa (Ajustes › Marca del panel) o el de fábrica; ver marca.js. */
    get logo() {
        return logoDelPanel();
    }

    get nombre() {
        return nombreDelPanel();
    }

    icono(app) {
        const data = app.webIconData;
        if (!data || data.startsWith("data:") || data.startsWith("/")) {
            return data;
        }
        return `data:${app.webIconDataMimetype || "image/svg+xml"};base64,${data.replace(/\s/g, "")}`;
    }

    abrir(item, ev) {
        // Ctrl/⌘ + clic o clic del medio: el navegador abre el enlace en otra pestaña.
        if (ev && (ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.button === 1)) {
            return;
        }
        ev?.preventDefault();
        // Un menú padre sin acción (p. ej. «Productos» de Ventas) no abre nada: se baja al primer hijo que sí la tiene.
        item = primeroConAccion(item);
        if (this.esEspecial(item)) {
            this.menusSitio.open(item);
        } else {
            this.state.elegido = { id: item.id, actionID: item.actionID };
            this.menu.selectMenu(item);
        }
        // En modo automático, elegir una pantalla recoge la barra.
        if (this.state.modo === "auto" && !(item.childrenTree && item.childrenTree.length) && item.actionID) {
            this.recoger();
        }
    }

    buscar() {
        // Abre ya en la búsqueda de pantallas (la «/» de Odoo): sin ella, escribir «facturas» contestaba «No se
        // encontraron comandos» y parecía que la pantalla no existía (auditoría visual del 2026-11-11).
        this.command.openMainPalette({ searchValue: "/" });
    }

    alternarBarra() {
        this.state.modo = this.state.modo === "fija" ? "auto" : "fija";
        this.state.encima = false;
        try {
            browser.localStorage.setItem(CLAVE, this.state.modo);
        } catch {
            // Sin almacenamiento (modo privado): la preferencia dura la sesión.
        }
        this.aplicarAncho();
    }

    aplicarAncho() {
        // En modo automático el contenido deja solo el espacio de la franja de íconos;
        // la barra abierta por el mouse flota encima sin mover la pantalla.
        document.body.classList.toggle("o_dcasa_barra_colapsada", this.state.modo === "auto");
    }
}

WebClient.components = { ...WebClient.components, DcasaBarraLateral };

patch(WebClient.prototype, {
    setup() {
        super.setup();
        document.body.classList.add("o_dcasa_con_barra");
    },
});
