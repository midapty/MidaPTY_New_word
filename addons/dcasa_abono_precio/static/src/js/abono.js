/**
 * El selector «Pagar todo hoy» / «Reservar con abono» (pantalla de pago).
 *
 * El monto NUNCA se calcula aquí: el formulario manda solo la forma elegida y si aceptó las condiciones; el servidor
 * calcula, congela y vuelve a dibujar la pantalla. Este JavaScript solo ayuda:
 *   · al cambiar de opción envía el formulario solo (con «Reservar con abono» solo si ya aceptó las condiciones; si no, lo
 *     avisa y lleva el foco a la casilla);
 *   · las condiciones del abono solo se ven con el abono elegido (CSS); al marcar que las acepta se envía solo;
 *   · al enviar, deshabilita los botones para que un doble clic no mande dos peticiones.
 * Sin JavaScript el formulario funciona igual con su botón «Usar esta opción».
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class DcasaAbonoSelector extends Interaction {
    static selector = ".o_dcasa_abono_selector";
    dynamicContent = {
        "input[name=forma]": { "t-on-change": this.alCambiar },
        "input[name=acepta]": { "t-on-change": this.alAceptar },
        _root: { "t-on-submit": this.alEnviar },
    };

    setup() {
        this.enviando = false;
    }

    alCambiar(ev) {
        const forma = ev.target.value;
        const acepta = this.el.querySelector("input[name=acepta]");
        if (forma === "abono" && acepta && !acepta.checked) {
            acepta.focus();
            acepta.reportValidity();
            return;
        }
        this.el.requestSubmit();
    }

    alAceptar(ev) {
        // Al marcar «He leído y acepto» con el abono elegido, se guarda la opción (ya no hay que buscar el botón).
        const abono = this.el.querySelector("input[name=forma][value=abono]");
        if (ev.target.checked && abono && abono.checked) {
            this.el.requestSubmit();
        }
    }

    alEnviar(ev) {
        if (this.enviando) {
            ev.preventDefault();
            return;
        }
        this.enviando = true;
        for (const boton of this.el.querySelectorAll("button")) {
            boton.disabled = true;
            boton.setAttribute("aria-busy", "true");
        }
    }
}

registry.category("public.interactions").add("dcasa_abono_precio.selector", DcasaAbonoSelector);
