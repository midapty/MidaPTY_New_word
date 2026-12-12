/**
 * La barra de abajo del celular (menos de 768 px): Inicio · Pedidos · Productos · Buscar · Más.
 *
 * Como en un panel de tienda en el teléfono: las tres pantallas de cada día a un toque del pulgar, la búsqueda y «Más», que
 * abre el menú completo (el cajón de menu_celular.js) con todos los grupos. Las pestañas salen del mismo mapa que la barra
 * lateral (panel.js): si la persona no ve un grupo (permisos), esa pestaña no sale. Cada una mide 44 px o más.
 *
 * Lo que usa de Odoo (contrato): `WebClient.components` y la plantilla `web.WebClient`; servicio `command`.
 */
import { WebClient } from "@web/webclient/webclient";
import { DcasaBarraLateral } from "./barra_lateral";

// Los grupos que tienen su propia pestaña, por la clave del mapa.
const PESTANAS = [
    { clave: "inicio", icono: "house" },
    { clave: "pedidos", icono: "shopping-bag" },
    { clave: "productos", icono: "tag" },
];

export class DcasaBarraInferior extends DcasaBarraLateral {
    static template = "dcasa_interfaz.BarraInferior";
    static props = {};

    get pestanas() {
        const grupos = this.panel.grupos;
        return PESTANAS.map((p) => ({ ...p, grupo: grupos.find((g) => g.clave === p.clave) }))
            .filter((p) => p.grupo)
            .map((p) => ({ ...p, nombre: p.grupo.nombre }));
    }

    elegir(pestana, ev) {
        this.abrirEntrada(pestana.grupo.entradas[0], ev);
    }

    abrirMas() {
        this.env.bus.trigger("DCASA:ABRIR_MENU");
    }
}

WebClient.components = { ...WebClient.components, DcasaBarraInferior };
