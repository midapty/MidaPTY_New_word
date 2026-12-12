/**
 * Actividad (el panel de mensajes y notas de la derecha de los formularios): oculta por defecto.
 *
 * Odoo la pone al lado de cada formulario (cotización, factura, ficha…) y roba un buen pedazo de la pantalla para
 * mostrar «Creando un nuevo registro…» y cosas que casi nadie lee. Aquí arranca oculta y un botón «Actividad» arriba
 * la muestra u oculta. Lo que cada quien elige se recuerda en su navegador (localStorage), igual para todos los
 * formularios; si el navegador no deja guardar, simplemente vuelve a empezar oculta.
 *
 * Solo cambia dónde se pinta el panel (``mailLayout``): los mensajes, notas y seguidores siguen existiendo.
 *
 * LÍNEA DE TIEMPO (panel estilo Shopify): en una FACTURA ya guardada el panel arranca MOSTRADO, debajo del formulario,
 * porque ahí está lo que pasó con ella. Si la persona lo oculta con el botón, se respeta su elección. En un registro
 * nuevo, o en cualquier otra pantalla, sigue como siempre: oculto.
 *
 * El PEDIDO no usa este panel como línea de tiempo: la suya (pago, factura, entrega, chofer y las notas del equipo,
 * con los permisos de cada quien) la dibuja dcasa_pedidos dentro del formulario. Aquí el pedido solo sigue con su
 * botón «Actividad» para escribir notas o mensajes, y el panel, si se abre, va debajo (nunca al lado: el pedido ya usa
 * el ancho para sus dos columnas).
 */
import { reactive, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
import { FormRenderer } from "@web/views/form/form_renderer";

export const CLAVE_ACTIVIDAD = "dcasa.actividad_visible";
/** Los formularios donde el panel es la «Línea de tiempo» y arranca a la vista. */
export const CON_LINEA_DE_TIEMPO = ["account.move"];
/** Los formularios donde el panel, si se abre, va debajo y no a un lado. */
export const PANEL_ABAJO = ["sale.order", "account.move"];

function leerGuardado() {
    try {
        return browser.localStorage.getItem(CLAVE_ACTIVIDAD) === "1";
    } catch {
        return false; // sin almacenamiento (ventana privada, bloqueado): oculta
    }
}

function leerElegida() {
    try {
        return browser.localStorage.getItem(CLAVE_ACTIVIDAD) !== null;
    } catch {
        return false;
    }
}

/** El estado compartido por todos los formularios abiertos: ``visible`` (oculta por defecto). */
export const actividad = reactive({ visible: leerGuardado() });
/** ``hecha``: la persona ya eligió mostrar u ocultar el panel (la línea de tiempo deja de arrancar a la vista). */
export const eleccion = reactive({ hecha: leerElegida() });

/** ¿Se ve el panel en este registro? Lo que eligió la persona; si nunca eligió, solo la línea de tiempo de un pedido o factura guardados. */
export function actividadVisibleEn(registro, estado = actividad, elegida = eleccion) {
    if (elegida.hecha) {
        return estado.visible;
    }
    return estado.visible || Boolean(registro?.resId && CON_LINEA_DE_TIEMPO.includes(registro.resModel));
}

export function alternarActividad(visibleAhora = actividad.visible) {
    actividad.visible = !visibleAhora;
    eleccion.hecha = true;
    try {
        browser.localStorage.setItem(CLAVE_ACTIVIDAD, actividad.visible ? "1" : "0");
    } catch {
        // no se pudo recordar: vale para esta pantalla
    }
}

patch(FormRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        this.dcasaActividad = useState(actividad);
        this.dcasaEleccion = useState(eleccion);
    },
    /** El panel solo se pinta (al lado o abajo) si la persona lo pidió; el visor de adjuntos («COMBO») no se toca. */
    mailLayout() {
        const disposicion = super.mailLayout(...arguments);
        const abajo = PANEL_ABAJO.includes(this.props.record?.resModel);
        if (!actividadVisibleEn(this.props.record, this.dcasaActividad, this.dcasaEleccion) && (disposicion === "SIDE_CHATTER" || disposicion === "BOTTOM_CHATTER")) {
            return "NONE";
        }
        // Debajo del formulario del pedido y de la factura (el pedido ya usa el ancho para sus dos columnas).
        if (abajo && disposicion === "SIDE_CHATTER") {
            return "BOTTOM_CHATTER";
        }
        return disposicion;
    },
});

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);
        this.dcasaActividad = useState(actividad);
        this.dcasaEleccion = useState(eleccion);
    },
    /** «Línea de tiempo» en un pedido o factura; «Actividad» en lo demás. */
    get dcasaTextoActividad() {
        return CON_LINEA_DE_TIEMPO.includes(this.model.root?.resModel) ? "Línea de tiempo" : "Actividad";
    },
    /** ¿Se ve ahora el panel de actividad de este registro? */
    get dcasaActividadVisible() {
        return actividadVisibleEn(this.model.root, this.dcasaActividad, this.dcasaEleccion);
    },
    /** ¿Este formulario tiene panel de actividad? (el botón solo sale donde hay algo que mostrar). */
    get dcasaHayActividad() {
        return !this.env.inDialog && !!this.archInfo?.xmlDoc?.querySelector("chatter");
    },
    dcasaAlternarActividad() {
        alternarActividad(this.dcasaActividadVisible);
    },
});
