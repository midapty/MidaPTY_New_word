/**
 * El tablero de entrada de una sección del panel (Ventas; después Envíos, Productos…). Tres partes, siempre en el mismo
 * orden: arriba las cifras de hoy, en medio «Espera por ti» (solo lo que tiene algo pendiente) y abajo un botón grande
 * por cada herramienta de la sección. Todo llega del servidor ya filtrado por permisos (`dcasa.tablero.seccion`);
 * qué lleva cada sección se define en `data/tableros.json`, no aquí.
 *
 * Cada botón abre un menú de Odoo con `menu.selectMenu`: la barra lateral marca sola dónde se está.
 */
import { Component, onWillStart, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatoTienda, useCifrasQueSuben } from "./cifras_que_suben";

export class DcasaTableroSeccion extends Component {
    static template = "dcasa_interfaz.TableroSeccion";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.menu = useService("menu");
        this.raiz = useRef("raiz");
        this.seccion = this.props.action?.context?.dcasa_seccion || "ventas";
        this.state = useState({ datos: null, error: false });
        useCifrasQueSuben({ raiz: this.raiz, dinero: (valor) => this.dinero(valor) });
        onWillStart(() => this.cargar());
    }

    async cargar() {
        this.state.error = false;
        try {
            this.state.datos = await this.orm.call("dcasa.tablero.seccion", "datos", [this.seccion]);
            this.state.error = !this.state.datos;
        } catch {
            // Sin cifras, la persona igual necesita saber qué pasó y poder reintentar; el menú sigue funcionando.
            this.state.error = true;
        }
    }

    dinero(valor) {
        const { simbolo, antes } = this.state.datos.moneda;
        const numero = formatoTienda({ minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(valor || 0);
        return antes ? `${simbolo}\u00a0${numero}` : `${numero}\u00a0${simbolo}`;
    }

    texto(cifra) {
        return cifra.formato === "moneda" ? this.dinero(cifra.valor) : formatoTienda().format(cifra.valor || 0);
    }

    /** Lo que de verdad espera: con al menos uno. */
    get pendientes() {
        return this.state.datos.espera.filter((e) => e.cuenta > 0);
    }

    /** Las mismas listas cuando no tienen nada: quedan a mano, en chico, para poder abrirlas igual. */
    get alDia() {
        return this.state.datos.espera.filter((e) => !e.cuenta);
    }

    cuenta(valor) {
        return formatoTienda().format(valor);
    }

    abrir(menuId) {
        if (menuId) {
            this.menu.selectMenu(menuId);
        }
    }
}

registry.category("actions").add("dcasa_tablero_seccion", DcasaTableroSeccion);
