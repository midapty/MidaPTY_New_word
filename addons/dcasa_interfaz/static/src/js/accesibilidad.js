/**
 * Nombres accesibles del panel (auditoría 2026-12-12, regla de axe «label» / «button-name» / «role-img-alt»).
 *
 * Odoo pinta, sin texto para un lector de pantalla:
 *  · la casilla de cada fila de una lista (y la de «elegir todas»): `#checkbox-comp-N` sin etiqueta;
 *  · el botón de las columnas opcionales (solo un ícono);
 *  · los botones de cambiar de vista (lista, tarjetas…) y de página (anterior, siguiente) del panel de control;
 *  · las tarjetas con `role="img"` sin `aria-label`.
 * Aquí se les pone su nombre en español, sin tocar lo que ya traiga un nombre. No cambia nada de lo que se ve.
 */
import { registry } from "@web/core/registry";

const VISTAS = [
    ["o_list", "Lista"], ["o_kanban", "Tarjetas"], ["o_form", "Formulario"], ["o_pivot", "Tabla dinámica"],
    ["o_graph", "Gráfica"], ["o_calendar", "Calendario"], ["o_gantt", "Cronograma"], ["o_map", "Mapa"],
    ["o_activity", "Actividades"], ["o_hierarchy", "Jerarquía"],
];

const sinNombre = (el) =>
    !el.hasAttribute("aria-label") && !el.hasAttribute("aria-labelledby") && !el.hasAttribute("title")
    && !(el.textContent || "").trim() && !el.closest("label");

/** El nombre de un botón de cambiar de vista, según el ícono (`o_list`, `o_kanban`…) que lleve. */
export function nombreDeVista(boton) {
    const clases = boton.className + " " + [...boton.querySelectorAll("[class]")].map((e) => e.className).join(" ");
    for (const [clase, nombre] of VISTAS) {
        if (new RegExp(`(^|[\\s_-])${clase}(\\s|$)`).test(clases) || clases.includes(`${clase}_view`)
            || clases.includes(`oi-view-${clase.slice(2)}`) || clases.includes(`fa-${clase.slice(2)}`)) {
            return nombre;
        }
    }
    return "Cambiar vista";
}

/** Pone el nombre que falta dentro de `raiz` (un elemento o el documento). Devuelve cuántos nombres puso. */
export function nombrarControles(raiz = document) {
    let puestos = 0;
    const poner = (el, nombre) => {
        el.setAttribute("aria-label", nombre);
        puestos++;
    };
    for (const caja of raiz.querySelectorAll('.o_list_renderer input[type="checkbox"]')) {
        if (!sinNombre(caja)) {
            continue;
        }
        const celda = caja.closest("th, td");
        const alEncabezado = celda && celda.tagName === "TH";
        if (celda && celda.classList.contains("o_list_record_selector")) {
            poner(caja, alEncabezado ? "Elegir todas las filas" : "Elegir esta fila");
        }
    }
    for (const boton of raiz.querySelectorAll(".o_optional_columns_dropdown button, .o_optional_columns_dropdown_toggle")) {
        const destino = boton.closest("button") || boton;
        if (sinNombre(destino)) {
            poner(destino, "Elegir las columnas que se ven");
        }
    }
    for (const boton of raiz.querySelectorAll(".o_cp_switch_buttons button, .o_cp_switch_buttons .o_switch_view")) {
        if (sinNombre(boton)) {
            poner(boton, boton.matches(".dropdown-toggle") ? "Cambiar vista" : nombreDeVista(boton));
        }
    }
    for (const boton of raiz.querySelectorAll(".o_control_panel_navigation button, .o_pager button")) {
        if (!sinNombre(boton)) {
            continue;
        }
        const clase = boton.className;
        if (clase.includes("o_pager_previous")) {
            poner(boton, "Anterior");
        } else if (clase.includes("o_pager_next")) {
            poner(boton, "Siguiente");
        } else if (clase.includes("o_cp_switch") || boton.closest(".o_cp_switch_buttons")) {
            poner(boton, "Cambiar vista");
        } else if (boton.querySelector(".fa, .oi")) {
            poner(boton, "Opciones");
        }
    }
    // Nombres que Odoo arma en inglés: «Lista View», «Previous», «Next».
    for (const boton of raiz.querySelectorAll('.o_cp_switch_buttons [aria-label$=" View"]')) {
        poner(boton, "Vista " + boton.getAttribute("aria-label").slice(0, -" View".length).toLowerCase());
    }
    for (const [ingles, espanol] of [["Previous", "Anterior"], ["Next", "Siguiente"]]) {
        for (const boton of raiz.querySelectorAll(`.o_pager button[aria-label="${ingles}"]`)) {
            poner(boton, espanol);
        }
    }
    for (const tarjeta of raiz.querySelectorAll('[role="img"]:not([aria-label]):not([aria-labelledby])')) {
        const texto = (tarjeta.textContent || "").replace(/\s+/g, " ").trim().slice(0, 120);
        if (texto) {
            poner(tarjeta, texto);
        } else {
            tarjeta.setAttribute("aria-hidden", "true");
            puestos++;
        }
    }
    return puestos;
}

export const dcasaAccesibilidad = {
    start() {
        let esperando = false;
        const pasada = () => {
            esperando = false;
            nombrarControles(document.body);
        };
        // Una pasada por cuadro como máximo: las listas se vuelven a pintar muchas veces seguidas.
        new MutationObserver(() => {
            if (!esperando) {
                esperando = true;
                requestAnimationFrame(pasada);
            }
        }).observe(document.body, { childList: true, subtree: true });
        pasada();
    },
};

registry.category("services").add("dcasa_accesibilidad", dcasaAccesibilidad);
