/**
 * «Asignar entregas»: sin el aviso «¿Salir del sitio?» del navegador.
 *
 * La pantalla es un asistente: lo único que hay en ella es la sugerencia de reparto y las marcas que se cambian antes de
 * «Asignar todo». Nada de lo que se escribe vale la pena guardar, así que Odoo no tiene que intentar guardarlo al salir
 * ni frenar al cerrar la pestaña. Nada se asigna hasta pulsar el botón.
 */
import { registry } from "@web/core/registry";
import { formView } from "@web/views/form/form_view";
import { FormController } from "@web/views/form/form_controller";

export class AsignarFormController extends FormController {
    beforeVisibilityChange() {
        // No guardar al cambiar de pestaña del navegador.
    }

    async beforeLeave() {
        // No guardar al salir de la pantalla.
    }

    async beforeUnload() {
        // Sin aviso del navegador al cerrar o recargar.
    }
}

registry.category("views").add("dcasa_asignar_form", {
    ...formView,
    Controller: AsignarFormController,
});
