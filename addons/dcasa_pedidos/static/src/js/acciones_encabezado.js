/** @odoo-module **/
// El encabezado del pedido: lo principal a la vista y lo de menos uso (Devolver, Reembolsar, Duplicar, Cancelar pedido…) en
// un menú «Acciones».
//
// Los botones siguen DIRECTO bajo el <header> de la vista (así el celular, que ya mete los botones sueltos en su menú ⋮,
// los acomoda solo). Los que llevan la clase `o_dcasa_en_acciones` se marcan al compilar el encabezado y, en la
// computadora, la barra de botones los saca a un menú. En un formulario sin botones marcados no cambia nada.
import { patch } from "@web/core/utils/patch";
import { FormCompiler } from "@web/views/form/form_compiler";
import { StatusBarButtons } from "@web/views/form/status_bar_buttons/status_bar_buttons";

export const CLASE_EN_ACCIONES = "o_dcasa_en_acciones";

patch(FormCompiler.prototype, {
    compileHeader() {
        const encabezado = super.compileHeader(...arguments);
        const barra = encabezado.querySelector("StatusBarButtons");
        for (const ranura of barra ? barra.children : []) {
            const boton = ranura.querySelector("ViewButton");
            if (boton && (boton.getAttribute("className") || "").includes(CLASE_EN_ACCIONES)) {
                ranura.setAttribute("dcasaExtra", "true");
            }
        }
        return encabezado;
    },
});

patch(StatusBarButtons.prototype, {
    /** Las ranuras visibles que van directo en la barra. */
    get dcasaPrincipales() {
        return this.visibleSlotNames.filter((nombre) => !this.props.slots[nombre].dcasaExtra);
    },
    /** Las ranuras visibles que van en el menú «Acciones». */
    get dcasaExtras() {
        return this.visibleSlotNames.filter((nombre) => this.props.slots[nombre].dcasaExtra);
    },
});
