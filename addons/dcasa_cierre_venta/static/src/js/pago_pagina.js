/**
 * Datos, entrega y pago en una sola página (controllers/pagina.py, docs/CIERRE_DE_VENTA.md).
 *
 * Todo lo que cambia el total lo calcula el servidor: aquí se le pide la página otra vez y se cambian solo los pedazos
 * que tocan, sin perder lo que el cliente está escribiendo. Si algo no sale como se espera, se va a la página completa.
 *
 *   · «Pagar» con la dirección sin guardar: la guarda (con el mapa y los avisos de siempre), vuelve a dibujar el total
 *     y cobra SOLO si el total, las formas de pago y la entrega son los que el cliente estaba viendo. Si algo cambió,
 *     lo dice y espera otro toque.
 *   · Cambiar la entrega, el producto extra, el abono o un código: el total, las formas de pago y el botón se
 *     refrescan.
 */
import { CustomerAddress } from "@portal/interactions/address";
import { PaymentForm } from "@payment/interactions/payment_form";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { Interaction } from "@web/public/interaction";
import { Checkout } from "@website_sale/interactions/checkout";

const PAGINA = "/shop/payment";
const DIRECCION = "o_una_direccion";
const ENTREGA = "o_una_entrega";
// Los pedazos que van fuera de la columna principal.
const FUERA = [".o_dcasa_pago_resumen_movil", ".o_total_card", ".o_mobile_summary", "#o_cart_summary_offcanvas"];
const FORMULARIOS =
    /^\/(?:[a-z]{2}(?:_[A-Z0-9]{2,3})?\/)?(impulso\/(extra|pago)\/|dcasa\/abono\/elegir|shop\/(pricelist|claimreward)|tienda\/ubicacion\/olvidar-chat)/;
const BOTON_PAGAR = 'button[name="o_payment_submit_button"]';
const SIN_SENAL = "No pudimos seguir. Revisa tu señal y vuelve a tocar el botón.";

const una = { pagina: null, direccion: null };

const esLaPagina = (url) => new URL(url, window.location.href).pathname.replace(/\/$/, "").endsWith(PAGINA);

export class PagoEnUnaPagina extends Interaction {
    static selector = ".o_website_sale_checkout_container";

    setup() {
        // Sin `selectorHas`: con él, Odoo apaga esto cada vez que se cambia un pedazo de la página.
        if (this.el.querySelector(`#${ENTREGA}`)) {
            una.pagina = this;
        }
        this.pedido = 0;
        this.ocupada = 0;
        this.desfasada = false; // un refresco falló: lo que se ve puede no ser lo del servidor
    }

    start() {
        if (una.pagina === this) {
            this.addListener(this.el, "submit", (ev) => this.alEnviar(ev));
        }
    }

    destroy() {
        if (una.pagina === this) {
            una.pagina = null;
        }
    }

    /** Lo que el cliente está viendo: el total que se cobra hoy, si falta la dirección y qué forma de pago escogió. */
    estado() {
        const nodo = this.el.querySelector("#o_una_estado");
        return {
            total: nodo?.dataset.total,
            entrega: nodo?.dataset.entrega,
            texto: nodo?.textContent.trim(),
            formulario: Boolean(nodo?.dataset.formulario),
            sinEnvio: Boolean(nodo?.dataset.sinEnvio),
            sinEntrega: Boolean(nodo?.dataset.sinEntrega), // a esa dirección no se llega: no hay nada que cobrar
            opciones: [...this.el.querySelectorAll('input[name="o_payment_radio"]')].map((r) => this.claveDePago(r)).sort().join(),
            pago: this.claveDePago(this.el.querySelector('input[name="o_payment_radio"]:checked')),
        };
    }

    claveDePago(radio) {
        const d = radio?.dataset;
        return d ? [d.paymentOptionType, d.paymentOptionId, d.providerId].join("-") : null;
    }

