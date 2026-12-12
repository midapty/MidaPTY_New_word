/**
 * Tienda de impulso (dcasa_impulso).
 *
 *   · ImpulsoReloj      cuentas regresivas REALES: la fecha de fin viene escrita en la página (data-impulso-fin) y se mide
 *                       contra la hora del SERVIDOR (/impulso/hora), no la del celular. Nunca se reinicia: al llegar a cero
 *                       el reloj desaparece (y, si la página lo pide, se recarga una sola vez).
 *   · ImpulsoAnuncios   la barra de arriba: rota, se pausa, se cierra. Con «reducir movimiento» no rota sola.
 *   · ImpulsoVolumen    las fichas «Lleva 2 y ahorra…» ponen la cantidad en el selector de Odoo.
 *   · ImpulsoBarraMovil la barra inferior del celular aparece cuando el botón de la ficha sale de la pantalla.
 *   · parche            al cambiar de variante, repinta «Te ahorras», los escalones de volumen y el precio de la barra con
 *                       los números que Odoo ya calculó (nada se calcula aquí).
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { WebsiteSale } from "@website_sale/interactions/website_sale";

const reducido = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// Diferencia (servidor - celular) en ms, pedida una sola vez por página.
let promesaDelta = null;
function deltaServidor() {
    if (!promesaDelta) {
        promesaDelta = (async () => {
            try {
                const t0 = Date.now();
                const respuesta = await fetch("/impulso/hora", { cache: "no-store", credentials: "same-origin" });
                const datos = await respuesta.json();
                const t1 = Date.now();
                return datos.ahora - (t0 + t1) / 2; // se descuenta la mitad del viaje
            } catch {
                return 0; // sin respuesta: se usa la hora del celular, la fecha escrita sigue ahí
            }
        })();
    }
    return promesaDelta;
}

const dos = (n) => String(n).padStart(2, "0");

export class ImpulsoReloj extends Interaction {
    static selector = "[data-impulso-fin]";

    async start() {
        this.fin = Date.parse(this.el.dataset.impulsoFin);
        if (Number.isNaN(this.fin)) {
            return; // fecha ilegible: se queda la fecha escrita
        }
        this.delta = await this.waitFor(deltaServidor());
        this.digitos = this.el.querySelector(".o_impulso_reloj_digitos");
        this.celdas = {};
        for (const u of ["d", "h", "m", "s"]) {
            this.celdas[u] = this.el.querySelector(`[data-u="${u}"]`);
        }
        this.pintar();
        this.idIntervalo = setInterval(() => this.pintar(), 1000);
        this.registerCleanup(() => clearInterval(this.idIntervalo));
    }

    pintar() {
        const falta = Math.floor((this.fin - (Date.now() + this.delta)) / 1000);
        if (falta <= 0) {
            clearInterval(this.idIntervalo);
            this.el.hidden = true;
            this.el.classList.remove("is-viva");
            const clave = `impulso-recarga-${this.el.dataset.impulsoFin}`;
            if (this.el.dataset.recargar && !sessionStorage.getItem(clave)) {
                sessionStorage.setItem(clave, "1");
                setTimeout(() => location.reload(), 1500);
            }
            return;
        }
        const d = Math.floor(falta / 86400);
        const h = Math.floor((falta % 86400) / 3600);
        const m = Math.floor((falta % 3600) / 60);
        const s = falta % 60;
        this.celdas.d.textContent = dos(d);
        this.celdas.h.textContent = dos(h);
        this.celdas.m.textContent = dos(m);
        this.celdas.s.textContent = dos(s);
        // Con menos de un día no se enseñan los días en cero.
        this.celdas.d.parentElement.hidden = d === 0;
        this.digitos.hidden = false;
        this.el.classList.add("is-viva");
    }
}

export class ImpulsoAnuncios extends Interaction {
    static selector = ".o_impulso_anuncios";
    dynamicContent = {
        ".o_impulso_anuncios_cerrar": { "t-on-click": this.cerrar },
        ".o_impulso_anuncios_pausa": { "t-on-click": this.alternarPausa },
        _root: { "t-on-mouseenter": this.detener, "t-on-mouseleave": this.reanudar, "t-on-focusin": this.detener, "t-on-focusout": this.reanudar },
    };

    setup() {
        this.items = [...this.el.querySelectorAll(".o_impulso_anuncio")];
        this.actual = 0;
        this.pausado = false;
        this.id = null;
    }

    start() {
        if (sessionStorage.getItem("impulso-anuncios-cerrados")) {
            this.el.hidden = true;
            return;
        }
        this.registerCleanup(() => this.detener());
        if (this.items.length > 1 && !reducido()) {
            this.reanudar();
        }
    }

    mostrar(i) {
        this.items[this.actual].classList.remove("is-activo");
        this.actual = (i + this.items.length) % this.items.length;
        this.items[this.actual].classList.add("is-activo");
    }

    detener() {
        clearInterval(this.id);
        this.id = null;
    }

    reanudar() {
        if (this.pausado || this.items.length < 2 || reducido() || this.id) {
            return;
        }
        this.id = setInterval(() => this.mostrar(this.actual + 1), 5000);
    }

    alternarPausa(ev) {
        this.pausado = !this.pausado;
        ev.currentTarget.setAttribute("aria-pressed", String(this.pausado));
        ev.currentTarget.setAttribute("aria-label", this.pausado ? "Reanudar los anuncios" : "Pausar los anuncios");
        ev.currentTarget.firstElementChild.className = this.pausado ? "fa fa-play" : "fa fa-pause";
        this.pausado ? this.detener() : this.reanudar();
    }

    cerrar() {
        sessionStorage.setItem("impulso-anuncios-cerrados", "1");
        this.el.hidden = true;
    }
}

/** Muestra los escalones de la variante elegida. */
function mostrarVolumen(raiz, varianteId) {
    let hay = false;
    for (const bloque of raiz.querySelectorAll(".o_impulso_volumen_variante")) {
        const es = String(bloque.dataset.variante) === String(varianteId);
        bloque.hidden = !es;
        hay = hay || es;
    }
    raiz.hidden = !hay;
}

