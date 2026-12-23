/**
 * La fecha estimada de la ficha. La página se guarda en el borde y puede ser de ayer: Odoo pide los datos de la talla al
 * abrirla y al cambiarla, y con ellos llega la fecha de ahora.
 */
import { patch } from "@web/core/utils/patch";
import { WebsiteSale } from "@website_sale/interactions/website_sale";

patch(WebsiteSale.prototype, {
    _onChangeCombination(ev, parent, combination) {
        const resultado = super._onChangeCombination(...arguments);
        const texto = parent.closest(".oe_website_sale")?.querySelector(".o_fv_entrega_texto");
        if (texto && combination?.entrega_estimada !== undefined) {
            texto.textContent = combination.entrega_estimada;
            texto.closest(".o_fv_entrega").hidden = !combination.entrega_estimada;
        }
        return resultado;
    },
});
