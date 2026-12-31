/**
 * El mapa del panel en el navegador: qué grupos (Pedidos, Productos…) y qué entradas lleva cada uno, ya en la forma
 * que pintan la barra lateral, el cajón del celular, la barra de abajo y los atajos.
 *
 * Entrada: `session.dcasa_panel` (lo manda el servidor ya filtrado por permisos; contrato en panel_shopify.md §6):
 *   {visibles_arriba, grupos: [{clave, nombre, icono, apps: [{id, xmlid, nombre, icono}]}], fijos: [{id, xmlid, nombre, icono}]}
 * Sin él (servidor viejo, o falló), cae a una lista plana con las
 * apps de Odoo: la barra nunca queda vacía.
 *
 * Lo que usa de Odoo (contrato, ver docs/MARCA_DEL_PANEL.md): servicio `menu` (getApps, getAll, getMenu, getMenuAsTree).
 */
import { session } from "@web/session";

const MENU_DEL_INICIO = "dcasa_interfaz.menu_dcasa_inicio";
const POR_DEFECTO = 7;

function resolver(menu, entrada) {
    const hallado = entrada.id ? menu.getMenu(entrada.id) : menu.getAll().find((m) => m.xmlid === entrada.xmlid);
    if (!hallado || !hallado.id || hallado.id === "root") {
        return null;
    }
    return {
        id: hallado.id,
        xmlid: hallado.xmlid || entrada.xmlid || "",
        nombre: entrada.nombre || hallado.name,
        icono: entrada.icono || "",
        menu: hallado,
    };
}

function desdeContrato(menu, info) {
    const grupos = [];
    for (const g of info.grupos || []) {
        const entradas = (g.apps || []).map((e) => resolver(menu, e)).filter(Boolean);
        if (entradas.length) {
            grupos.push({ clave: g.clave, nombre: g.nombre, icono: g.icono || entradas[0].icono, entradas, fijo: false });
        }
    }
    // Los fijos de abajo (Guía, Brian, Ajustes) son grupos de una sola entrada.
    for (const f of info.fijos || []) {
        const entrada = resolver(menu, f);
        if (entrada) {
            grupos.push({ clave: entrada.xmlid || String(entrada.id), nombre: entrada.nombre, icono: entrada.icono,
                          entradas: [entrada], fijo: true });
        }
    }
    return { grupos, visibles: info.visibles_arriba || POR_DEFECTO };
}

/** Sin mapa: una entrada por cada app de Odoo, con su ícono de siempre. */
function planoDeApps(menu) {
    const grupos = menu.getApps().map((app) => ({
        clave: app.xmlid || String(app.id),
        nombre: app.name,
        icono: "",
        imagen: app.webIconData || "",
        entradas: [{ id: app.id, xmlid: app.xmlid || "", nombre: app.name, icono: "", menu: app }],
        fijo: false,
    }));
    return { grupos, visibles: grupos.length };
}

/** `{grupos, visibles}`: los grupos en orden (los fijos de abajo al final, con `fijo: true`) y cuántos van arriba. */
export function armarPanel(menu, info = session.dcasa_panel) {
    for (const candidato of [info]) {
        if (candidato && Array.isArray(candidato.grupos)) {
            const panel = desdeContrato(menu, candidato);
            if (panel.grupos.some((g) => !g.fijo)) {
                return panel;
            }
        }
    }
    return planoDeApps(menu);
}

/**
 * Una pantalla, un solo lugar: lo que el mapa sacó a un grupo propio («Precios en combo» en Descuentos, «Productos»
 * fuera de Pedidos, «Carrusel de la portada» en Contenido…) ya no se repite dentro de la sección de donde salió. Antes
 * salía en los dos lados y, al tocarlo en el de origen, la barra saltaba al otro grupo (pedido del dueño, 2026-12-31:
 * «toco Precios en combo en Productos y me lleva a Descuentos»). Una sección que se queda sin nada adentro tampoco sale.
 * Devuelve copias: el árbol del servicio `menu` no se toca.
 */
export function sinLoQueTieneSuGrupo(panel, nodos) {
    const conGrupo = new Set();
    for (const grupo of panel?.grupos || []) {
        for (const entrada of grupo.entradas) {
            conGrupo.add(entrada.id);
        }
    }
    const limpiar = (lista) => {
        const quedan = [];
        for (const nodo of lista || []) {
            if (conGrupo.has(nodo.id)) {
                continue;
            }
            const hijos = nodo.childrenTree || [];
            if (!hijos.length) {
                quedan.push(nodo);
                continue;
            }
            const hijosQueQuedan = limpiar(hijos);
            if (hijosQueQuedan.length || nodo.actionID) {
                quedan.push(hijosQueQuedan.length === hijos.length ? nodo : { ...nodo, childrenTree: hijosQueQuedan });
            }
        }
        return quedan;
    };
    return conGrupo.size ? limpiar(nodos) : nodos || [];
}

export function esElInicio(entrada) {
    return entrada?.xmlid === MENU_DEL_INICIO;
}

/** ¿Algún menú de este árbol abre esa acción? */
export function contieneAccion(menu, nodo, accionId) {
    if (!accionId) {
        return false;
    }
    const arbol = menu.getMenuAsTree(nodo.id);
    return arbol.actionID === accionId || (arbol.childrenTree || []).some((h) => contieneAccion(menu, h, accionId));
}

function tamano(menu, nodo) {
    const arbol = menu.getMenuAsTree(nodo.id);
    return 1 + (arbol.childrenTree || []).reduce((suma, hijo) => suma + tamano(menu, hijo), 0);
}

function masEspecifico(menu, candidatos) {
    // El menú de adentro gana a la app que lo contiene (Productos, que cuelga de Ventas, gana a Pedidos). A igual
    // tamaño, el orden del mapa; los fijos (Guía, Ajustes) solo si nadie más lo contiene.
    return [...candidatos].sort((a, b) => (a.grupo.fijo - b.grupo.fijo)
        || (tamano(menu, a.entrada.menu) - tamano(menu, b.entrada.menu)))[0];
}

/** Dónde se está: `{grupo, entrada}` según lo que se eligió o la acción abierta; si no hay, según la app abierta. */
export function dondeEstoy(menu, panel, accionId, elegido) {
    const candidatos = [];
    for (const grupo of panel.grupos) {
        for (const entrada of grupo.entradas) {
            candidatos.push({ grupo, entrada });
        }
    }
    const buscar = (filtro) => {
        const hallados = candidatos.filter(filtro);
        return hallados.length ? masEspecifico(menu, hallados) : null;
    };
    // Lo que la persona eligió en la barra manda (varios menús pueden compartir una acción).
    const guardado = elegido && buscar((c) => contieneMenu(menu, c.entrada.menu, elegido.id));
    if (guardado) {
        return guardado;
    }
    const porAccion = buscar((c) => contieneAccion(menu, c.entrada.menu, accionId));
    if (porAccion) {
        return porAccion;
    }
    const app = menu.getCurrentApp();
    return (app && candidatos.find((c) => c.entrada.id === app.id)) || { grupo: null, entrada: null };
}

function contieneMenu(menu, nodo, id) {
    if (nodo.id === id) {
        return true;
    }
    return (menu.getMenuAsTree(nodo.id).childrenTree || []).some((h) => contieneMenu(menu, h, id));
}
