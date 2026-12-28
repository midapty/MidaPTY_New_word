/**
 * El carrito al lado: se abre al agregar un producto o al tocar el carrito de la cabecera. El contenido lo dibuja el
 * servidor (/impulso/carrito, nunca guardado); aquí no se calcula ningún precio. Si algo falla, se va al carrito normal.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { patch } from "@web/core/utils/patch";
import { CartService } from "@website_sale/js/cart_service";

const ABRIR = "cierre-carrito-abrir";
const SELECTOR = "dialog.o_cierre_carrito";

export class CarritoLateral extends Interaction {
    static selector = SELECTOR;
    dynamicSelectors = { ...this.dynamicSelectors, _enlaces: () => document.querySelectorAll("header a[href='/shop/cart']") };
    dynamicContent = {
        _root: { "t-on-click": this.alTocar },
        _enlaces: { "t-on-click": this.alTocarEnlace },
        _document: { [`t-on-${ABRIR}`]: this.abrir },
    };

    setup() {
        this.cuerpo = this.el.querySelector(".o_cierre_carrito_cuerpo");
        this.ocupado = false;
    }

    alTocarEnlace(ev) {
        if (ev.ctrlKey || ev.metaKey || ev.shiftKey) {
            return; // abrir en otra pestaña sigue igual
        }
        ev.preventDefault();
        this.abrir();
    }

    async abrir() {
        if (await this.pintar()) {
            if (!this.el.open) {
                this.el.showModal();
            }
        }
    }

    async pintar(aviso) {
        try {
            const respuesta = await this.waitFor(fetch("/impulso/carrito", { cache: "no-store", credentials: "same-origin" }));
            if (!respuesta.ok) {
                throw new Error(respuesta.status);
            }
            this.cuerpo.innerHTML = await this.waitFor(respuesta.text());
        } catch {
            location.href = "/shop/cart";
            return false;
        }
        if (aviso) {
            const caja = this.cuerpo.querySelector(".o_cierre_aviso");
            caja.textContent = aviso;
            caja.hidden = false;
        }
        return true;
    }

    async alTocar(ev) {
        if (ev.target === this.el || ev.target.closest(".o_cierre_cerrar")) {
            this.el.close();
            return;
        }
        const paso = ev.target.closest("[data-paso]");
        const sumar = ev.target.closest(".o_cierre_sumar");
        if ((!paso && !sumar) || this.ocupado) {
            return;
        }
        this.ocupado = true;
        try {
            if (sumar) {
                // El servicio avisa al terminar y el panel se vuelve a pintar (ver el parche de abajo).
                await this.waitFor(this.services.cart.add({
                    productTemplateId: parseInt(sumar.dataset.plantilla), productId: parseInt(sumar.dataset.variante),
                }));
            } else {
                const linea = paso.closest("[data-linea]").dataset;
                const datos = await this.waitFor(rpc("/shop/cart/update", {
                    line_id: parseInt(linea.linea), quantity: parseInt(linea.cantidad) + parseInt(paso.dataset.paso),
                }));
                this.contador(datos.cart_quantity || 0);
                const etiqueta = paso.getAttribute("aria-label");
                await this.pintar(datos.warning);
                // Quien usa el teclado sigue en el mismo botón.
                const botones = [...this.cuerpo.querySelectorAll("[data-paso]")];
                (botones.find((b) => b.getAttribute("aria-label") === etiqueta)
                    || this.cuerpo.querySelector(".o_cierre_cerrar")).focus();
            }
        } catch {
            location.href = "/shop/cart";
        } finally {
            this.ocupado = false;
        }
    }

    contador(cantidad) {
        sessionStorage.setItem("website_sale_cart_quantity", cantidad);
        for (const numero of document.querySelectorAll(".my_cart_quantity")) {
            numero.textContent = cantidad;
            numero.classList.toggle("d-none", !cantidad);
        }
    }
}

registry.category("public.interactions").add("dcasa_cierre_venta.carrito_lateral", CarritoLateral);

patch(CartService.prototype, {
    _showCartNotification(props, options = {}) {
        if (!props.lines || !document.querySelector(SELECTOR)) {
            return super._showCartNotification(...arguments);
        }
        document.dispatchEvent(new CustomEvent(ABRIR));
        if (props.warning) {
            super._showCartNotification({ warning: props.warning }, options);
        }
    },
});
