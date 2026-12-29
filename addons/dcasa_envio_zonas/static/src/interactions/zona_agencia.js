/**
 * El retiro en agencia del «Envío por provincia» cuando en el lugar hay varias: al escoger una se guarda en el carrito, y
 * «Confirmar» no se enciende sin ella. El servidor la exige igual (models/cobro.py). La casilla obligatoria es la de
 * dcasa_ubicacion (flete_casilla.js).
 */
import { patch } from "@web/core/utils/patch";
import { rpc } from "@web/core/network/rpc";
import { Checkout } from "@website_sale/interactions/checkout";

patch(Checkout.prototype, {
    async start() {
        await super.start(...arguments);
        this.addListener(this.el, "change", (ev) => {
            if (ev.target?.name === "o_dcasa_zona_agencia") {
                this._dcasaZonaGuardarAgencia(ev.target);
            }
        });
    },

    async _dcasaZonaGuardarAgencia(radio) {
        this._disableMainButton();
        try {
            const resultado = await this.waitFor(rpc("/dcasa/zona/agencia", { agencia_id: Number(radio.value) }));
            radio.checked = Boolean(resultado?.ok);
        } catch {
            radio.checked = false;
        }
        this._enableMainButton();
    },

    _dcasaFleteFalta() {
        if (super._dcasaFleteFalta(...arguments)) {
            return true;
        }
        const elegida = this.el.querySelector('input[name="o_delivery_radio"]:checked');
        const opcion = elegida?.closest("li") || elegida?.parentElement?.parentElement;
        const agencias = [...(opcion?.querySelectorAll('input[name="o_dcasa_zona_agencia"]') || [])];
        return agencias.length > 0 && !agencias.some((agencia) => agencia.checked);
    },
});
