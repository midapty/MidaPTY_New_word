/** @odoo-module **/
// «Por hacer» del Inicio, con el estado simple del pedido.
//
// dcasa_interfaz cuenta «por enviar», «sin pagar» y «contra entrega por cobrar» con campos de Odoo (una aproximación,
// porque no conoce el estado simple). Con este módulo esas tareas cuentan EXACTAMENTE lo mismo que dice la insignia de
// cada pedido y lo mismo que las pestañas de la lista (views/sale_order_search.xml): al abrir la tarea, la cuenta y la
// lista coinciden. Las demás tareas (cotizaciones enviadas, facturas vencidas) no cambian.
import { TAREAS } from "@dcasa_interfaz/js/inicio";

export const POR_ESTADO_SIMPLE = {
    por_enviar: {
        dominio: () => [["dcasa_estado_simple", "=", "por_enviar"]],
    },
    por_pagar: {
        dominio: () => [["state", "=", "sale"], ["dcasa_estado_simple", "=", "por_pagar"]],
    },
    contra_entrega: {
        dominio: () => [
            ["dcasa_contra_entrega", "=", true],
            ["state", "=", "sale"],
            ["dcasa_por_cobrar", ">", 0],
            ["dcasa_estado_simple", "not in", ["cancelado", "devuelto", "reembolsado"]],
        ],
    },
};

for (const tarea of TAREAS) {
    if (POR_ESTADO_SIMPLE[tarea.clave]) {
        Object.assign(tarea, POR_ESTADO_SIMPLE[tarea.clave]);
    }
}