    ocupar(si) {
        this.ocupada = Math.max(0, this.ocupada + (si ? 1 : -1));
        const ocupada = this.ocupada > 0;
        this.el.classList.toggle("o_una_ocupada", ocupada);
        this.el.setAttribute("aria-busy", String(ocupada));
        for (const boton of this.el.querySelectorAll('button[name="website_sale_main_button"]')) {
            boton.disabled = ocupada;
        }
        this.env.bus.trigger(ocupada ? "disablePaymentButton" : "enablePaymentButton");
    }

    mensaje(texto, { error = false } = {}) {
        const nodo = this.el.querySelector("#o_una_mensaje");
        if (!nodo) {
            return;
        }
        nodo.textContent = texto;
        nodo.classList.toggle("o_una_mensaje_error", error);
        if (texto) {
            nodo.scrollIntoView({ block: "center", behavior: "smooth" });
            nodo.focus({ preventScroll: true });
        }
    }

    /** La página del servidor, ya leída; o `null` si la respuesta es otra pantalla (y se va a ella). */
    async traer(url, opciones = {}) {
        const cabeceras = {};
        if (opciones.conservaDireccion) {
            cabeceras["X-Tienda-Direccion"] = "1";
        }
        const respuesta = await fetch(url, { ...opciones, headers: cabeceras, credentials: "same-origin" });
        if (!respuesta.ok) {
            throw new Error(`pago ${respuesta.status}`);
        }
        const doc = new DOMParser().parseFromString(await respuesta.text(), "text/html");
        if (!esLaPagina(respuesta.url) || !doc.getElementById(ENTREGA)) {
            window.location.assign(respuesta.url);
            return null;
        }
        return doc;
    }

    async aplicar(doc, conservar = []) {
        const interacciones = this.services["public.interactions"];
        this.desfasada = false;
        const pago = this.estado().pago;
        const campos = this.leerCamposDePago();
        const abierto = this.el.querySelector("#o_dcasa_pago_resumen")?.classList.contains("show");
        const columna = this.el.querySelector(".oe_cart");
        const nueva = doc.querySelector(".o_website_sale_checkout_container .oe_cart");
        const quedan = new Map();
        for (const id of conservar) {
            const vivo = columna.querySelector(`:scope > #${id}`);
            if (vivo && nueva.querySelector(`:scope > #${id}`)) {
                quedan.set(id, vivo);
            }
        }
        const vivos = new Set(quedan.values());
        for (const hijo of [...columna.childNodes]) {
            if (!vivos.has(hijo)) {
                if (hijo.nodeType === Node.ELEMENT_NODE) {
                    interacciones.stopInteractions(hijo);
                }
                hijo.remove();
            }
        }
        const puestos = [];
        let ultimo = null;
        for (const nodo of [...nueva.childNodes]) {
            if (quedan.has(nodo.id)) {
                ultimo = quedan.get(nodo.id);
                continue;
            }
            const copia = document.importNode(nodo, true);
            if (ultimo) {
                ultimo.after(copia);
            } else {
                columna.prepend(copia);
            }
            ultimo = copia;
            if (copia.nodeType === Node.ELEMENT_NODE) {
                puestos.push(copia);
            }
        }
        for (const selector of FUERA) {
            const viejo = this.el.querySelector(selector);
            const nuevo = doc.querySelector(selector);
            if (viejo && nuevo) {
                interacciones.stopInteractions(viejo);
                const copia = document.importNode(nuevo, true);
                viejo.replaceWith(copia);
                puestos.push(copia);
            }
        }
        if (abierto) {
            this.el.querySelector("#o_dcasa_pago_resumen")?.classList.add("show");
            const boton = this.el.querySelector(".o_dcasa_pago_resumen_toggle");
            boton?.classList.remove("collapsed");
            boton?.setAttribute("aria-expanded", "true");
        }
        this.marcarPago(pago, campos);
        if (quedan.has(DIRECCION) && una.direccion) {
            // El formulario sigue siendo el mismo; los botones «Pagar» del resumen son nuevos.
            for (const boton of puestos.flatMap((n) => [...n.querySelectorAll('[name="website_sale_main_button"]')])) {
                boton.addEventListener("click", una.direccion._boundSaveAddress);
            }
        }
        await Promise.all(puestos.map((nodo) => interacciones.startInteractions(nodo)));
    }

