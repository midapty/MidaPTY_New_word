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
        // Los botones conviven con la pantalla nueva en el mismo encabezado: lo de menos uso, en el menú «Acciones».
        { trigger: ".o_form_statusbar .o_dcasa_acciones_boton", run: "click" },
        { trigger: ".o-dropdown--menu button[name=action_dcasa_duplicar]" },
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
