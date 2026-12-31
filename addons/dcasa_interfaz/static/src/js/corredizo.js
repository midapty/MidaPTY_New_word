/**
 * Paneles corredizos: la raya que separa un panel lateral del resto se arrastra para hacerlo más ancho o más angosto
 * (pedido del dueño, 2026-12-31: «la línea que separa conversaciones de una conversación es corrediza; la actividad y
 * la tarjeta del cliente también deberían serlo»).
 *
 * Un panel corredizo es un elemento que ya existe (no se le agrega nada por dentro: Owl no se entera): la hoja de
 * estilos le dibuja la raya en su borde izquierdo (``::before``, scss/zzz_corredizo.scss) y aquí se escucha el puntero sobre
 * esa franja. El ancho elegido va a una variable CSS en ``<html>`` y se recuerda en el navegador de cada persona.
 * Con el teclado no se arrastra: el panel se abre y se cierra con su botón de siempre y nace con un ancho cómodo.
 */
import { browser } from "@web/core/browser/browser";

export const FRANJA = 12; // px del borde izquierdo que cuentan como «la raya»

/** Los paneles: su selector, la variable CSS de su ancho, la clave con que se recuerda y sus límites (px). */
export const PANELES = [
    { selector: ".o-mail-Form-chatter.o-aside", variable: "--dc-actividad-ancho", clave: "dcasa.actividad_ancho", minimo: 320, maximo: 760 },
    { selector: ".o_dcj.o_dcj_ficha_abierta .o_dcj_ficha", variable: "--dcj-col-ficha", clave: "dcasa.ficha_ancho", minimo: 280, maximo: 640 },
];

/** El ancho dentro de los límites del panel y sin dejar al resto de la pantalla con menos de 360 px. */
export function anchoPermitido(ancho, panel, anchoVentana) {
    const tope = Math.max(panel.minimo, Math.min(panel.maximo, anchoVentana - 360));
    return Math.round(Math.max(panel.minimo, Math.min(tope, ancho)));
}

function leer(clave) {
    try {
        return Number(browser.localStorage.getItem(clave)) || 0;
    } catch {
        return 0; // sin almacenamiento: el ancho de fábrica
    }
}

function guardar(clave, ancho) {
    try {
        browser.localStorage.setItem(clave, String(ancho));
    } catch {
        // no se pudo recordar: vale para esta visita
    }
}

function aplicar(panel, ancho) {
    document.documentElement.style.setProperty(panel.variable, `${ancho}px`);
}

/** El panel cuya raya está bajo el puntero, o nada. */
function panelBajoElPuntero(ev) {
    if (!(ev.target instanceof Element)) {
        return null;
    }
    for (const panel of PANELES) {
        const el = ev.target.closest(panel.selector);
        if (el) {
            const caja = el.getBoundingClientRect();
            if (ev.clientX - caja.left <= FRANJA && ev.clientX >= caja.left - 2) {
                return { panel, el };
            }
        }
    }
    return null;
}

export function iniciarCorredizos() {
    for (const panel of PANELES) {
        const guardado = leer(panel.clave);
        if (guardado) {
            aplicar(panel, anchoPermitido(guardado, panel, browser.innerWidth));
        }
    }
    document.addEventListener("pointerdown", (ev) => {
        if (ev.button !== 0) {
            return;
        }
        const hallado = panelBajoElPuntero(ev);
        if (!hallado) {
            return;
        }
        ev.preventDefault();
        const { panel, el } = hallado;
        const derecha = el.getBoundingClientRect().right;
        let ancho = el.getBoundingClientRect().width;
        document.body.classList.add("o_dcasa_arrastrando_panel");
        el.classList.add("o_dcasa_arrastrando");
        const mover = (e) => {
            ancho = anchoPermitido(derecha - e.clientX, panel, browser.innerWidth);
            aplicar(panel, ancho);
        };
        const soltar = () => {
            document.removeEventListener("pointermove", mover);
            document.removeEventListener("pointerup", soltar);
            document.removeEventListener("pointercancel", soltar);
            document.body.classList.remove("o_dcasa_arrastrando_panel");
            el.classList.remove("o_dcasa_arrastrando");
            guardar(panel.clave, ancho);
        };
        document.addEventListener("pointermove", mover);
        document.addEventListener("pointerup", soltar);
        document.addEventListener("pointercancel", soltar);
    }, true);
}

iniciarCorredizos();