    leerCamposDePago() {
        return [...this.el.querySelectorAll('#o_payment_form [name="o_payment_inline_form"] input[name]')]
            .filter((campo) => !["hidden", "radio", "checkbox"].includes(campo.type) && campo.value)
            .map((campo) => [campo.name, campo.value]);
    }

    /** La forma de pago que ya había escogido (si el servidor la sigue ofreciendo) y lo que escribió en ella. */
    marcarPago(pago, campos) {
        for (const radio of this.el.querySelectorAll('input[name="o_payment_radio"]')) {
            if (pago && this.claveDePago(radio) === pago) {
                radio.checked = true;
            }
        }
        for (const [nombre, valor] of campos) {
            for (const campo of this.el.querySelectorAll(`#o_payment_form input[name="${CSS.escape(nombre)}"]`)) {
                campo.value = campo.value || valor;
            }
        }
    }

    /** Cambió la entrega: el total, las formas de pago y los botones. Gana siempre el último cambio. */
    async refrescar(conservar = [DIRECCION, ENTREGA]) {
        const pedido = ++this.pedido;
        const conFormulario = Boolean(this.el.querySelector(`#${DIRECCION}`));
        this.ocupar(true);
        try {
            const doc = await this.traer(PAGINA, { conservaDireccion: conFormulario });
            if (doc && pedido === this.pedido) {
                await this.aplicar(doc, conservar);
            }
        } catch {
            if (!conFormulario) {
                window.location.reload();
                return;
            }
            // Recargar borraría lo que escribió. «Pagar» vuelve a pedir el total antes de cobrar.
            this.desfasada = true;
            this.mensaje(SIN_SENAL, { error: true });
        } finally {
            this.ocupar(false);
        }
    }

    /** El producto extra, el abono, cuándo pagar, un código: se mandan sin salir de la página. */
    async alEnviar(ev) {
        const forma = ev.target;
        const accion = forma.getAttribute?.("action") || "";
        if (ev.defaultPrevented || !FORMULARIOS.test(accion)) {
            return;
        }
        ev.preventDefault();
        if (this.ocupada) {
            return;
        }
        const datos = new URLSearchParams(new FormData(forma));
        if (ev.submitter?.name) {
            datos.append(ev.submitter.name, ev.submitter.value);
        }
        const conFormulario = Boolean(this.el.querySelector(`#${DIRECCION}`));
        this.pedido++;
        this.ocupar(true);
        try {
            const doc = await this.traer(accion, { method: "POST", body: datos, conservaDireccion: conFormulario });
            if (doc) {
                await this.aplicar(doc, conFormulario ? [DIRECCION] : []);
            }
        } catch {
            this.mensaje(SIN_SENAL, { error: true });
        } finally {
            this.ocupar(false);
        }
    }

    /** Guarda la dirección y sigue: enseña el envío o cobra. `guardar` es el guardado de siempre de Odoo. */
    async guardarYSeguir(direccion, guardar, soloGuardar) {
        const antes = { ...this.estado(), desfasada: this.desfasada };
        this.mensaje("");
        this.ocupar(true);
        let seguir = false;
        try {
            direccion.unaDestino = null;
            await guardar();
            if (!direccion.unaDestino) {
                return; // el formulario dice qué falta
            }
            this.pedido++;
            const doc = await this.traer(PAGINA);
            if (!doc) {
                return;
            }
            window.history.replaceState(null, "", PAGINA);
            await this.aplicar(doc);
            seguir = true;
        } catch {
            this.mensaje(SIN_SENAL, { error: true });
        } finally {
            this.ocupar(false);
        }
        if (seguir) {
            await this.despuesDeGuardar(antes, soloGuardar);
        }
    }

