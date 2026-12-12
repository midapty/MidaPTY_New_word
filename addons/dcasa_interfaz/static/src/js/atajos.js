/**
 * Atajos de teclado en secuencia, al estilo de un panel de tienda: «G» y enseguida una letra (en menos de un segundo).
 *
 *   G I  Inicio · G P  Pedidos · G R  Productos · G C  Clientes · G E  Envíos · ?  esta lista
 *
 * Se apagan dentro de cualquier campo de texto, con Ctrl/⌘/Alt apretados y con un diálogo o el buscador abiertos.
 * Ctrl + K (el buscador) es de Odoo y sigue igual.
 *
 * Lo que usa de Odoo (contrato): servicios `menu` y `notification`, registro `services`.
 */
import { registry } from "@web/core/registry";
import { armarPanel } from "./panel";

const ESPERA = 1000;
// letra → clave del grupo (ver panel_shopify.md §3.7: las letras se confirman con la dueña).
export const SECUENCIAS = { i: "inicio", p: "pedidos", r: "productos", c: "clientes", e: "envios" };

export function esUnCampo(el) {
    if (!el || !el.tagName) {
        return false;
    }
    return /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable || Boolean(el.closest?.("[contenteditable='true']"));
}

export function hayCapaAbierta(doc = document) {
    return Boolean(doc.querySelector(".modal.show, .o_command_palette, .o_dialog"));
}

export const atajosService = {
    dependencies: ["menu", "notification"],
    start(env, { menu, notification }) {
        let esperandoLetra = false;
        let temporizador;
        const olvidar = () => {
            esperandoLetra = false;
            clearTimeout(temporizador);
        };
        const ir = (clave) => {
            const grupo = armarPanel(menu).grupos.find((g) => g.clave === clave);
            if (grupo) {
                menu.selectMenu(grupo.entradas[0].menu);
            }
        };
        const ayuda = () => {
            const filas = [["G I", "Inicio"], ["G P", "Pedidos"], ["G R", "Productos"], ["G C", "Clientes"],
                           ["G E", "Envíos"], ["Ctrl K", "Buscar en todo"]];
            notification.add(filas.map(([t, n]) => `${t}  ·  ${n}`).join("\n"), { title: "Atajos del teclado", type: "info" });
        };
        window.addEventListener("keydown", (ev) => {
            if (ev.defaultPrevented || ev.ctrlKey || ev.metaKey || ev.altKey || esUnCampo(ev.target) || hayCapaAbierta()) {
                return;
            }
            const tecla = ev.key;
            if (tecla === "?") {
                olvidar();
                ayuda();
                return;
            }
            if (esperandoLetra) {
                const clave = SECUENCIAS[String(tecla).toLowerCase()];
                olvidar();
                if (clave) {
                    ev.preventDefault();
                    ir(clave);
                }
                return;
            }
            if (String(tecla).toLowerCase() === "g") {
                esperandoLetra = true;
                temporizador = setTimeout(olvidar, ESPERA);
            }
        });
        return { ir };
    },
};

registry.category("services").add("dcasa_atajos", atajosService);
