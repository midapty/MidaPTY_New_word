/**
 * Vitrina (dcasa_vitrina): un solo «Agregar al carrito» a la vista.
 *
 * La barra fija del celular (dcasa_impulso) se esconde mientras el botón de la ficha se ve en pantalla y vuelve
 * cuando sale; así nunca hay dos botones iguales a la vez (lo pidió el dueño, 2026-12-21).
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class VitrinaUnSoloBoton extends Interaction {
    static selector = ".o_vitrina .o_impulso_barra_movil";

    start() {
        const boton = document.getElementById("add_to_cart");
        if (!boton || !("IntersectionObserver" in window)) {
            return;
        }
        const observador = new IntersectionObserver(([entrada]) => {
            this.el.classList.toggle("o_vitrina_barra_oculta", entrada.isIntersecting);
        }, { rootMargin: "-110px 0px 0px 0px" }); // el botón tapado por el menú fijo de arriba no cuenta como visible
        observador.observe(boton);
        this.registerCleanup(() => observador.disconnect());
    }
}

registry.category("public.interactions").add("dcasa_vitrina.un_solo_boton", VitrinaUnSoloBoton);