    async despuesDeGuardar(antes, soloGuardar) {
        const ahora = this.estado();
        const error = this.el.querySelector(".oe_cart > .col-12 > .alert-danger");
        if (ahora.formulario || error) {
            (error || this.el.querySelector(`#${DIRECCION}`)).scrollIntoView({ block: "center", behavior: "smooth" });
            return;
        }
        if (ahora.sinEntrega) {
            // El porqué está bajo «Entrega»: se le enseña, sin prometerle un botón de pagar que no hay.
            this.el.querySelector(`#${ENTREGA} .alert, #${ENTREGA}`)?.scrollIntoView({ block: "center", behavior: "smooth" });
            return;
        }
        if (soloGuardar) {
            const metodos = this.el.querySelector(".o_una_metodos");
            metodos?.scrollIntoView({ block: "center", behavior: "smooth" });
            metodos?.querySelector('input[name="o_delivery_radio"]:checked')?.focus({ preventScroll: true });
            return;
        }
        if (ahora.total !== antes.total) {
            this.mensaje(`Con tu dirección, el total es ${ahora.texto}. Revísalo y toca el botón otra vez.`);
            return;
        }
        if (!antes.sinEnvio && ahora.entrega !== antes.entrega) {
            this.mensaje("Con tu dirección cambió la forma de entrega. Mira cómo te llega y toca el botón otra vez.");
            return;
        }
        if (antes.desfasada) {
            this.mensaje("Tu dirección quedó guardada. Revisa tu pedido y toca el botón otra vez.");
            return;
        }
        if (this.el.querySelector("#o_payment_form")
                && (!antes.pago || ahora.pago !== antes.pago || ahora.opciones !== antes.opciones)) {
            // Con la dirección salieron otras formas de pago: que escoja viéndolas todas.
            this.mensaje("Tu dirección quedó guardada. Ahora escoge cómo quieres pagar.");
            return;
        }
        if (antes.sinEnvio) {
            this.mensaje("Tu dirección quedó guardada. Mira cómo te llega y toca el botón para terminar.");
            return;
        }
        await this.pagar();
    }

    async pagar() {
        for (let intento = 0; intento < 40; intento++) {
            const botones = [...this.el.querySelectorAll(BOTON_PAGAR)];
            if (botones.length && botones.every((b) => b.classList.contains("d-none"))) {
                break; // esa forma de pago trae su propio botón (Yappy)
            }
            const boton = botones.find((b) => b.offsetParent && !b.disabled);
            if (boton && !this.ocupada) {
                boton.click();
                return;
            }
            await new Promise((listo) => setTimeout(listo, 100));
        }
        this.mensaje("Tu dirección quedó guardada. Termina el pago con el botón de abajo.");
    }
}

registry.category("public.interactions").add("dcasa_cierre_venta.pago_una_pagina", PagoEnUnaPagina);

patch(CustomerAddress.prototype, {
    setup() {
        super.setup();
        this.unaPagina = Boolean(this.el.closest(`#${DIRECCION}`));
        if (!this.unaPagina) {
            return;
        }
        una.direccion = this;
        const http = this.http;
        this.http = {
            // Guardada: no se cambia de página; se anota a dónde mandaba Odoo.
            post: async (...args) => {
                args[1]?.append?.("tienda_una_pagina", "1");
                const respuesta = await http.post(...args);
                if (!respuesta.redirectUrl) {
                    return respuesta;
                }
                this.unaDestino = respuesta.redirectUrl;
                return { invalid_fields: [], messages: [] };
            },
        };
    },

    destroy() {
        if (una.direccion === this) {
            una.direccion = null;
        }
        super.destroy();
    },

    async saveAddress(ev) {
        if (!this.unaPagina || !una.pagina) {
            return super.saveAddress(ev);
        }
        ev.preventDefault();
        if (una.pagina.ocupada) {
            return;
        }
        const soloGuardar = Boolean(ev.currentTarget?.dataset.unaGuardar);
        await una.pagina.guardarYSeguir(this, () => super.saveAddress(ev), soloGuardar);
    },
});

