/**
 * La pantalla «Pedido» con clics de verdad: la lista con su estado, la caja de búsqueda única, el formulario con las
 * tres tarjetas (pago, factura, entrega), la línea de tiempo y la columna «Variante» (del pedido y de la factura).
 */
import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("dcasa_pedidos_lista_y_pantalla", {
    url: "/odoo/action-sale.action_orders",
    steps: () => [
        // La lista: estado simple y lo que lleva (con su variante).
        { trigger: ".o_list_view .o_data_row [name=dcasa_estado_simple] .dcasa_ped_insignia" },
        { trigger: ".o_list_view .o_data_row [name=dcasa_variantes_txt]:contains('Blusa tour (Rojo')" },
        // La caja única encuentra por cliente.
        { trigger: ".o_searchview_input", run: "edit Cliente del recorrido" },
        { trigger: ".o_searchview_autocomplete .o-dropdown-item:contains('Todo')", run: "click" },
        { trigger: ".o_list_view .o_data_row:contains('Cliente del recorrido') .o_data_cell[name=name]", run: "click" },
        // El formulario: las tres tarjetas y la insignia del estado.
        { trigger: ".o_form_view .o_dcasa_ped_estado .dcasa_ped_insignia:contains('Entregado')" },
        { trigger: ".dcasa_ped_resumen .dcasa_ped_tarjeta[data-tarjeta=pago] .dcasa_ped_insignia:contains('Pagado')" },
        { trigger: ".dcasa_ped_resumen .dcasa_ped_tarjeta[data-tarjeta=factura] .dcasa_ped_insignia:contains('Pagada')" },
        { trigger: ".dcasa_ped_resumen .dcasa_ped_tarjeta[data-tarjeta=entrega] .dcasa_ped_insignia:contains('Entregada')" },
        {
            // Los montos y los estados de las tarjetas no se parten letra por letra («$ 117 / .70 / $ 58 / .85»): cada
            // valor cabe en su renglón (a lo sumo dos) y es el nombre del dato el que cede el ancho.
            trigger: ".dcasa_ped_resumen .dcasa_ped_tarjeta[data-tarjeta=factura] .dcasa_ped_lineas dd",
            run() {
                for (const valor of document.querySelectorAll(".dcasa_ped_resumen .dcasa_ped_lineas dd")) {
                    // Los renglones del TEXTO (no la caja: la fila se estira si el nombre del dato baja de renglón).
                    const texto = document.createRange();
                    texto.selectNodeContents(valor);
                    const renglones = new Set([...texto.getClientRects()].map((r) => Math.round(r.top))).size;
                    if (renglones > 2) {
                        throw new Error(`Un valor de la tarjeta se parte en ${renglones} renglones: «${valor.textContent.trim()}»`);
                    }
                }
            },
        },
        // Los botones conviven con la pantalla nueva en el mismo encabezado: lo de menos uso, en el menú «Acciones».
        { trigger: ".o_form_statusbar .o_dcasa_acciones_boton", run: "click" },
        {
            // El menú se ve moderno: una tarjeta redondeada y cada opción un renglón limpio, no un botón con borde.
            trigger: ".o-dropdown--menu button[name=action_dcasa_duplicar]",
            run() {
                const opcion = getComputedStyle(this.anchor);
                const menu = getComputedStyle(this.anchor.closest(".o-dropdown--menu"));
                if (opcion.borderTopWidth !== "0px" || opcion.boxShadow !== "none") {
                    throw new Error(`La opción del menú lleva borde: ${opcion.borderTopWidth} / ${opcion.boxShadow}`);
                }
                if (opcion.backgroundColor !== "rgba(0, 0, 0, 0)") {
                    throw new Error(`La opción del menú lleva fondo propio: ${opcion.backgroundColor}`);
                }
                if (parseFloat(menu.borderTopLeftRadius) < 8 || menu.boxShadow === "none") {
                    throw new Error(`El menú va redondeado y con sombra: ${menu.borderTopLeftRadius} / ${menu.boxShadow}`);
                }
            },
        },
        { trigger: ".o_form_statusbar .o_dcasa_acciones_boton", run: "click" },
        // La línea de tiempo trae los eventos de los cuatro documentos.
        { trigger: ".dcasa_ped_tiempo .dcasa_ped_evento[data-doc=pedido]" },
        { trigger: ".dcasa_ped_tiempo .dcasa_ped_evento[data-doc=factura]" },
        { trigger: ".dcasa_ped_tiempo .dcasa_ped_evento[data-doc=cobro]" },
        { trigger: ".dcasa_ped_tiempo .dcasa_ped_evento[data-doc=entrega]" },
        // La columna «Variante» en las líneas del pedido.
        { trigger: ".o_form_view .o_field_x2many_list thead th:contains('Variante')" },
        { trigger: ".o_form_view .o_data_row td:contains('Color: Rojo')" },
        // De la tarjeta de factura a la factura, que también trae su columna «Variante».
        { trigger: ".dcasa_ped_tarjeta[data-tarjeta=factura] .dcasa_ped_enlace", run: "click" },
        { trigger: ".o_form_view .o_field_x2many_list thead th:contains('Variante')" },
        { trigger: ".o_form_view .o_data_row td:contains('Color: Rojo')" },
    ],
});
