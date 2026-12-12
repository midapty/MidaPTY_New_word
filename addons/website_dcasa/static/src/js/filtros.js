/**
 * Filtros de la tienda (auditoría móvil):
 *  · Cada casilla recarga la página (lo hace Odoo). Aquí se guarda dónde estaba la persona y se la devuelve ahí al
 *    volver, para que no pierda el lugar.
 *  · Los valores que solo difieren en mayúsculas, acentos o espacios («Dorado», «DORADO », «dorado») se muestran UNA
 *    vez; al marcarla se marcan también sus gemelos, así el resultado es el mismo. No se toca ningún dato del catálogo.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

const CLAVE = "dcasa-filtros-scroll";
const limpio = (t) => (t || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]/g, "");

export class FiltrosDeLaTienda extends Interaction {
    static selector = "form.js_attributes";

    start() {
        const y = sessionStorage.getItem(CLAVE);
        if (y !== null) {
            sessionStorage.removeItem(CLAVE);
            window.scrollTo(0, parseInt(y) || 0);
        }
        this.gemelos = new Map(); // casilla visible -> casillas escondidas con el mismo nombre
        const grupos = new Map();
        for (const entrada of this.el.querySelectorAll('input[name="attribute_value"]')) {
            const fila = entrada.closest("li, .form-check, label") || entrada.parentElement;
            const clave = `${entrada.closest("[data-attribute-id], .accordion-item, li.nav-item, div")?.id || ""}|${limpio(fila.textContent)}`;
            if (!limpio(fila.textContent)) {
                continue;
            }
            if (!grupos.has(clave)) {
                grupos.set(clave, entrada);
                this.gemelos.set(entrada, []);
            } else {
                const visible = grupos.get(clave);
                this.gemelos.get(visible).push(entrada);
                if (entrada.checked) {
                    visible.checked = true;
                }
                fila.hidden = true;
                fila.classList.add("d-none");
            }
        }
        this.addListener(this.el, "change", (ev) => this.alCambiar(ev), { capture: true });
    }

    alCambiar(ev) {
        const entrada = ev.target;
        sessionStorage.setItem(CLAVE, String(Math.round(window.scrollY)));
        const gemelos = this.gemelos.get(entrada);
        if (gemelos) {
            for (const g of gemelos) {
                g.checked = entrada.checked;
            }
        }
    }
}

registry.category("public.interactions").add("website_dcasa.filtros", FiltrosDeLaTienda);