patch(Checkout.prototype, {
    setup() {
        super.setup();
        this.unaPagina = Boolean(this.el.closest(`#${ENTREGA}`));
    },

    // Aquí el botón principal es el de pagar (o el de la dirección): no espera a la entrega.
    _disableMainButton() {
        if (!this.unaPagina) {
            super._disableMainButton();
        }
    },

    async unaCambia(cambiar, conservar) {
        if (!this.unaPagina || !una.pagina) {
            return cambiar();
        }
        const pagina = una.pagina;
        let fallo = false;
        pagina.ocupar(true);
        try {
            await cambiar();
        } catch {
            fallo = true;
        } finally {
            pagina.ocupar(false);
        }
        // Si no se guardó, la lista se vuelve a dibujar con lo que tiene el servidor: lo marcado es lo que se cobra.
        await pagina.refrescar(fallo ? [DIRECCION] : conservar);
        if (fallo) {
            pagina.mensaje("No pudimos guardar ese cambio. Revisa tu señal y vuelve a escoger.", { error: true });
        }
    },

    async selectDeliveryMethod(ev) {
        const radio = ev.currentTarget;
        if (this.unaPagina && radio.disabled) {
            return;
        }
        // `currentTarget` se pierde al esperar: se le da a Odoo uno que no.
        await this.unaCambia(() => super.selectDeliveryMethod({ currentTarget: radio }));
    },

    async changeAddress(ev) {
        if (!this.unaPagina || !una.pagina) {
            return super.changeAddress(ev);
        }
        const tarjeta = ev.currentTarget;
        if (tarjeta.classList.contains("bg-400") || una.pagina.ocupada) {
            return;
        }
        // Odoo vuelve a armar la lista de entregas y a pedir cada precio; aquí la trae el servidor ya hecha.
        const { addressType, partnerId } = tarjeta.dataset;
        const tipos = addressType === "delivery" && this.useDeliveryAsBillingToggle?.checked
            ? ["delivery", "billing"] : [addressType];
        await this.unaCambia(async () => {
            for (const tipo of tipos) {
                await this.updateAddress(tipo, partnerId);
            }
        }, []);
    },

    async toggleBillingAddressRow(ev) {
        const casilla = ev.target;
        await this.unaCambia(() => super.toggleBillingAddressRow({ target: casilla }));
    },

    async _dcasaFleteGuardar(casilla) {
        await this.unaCambia(() => super._dcasaFleteGuardar(casilla));
    },
});

patch(PaymentForm.prototype, {
    /** Mientras falta la dirección no se prepara ningún cobro (tampoco el botón de Yappy): solo se escoge la forma. */
    async _expandInlineForm(radio) {
        if (document.getElementById(DIRECCION)) {
            this._adaptSubmitButtonLabel(this._getPaymentMethodCode(radio));
            return;
        }
        return super._expandInlineForm(...arguments);
    },

    /** Mientras falta la dirección, el botón visible es el nuestro: dice lo mismo que diría el de pagar. */
    _adaptSubmitButtonLabel(codigo) {
        super._adaptSubmitButtonLabel(...arguments);
        for (const boton of document.querySelectorAll(".o_una_pagar")) {
            boton.dataset.texto ||= boton.textContent.trim();
            boton.textContent = this._isPayLaterPaymentMethod(codigo) ? "Confirmar pedido" : boton.dataset.texto;
        }
    },
});