export class ImpulsoVolumen extends Interaction {
    static selector = ".o_impulso_volumen";
    dynamicContent = {
        ".o_impulso_ficha_cant": { "t-on-click": this.elegir },
    };

    start() {
        const principal = this.el.closest(".js_main_product") || document;
        this.entrada = principal.querySelector('input[name="add_qty"]');
        if (!this.entrada) {
            this.el.hidden = true; // sin selector de cantidad no hay dónde poner el número
            return;
        }
        const id = principal.querySelector(".product_id")?.value || this.el.dataset.primera;
        mostrarVolumen(this.el, id);
        this.addListener(this.entrada, "change", () => this.marcar());
        this.marcar();
    }

    elegir(ev) {
        this.entrada.value = ev.currentTarget.dataset.cantidad;
        this.entrada.dispatchEvent(new Event("change", { bubbles: true }));
        this.marcar();
    }

    marcar() {
        for (const ficha of this.el.querySelectorAll(".o_impulso_ficha_cant")) {
            ficha.classList.toggle("is-activa", ficha.dataset.cantidad === String(parseInt(this.entrada.value)));
        }
    }
}

export class ImpulsoBarraMovil extends Interaction {
    static selector = ".o_impulso_barra_movil";
    dynamicContent = {
        ".o_impulso_barra_boton": { "t-on-click": this.agregar },
    };

    start() {
        this.boton = document.getElementById("add_to_cart");
        if (!this.boton || !("IntersectionObserver" in window)) {
            return;
        }
        this.copiarPrecio();
        const observador = new IntersectionObserver(([entrada]) => {
            const pasado = !entrada.isIntersecting && entrada.boundingClientRect.top < 0;
            this.el.hidden = !pasado;
            this.el.classList.toggle("is-visible", pasado);
            if (pasado) {
                this.copiarPrecio();
            }
        });
        observador.observe(this.boton);
        this.registerCleanup(() => observador.disconnect());
    }

    copiarPrecio() {
        const precio = document.querySelector(".js_main_product .oe_price");
        const destino = this.el.querySelector(".o_impulso_barra_precio");
        if (precio && destino) {
            destino.textContent = precio.textContent.trim();
        }
    }

    agregar() {
        this.boton.click();
    }
}

patch(WebsiteSale.prototype, {
    _onChangeCombination(ev, parent, combination) {
        const resultado = super._onChangeCombination(...arguments);
        try {
            const bloque = parent.querySelector(".o_impulso_ahorro_ficha");
            if (bloque) {
                const diferencia = combination.list_price - combination.price;
                bloque.classList.toggle("d-none", !(combination.has_discounted_price && diferencia > 0));
                const valor = bloque.querySelector(".o_impulso_ahorro_monto .oe_currency_value");
                if (valor && diferencia > 0) {
                    valor.textContent = this._priceToStr(diferencia);
                }
                const pct = bloque.querySelector(".o_impulso_ahorro_pct");
                if (pct && combination.list_price) {
                    pct.textContent = `(${Math.round((diferencia * 100) / combination.list_price)}%)`;
                }
            }
            const volumen = parent.closest(".oe_website_sale")?.querySelector(".o_impulso_volumen");
            if (volumen) {
                mostrarVolumen(volumen, combination.product_id);
            }
            const barra = document.querySelector(".o_impulso_barra_precio");
            const precio = parent.querySelector(".oe_price");
            if (barra && precio) {
                barra.textContent = precio.textContent.trim();
            }
        } catch {
            // un fallo de adorno nunca debe romper la compra
        }
        return resultado;
    },
});

const interacciones = registry.category("public.interactions");
interacciones.add("dcasa_impulso.reloj", ImpulsoReloj);
interacciones.add("dcasa_impulso.anuncios", ImpulsoAnuncios);
interacciones.add("dcasa_impulso.volumen", ImpulsoVolumen);
interacciones.add("dcasa_impulso.barra_movil", ImpulsoBarraMovil);
