/**
 * «¿Qué quiero hacer?»: una tarjeta por situación del día (vender, cobrar, entregar, devolver, mercancía, revisar).
 *
 * Las tarjetas vienen de dcasa.centro.obtener (ya filtradas por lo que cada persona puede abrir). Tocar la tarjeta abre la
 * pantalla; «Cómo se hace» abre la Guía en la tarea con el paso a paso. También se puede escribir lo que se quiere
 * para filtrar las tarjetas (sin tildes ni mayúsculas).
 */
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { DcasaInicio } from "@dcasa_interfaz/js/inicio";

const MENU_CENTRO = "dcasa_sencillez.menu_que_quiero_hacer";
const ACCION_CENTRO = "dcasa_sencillez.accion_centro";

function normalizar(texto) {
    return (texto || "")
        .normalize("NFD")
        .replace(/[̀-ͯ]/g, "")
        .toLowerCase();
}

export class DcasaCentro extends Component {
    static template = "dcasa_sencillez.Centro";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.menu = useService("menu");
        this.notification = useService("notification");
        this.state = useState({ cargando: true, datos: null, consulta: "" });
        onWillStart(async () => {
            this.state.datos = await this.orm.call("dcasa.centro", "obtener", []);
            this.state.cargando = false;
        });
    }

    /** Los grupos con solo las tarjetas que se parecen a lo escrito (o todas, si no se escribió nada). */
    get grupos() {
        const datos = this.state.datos;
        if (!datos) {
            return [];
        }
        const palabras = normalizar(this.state.consulta).split(/\s+/).filter(Boolean);
        if (!palabras.length) {
            return datos.grupos;
        }
        return datos.grupos
            .map((grupo) => ({
                ...grupo,
                tarjetas: grupo.tarjetas.filter((t) => {
                    const texto = normalizar(`${t.titulo} ${t.detalle} ${grupo.titulo}`);
                    return palabras.every((p) => texto.includes(p));
                }),
            }))
            .filter((grupo) => grupo.tarjetas.length);
    }

    onBuscar(ev) {
        this.state.consulta = ev.target.value;
    }

    /** Abre la pantalla de la tarjeta, por su menú (así la barra dice dónde estás). */
    abrir(tarjeta) {
        const destino = tarjeta.destino;
        const elMenu = destino && destino.menu_id ? this.menu.getMenu(destino.menu_id) : null;
        if (!elMenu || !elMenu.actionID) {
            this.notification.add("Esa pantalla no está disponible ahora.", { type: "warning" });
            return;
        }
        this.action.doAction(elMenu.actionID, {
            clearBreadcrumbs: true,
            additionalContext: destino.contexto || {},
            onActionReady: () => this.menu.setCurrentMenu(elMenu),
        });
    }

    /** «Cómo se hace»: la Guía, con la tarea abierta. */
    verGuia(tarjeta) {
        this.action.doAction("dcasa_guia.accion_guia", {
            clearBreadcrumbs: true,
            additionalContext: { dcasa_guia_tarea: tarjeta.guia },
        });
    }
}

registry.category("actions").add("dcasa_sencillez.centro", DcasaCentro);

// El Inicio: el botón «¿Qué quiero hacer?» (la Guía queda como «Guía paso a paso»).
patch(DcasaInicio.prototype, {
    quieroHacer() {
        const elMenu = this.menu.getAll().find((m) => m.xmlid === MENU_CENTRO);
        if (elMenu) {
            this.menu.selectMenu(elMenu);
        } else {
            this.action.doAction(ACCION_CENTRO, { clearBreadcrumbs: true });
        }
    },
});
