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
 * botón «Actividad» para escribir notas o mensajes.
 *
 * DÓNDE SALE (pedido del dueño, 2026-12-31): en la computadora (desde 1280 px) el panel sale SIEMPRE AL LADO DERECHO,
 * en todos los formularios, también en el pedido y la factura (antes iban debajo y había que bajar hasta el final para
 * verlo). La raya que lo separa se arrastra (js/corredizo.js). En pantallas más angostas no cabe al lado: va debajo.
 */
import { reactive, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
import { FormRenderer } from "@web/views/form/form_renderer";

export const CLAVE_ACTIVIDAD = "dcasa.actividad_visible";
/** Los formularios donde el panel es la «Línea de tiempo» y arranca a la vista. */
export const CON_LINEA_DE_TIEMPO = ["account.move"];
/** Los formularios donde el panel, si se abre, va debajo y no a un lado: ninguno desde el 2026-12-31. */
export const PANEL_ABAJO = [];
/** Desde este ancho de ventana (px) el panel cabe al lado del formulario. */
export const ANCHO_PANEL_AL_LADO = 1280;

/** ¿Dónde va el panel? Con el visor de adjuntos («COMBO») o sin panel no se toca; si no, al lado si cabe. */
export function disposicionDelPanel(disposicion, anchoVentana, abajo = false) {
    if (disposicion !== "SIDE_CHATTER" && disposicion !== "BOTTOM_CHATTER") {
        return disposicion;
    }
    return !abajo && anchoVentana >= ANCHO_PANEL_AL_LADO ? "SIDE_CHATTER" : "BOTTOM_CHATTER";
}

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
        // Al lado derecho si la ventana da para eso (Odoo solo lo hacía desde 1534 px); si no, debajo.
        return disposicionDelPanel(disposicion, browser.innerWidth, abajo);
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
