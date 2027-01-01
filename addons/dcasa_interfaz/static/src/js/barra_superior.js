/**
 * La barra superior de MidaPTY (azul marino, 56 px): el logo, el buscador global, «+ Crear» y la campana de alertas.
 * A la derecha queda lo de siempre de Odoo (actividades, empresa, menú de la persona).
 *
 *  · Buscador: un campo que abre la paleta de Odoo ya en la búsqueda de pantallas («/»). Ctrl+K (⌘+K) la abre desde
 *    cualquier pantalla: es el atajo de Odoo y no se toca. Desde el 2027-01-01 esa misma búsqueda trae también las
 *    fichas de clientes, productos y pedidos (js/buscar_en_todo.js).
 *  · «+ Crear»: Nuevo pedido, Nuevo producto, Nuevo cliente; solo los que la persona puede crear (permiso del modelo).
 *  · Campana: cuántas cosas esperan a alguien (abonos por vencer, apartados, contra entrega por confirmar, preguntas sin
 *    respuesta, descuentos por autorizar, opiniones por aprobar). Solo lectura: lo cuenta el servidor
 *    (`/dcasa/alertas`, models/alertas.py) con los mismos permisos de cada menú; tocar una alerta abre esa pantalla.
 *
 * Se mete en la barra de Odoo con `t-inherit` de `web.NavBar` (xml/barra_superior.xml): después de los migas de pan, antes de
 * las secciones. Si algo de aquí falla, la barra de Odoo sigue funcionando sola.
 *
 * Lo que usa de Odoo (contrato): `NavBar.components`, plantilla `web.NavBar`, servicios `menu`, `action`, `command`,
 * `user.checkAccessRight`, `rpc`, componentes `Dropdown`/`DropdownItem`.
 */
import { Component, onMounted, onWillUnmount, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";
import { user } from "@web/core/user";
import { NavBar } from "@web/webclient/navbar/navbar";
import { iconoEnLinea } from "./iconos_panel";
import { logoParaBarraOscura, MONOGRAMA_NEGATIVO_DE_FABRICA, nombreDelPanel, tieneLogoPropio } from "./marca";

// Cada cuánto se vuelve a contar lo pendiente (la campana también se actualiza al abrirla).
const CADA = 5 * 60 * 1000;

// Lo que se puede crear desde «+ Crear»: modelo, texto y qué abre (la vista de formulario vacía).
export const CREAR = [
    { clave: "pedido", texto: "Nuevo pedido", icono: "shopping-bag", modelo: "sale.order" },
    { clave: "producto", texto: "Nuevo producto", icono: "tag", modelo: "product.template" },
    { clave: "cliente", texto: "Nuevo cliente", icono: "users", modelo: "res.partner" },
];

export class DcasaBarraSuperior extends Component {
    static template = "dcasa_interfaz.BarraSuperior";
    static components = { Dropdown, DropdownItem };
    static props = {};

    setup() {
        this.menu = useService("menu");
        this.action = useService("action");
        this.command = useService("command");
        this.state = useState({ crear: [], total: 0, tope: 100, alertas: [], cargada: false, fallo: false });
        onMounted(async () => {
            this.vivo = true;
            this.contar();
            this.reloj = browser.setInterval(() => this.contar(), CADA);
            const permitidos = await Promise.all(
                CREAR.map((c) => user.checkAccessRight(c.modelo, "create").catch(() => false))
            );
            if (this.vivo) {
                this.state.crear = CREAR.filter((_, i) => permitidos[i]);
            }
        });
        onWillUnmount(() => {
            this.vivo = false;
            browser.clearInterval(this.reloj);
        });
    }

    get nombre() {
        return nombreDelPanel();
    }

    get logo() {
        return logoParaBarraOscura();
    }

    get logoPropio() {
        return tieneLogoPropio();
    }

    get monograma() {
        return MONOGRAMA_NEGATIVO_DE_FABRICA;
    }

    iconoSvg(nombre) {
        return iconoEnLinea(nombre);
    }

    /** «5», o «99+» cuando el servidor dejó de contar en el tope. */
    texto(cantidad) {
        return cantidad >= this.state.tope ? `${this.state.tope - 1}+` : String(cantidad);
    }

    get total() {
        return this.state.total >= this.state.tope ? `${this.state.tope - 1}+` : String(this.state.total);
    }

    async contar() {
        try {
            const datos = await rpc("/dcasa/alertas");
            if (!this.vivo) {
                return;
            }
            this.state.alertas = datos.items || [];
            this.state.total = datos.total || 0;
            this.state.tope = (datos.items && datos.items[0]?.tope) || this.state.tope;
            this.state.cargada = true;
            this.state.fallo = false;
        } catch {
            // Sin respuesta: la campana queda como estaba y lo dice al abrirla; el panel no se cae por esto.
            if (this.vivo) {
                this.state.fallo = true;
            }
        }
    }

    alAbrirCampana(abierta) {
        if (abierta) {
            this.contar();
        }
    }

    verAlerta(alerta) {
        this.menu.selectMenu(alerta.menu_id);
    }

    crear(opcion) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: opcion.modelo,
            views: [[false, "form"]],
            target: "current",
        });
    }

    buscar() {
        // Abre ya en la búsqueda de pantallas (la «/» de Odoo): sin ella, escribir «facturas» contestaba «No se
        // encontraron comandos» y parecía que la pantalla no existía (auditoría visual del 2026-11-11).
        this.command.openMainPalette({ searchValue: "/" });
    }
}

NavBar.components = { ...NavBar.components, DcasaBarraSuperior };
