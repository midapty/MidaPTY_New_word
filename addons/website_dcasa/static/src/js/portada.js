/**
 * Portada: el carrusel del hero con las fotos reales de los productos que elige Gerencia (models/portada.py,
 * views/homepage_templates.xml). Pequeño a propósito: nada de librerías, solo clases que cambian y un temporizador.
 *
 *   · DcasaVitrina  una foto a la vez, cada --vitrina-tiempo (de fábrica 1 s; Gerencia lo cambia en el panel), con
 *                   un fundido corto del CSS. Se maneja con flechas, puntos, el teclado (← →) y deslizando con el dedo.
 *                   Botón «Pausar / Reanudar» siempre a la vista. Se detiene solo mientras el puntero está encima, mientras
 *                   hay foco dentro, con la pestaña oculta y cuando el carrusel no se ve en pantalla. Con «reducir
 *                   movimiento» no avanza solo (la persona lo pasa con las flechas, o lo reanuda a propósito).
 *                   Sin JavaScript se ve la primera foto, quieta, y su enlace sigue funcionando.
 *
 * Como las demás Interactions del sitio, no corren en el editor y lo que agregan lo quitan al destruirse.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

const reducido = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
// Lo que se arrastra de lado para pasar de foto, en píxeles, y cuánto más ancho que alto debe ser el gesto.
const UMBRAL_DESLIZAR = 40;
// Lo máximo que se espera a que llegue una foto que aún no bajó antes de mostrarla (ms).
const ESPERA_FOTO = 1500;

export class DcasaVitrina extends Interaction {
    static selector = ".o_dcasa_vitrina";
    dynamicContent = {
        ".o_dcasa_vitrina_pausa": { "t-on-click": this.alPausa },
        ".o_dcasa_vitrina_paso": { "t-on-click": this.alPaso },
        ".o_dcasa_vitrina_punto": { "t-on-click": this.alPunto },
        ".o_dcasa_vitrina_escena": {
            "t-on-pointerenter": this.alEntrarPuntero,
            "t-on-pointerleave": this.alSalirPuntero,
            "t-on-focusin": this.alEntrarFoco,
            "t-on-focusout": this.alSalirFoco,
            "t-on-keydown": this.alTeclado,
            "t-on-pointerdown": this.alTocar,
            "t-on-pointerup": this.alSoltar,
            "t-on-pointercancel": this.alCancelar,
        },
        _document: { "t-on-visibilitychange.noUpdate": this.alVisibilidad },
    };

    setup() {
        this.fotos = [...this.el.querySelectorAll(".o_dcasa_vitrina_foto")];
        this.puntos = [...this.el.querySelectorAll(".o_dcasa_vitrina_punto")];
        this.total = this.fotos.length;
        this.actual = Math.max(0, this.fotos.findIndex((foto) => foto.classList.contains("is-activa")));
        this.temporizador = null;
        // Por qué está detenido: la persona lo pausó, tiene el puntero o el foco encima, la pestaña está oculta o el
        // carrusel no se ve en pantalla.
        this.pausas = new Set();
        this.toque = null;
    }

    start() {
        // La limpieza se registra UNA vez (no con cada cambio de foto).
        this.registerCleanup(() => this.parar());
        if (this.total < 2) {
            return;
        }
        // Los mandos nacen escondidos: sin JavaScript no harían nada.
        for (const mando of this.el.querySelectorAll(".o_dcasa_vitrina_mandos")) {
            mando.removeAttribute("hidden");
        }
        this.registerCleanup(() => {
            for (const mando of this.el.querySelectorAll(".o_dcasa_vitrina_mandos")) {
                mando.setAttribute("hidden", "");
            }
        });
        const consulta = window.matchMedia("(prefers-reduced-motion: reduce)");
        if (consulta.matches) {
            this.pausas.add("manual");
        }
        // Si la persona cambia «reducir movimiento» con la página abierta, se respeta al momento.
        const alCambiar = (ev) => {
            if (ev.matches) {
                this.pausas.add("manual");
            }
            this.actualizar();
        };
        consulta.addEventListener?.("change", alCambiar);
        this.registerCleanup(() => consulta.removeEventListener?.("change", alCambiar));
        if (document.hidden) {
            this.pausas.add("oculta");
        }
        if ("IntersectionObserver" in window) {
            const observador = new IntersectionObserver((entradas) => {
                const visible = entradas.some((entrada) => entrada.isIntersecting);
                this.cambiarPausa("fuera", !visible);
            });
            observador.observe(this.el);
            this.registerCleanup(() => observador.disconnect());
        }
        this.actualizar();
    }

    destroy() {
        this.parar();
    }

    // ------------------------------------------------------------------ el temporizador

    corriendo() {
        return this.total > 1 && this.pausas.size === 0;
    }

    parar() {
        if (this.temporizador) {
            clearTimeout(this.temporizador);
            this.temporizador = null;
        }
    }

    /** Enciende o apaga el avance solo según las pausas, y dice cómo está (botón, lector de pantalla). */
    actualizar() {
        this.parar();
        const corre = this.corriendo();
        const manual = this.pausas.has("manual");
        const boton = this.el.querySelector(".o_dcasa_vitrina_pausa");
        if (boton) {
            boton.querySelector(".o_dcasa_vitrina_pausa_texto").textContent = manual ? "Reanudar" : "Pausar";
            boton.setAttribute("aria-label", manual ? "Reanudar el cambio automático de fotos" : "Pausar el cambio automático de fotos");
            boton.classList.toggle("is-pausado", manual);
        }
        // Mientras corre solo, el lector de pantalla no anuncia cada foto (cambian cada segundo); detenido, sí.
        this.el.querySelector(".o_dcasa_vitrina_fotos")?.setAttribute("aria-live", corre ? "off" : "polite");
        this.el.classList.toggle("is-corriendo", corre);
        if (corre) {
            this.programar();
        }
    }

    cambiarPausa(motivo, activa) {
        const habia = this.pausas.has(motivo);
        if (activa === habia) {
            return;
        }
        this.pausas[activa ? "add" : "delete"](motivo);
        this.actualizar();
    }

    programar() {
        this.parar();
        this.temporizador = setTimeout(() => this.siguienteSolo(), tiempoDeLaVitrina(this.el));
    }

    async siguienteSolo() {
        this.temporizador = null;
        await this.ir(this.actual + 1);
        // Si mientras llegaba la foto algo lo detuvo, no se vuelve a programar (actualizar() ya lo paró).
        if (this.corriendo()) {
            this.programar();
        }
    }

    // ------------------------------------------------------------------ cambiar de foto

    /** Muestra la foto `n` (da la vuelta en los extremos). Si aún no bajó, la espera un momento: nunca un hueco en blanco. */
    async ir(n) {
        const destino = ((n % this.total) + this.total) % this.total;
        if (destino === this.actual) {
            return;
        }
        const imagen = this.fotos[destino].querySelector("img");
        if (imagen && !imagen.complete) {
            imagen.loading = "eager";
            await Promise.race([
                new Promise((listo) => {
                    imagen.addEventListener("load", listo, { once: true });
                    imagen.addEventListener("error", listo, { once: true });
                }),
                new Promise((listo) => setTimeout(listo, ESPERA_FOTO)),
            ]);
        }
        this.fotos[this.actual]?.classList.remove("is-activa");
        this.fotos[this.actual]?.setAttribute("inert", "");
        this.fotos[destino].classList.add("is-activa");
        this.fotos[destino].removeAttribute("inert");
        this.puntos[this.actual]?.removeAttribute("aria-current");
        this.puntos[destino]?.setAttribute("aria-current", "true");
        this.actual = destino;
        // La que sigue se pide con tiempo (las de abajo del HTML nacen perezosas).
        const siguiente = this.fotos[(destino + 1) % this.total].querySelector("img");
        if (siguiente) {
            siguiente.loading = "eager";
        }
    }

    /** Un cambio hecho por la persona: el avance solo vuelve a contar desde cero. */
    async irPorPersona(n) {
        await this.ir(n);
        this.actualizar();
    }

    // ------------------------------------------------------------------ mandos

    alPausa() {
        this.cambiarPausa("manual", !this.pausas.has("manual"));
    }

    alPaso(ev) {
        this.irPorPersona(this.actual + (Number(ev.currentTarget.dataset.vitrina) || 1));
    }

    alPunto(ev) {
        this.irPorPersona(Number(ev.currentTarget.dataset.vitrina) || 0);
    }

    alTeclado(ev) {
        if (ev.key === "ArrowLeft" || ev.key === "ArrowRight") {
            ev.preventDefault();
            this.irPorPersona(this.actual + (ev.key === "ArrowRight" ? 1 : -1));
        }
    }

    // El puntero encima (solo el ratón: con el dedo no hay «encima») y el foco dentro detienen el avance.
    alEntrarPuntero(ev) {
        if (ev.pointerType === "mouse") {
            this.cambiarPausa("puntero", true);
        }
    }

    alSalirPuntero(ev) {
        if (ev.pointerType === "mouse") {
            this.cambiarPausa("puntero", false);
        }
    }

    alEntrarFoco() {
        this.cambiarPausa("foco", true);
    }

    alSalirFoco(ev) {
        if (!ev.currentTarget.contains(ev.relatedTarget)) {
            this.cambiarPausa("foco", false);
        }
    }

    alVisibilidad() {
        this.cambiarPausa("oculta", document.hidden);
    }

    // Deslizar con el dedo (o el lápiz): de lado pasa de foto; de arriba abajo sigue siendo desplazar la página.
    alTocar(ev) {
        if (ev.pointerType === "mouse") {
            return;
        }
        this.toque = { x: ev.clientX, y: ev.clientY };
    }

    alSoltar(ev) {
        const toque = this.toque;
        this.toque = null;
        if (!toque) {
            return;
        }
        const dx = ev.clientX - toque.x;
        const dy = ev.clientY - toque.y;
        if (Math.abs(dx) >= UMBRAL_DESLIZAR && Math.abs(dx) > Math.abs(dy) * 1.5) {
            this.irPorPersona(this.actual + (dx < 0 ? 1 : -1));
        }
    }

    alCancelar() {
        this.toque = null;
    }
}

/**
 * Lo que dura cada foto, en milisegundos, leído de `--vitrina-tiempo`: la plantilla lo escribe en el hero con los
 * segundos que Gerencia eligió en el panel (1 de fábrica; website_dcasa/models/portada.py) y las pruebas lo cambian
 * para acortarlo. Sin valor legible, el segundo de fábrica.
 */
export function tiempoDeLaVitrina(el) {
    const valor = getComputedStyle(el).getPropertyValue("--vitrina-tiempo").trim();
    const numero = parseFloat(valor);
    if (!numero || Number.isNaN(numero)) {
        return 1000;
    }
    return valor.endsWith("ms") ? numero : numero * 1000;
}

const interacciones = registry.category("public.interactions");
interacciones.add("website_dcasa.vitrina", DcasaVitrina);
