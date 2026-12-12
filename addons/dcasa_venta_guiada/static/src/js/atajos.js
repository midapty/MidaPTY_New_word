/** «Nueva venta» como entrada principal: el «+ Crear» y el botón del Inicio abren la pantalla guiada. */
import { patch } from "@web/core/utils/patch";
import { CREAR, DcasaBarraSuperior } from "@dcasa_interfaz/js/barra_superior";
import { DcasaInicio } from "@dcasa_interfaz/js/inicio";

const NUEVA_VENTA = "dcasa_venta_guiada.action_venta_nueva";

// «Nuevo pedido» pasa a ser «Nueva venta» (la pantalla guiada); producto y cliente siguen igual.
const pedido = CREAR.find((c) => c.clave === "pedido");
if (pedido) {
    pedido.texto = "Nueva venta";
}

patch(DcasaBarraSuperior.prototype, {
    crear(opcion) {
        if (opcion.clave === "pedido") {
            return this.action.doAction(NUEVA_VENTA);
        }
        return super.crear(opcion);
    },
});

patch(DcasaInicio.prototype, {
    nuevaVenta() {
        this.action.doAction(NUEVA_VENTA);
    },
    /** «Registrar cobro»: se elige el pedido que falta cobrar y ahí se toca «Cobrar» (sin el formulario crudo de pagos). */
    registrarCobroGuiado() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "¿Qué pedido se cobra? Ábrelo y toca «Cobrar»",
            res_model: "sale.order",
            views: [[false, "list"], [false, "form"]],
            domain: [["state", "=", "sale"], ["dcasa_por_cobrar", ">", 0]],
        });
    },
});
