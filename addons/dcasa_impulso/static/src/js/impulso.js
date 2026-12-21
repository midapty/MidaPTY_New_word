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
        if (!this.boton) {
            return;
        }
        // Sale SOLO cuando el botón de la ficha ya no se ve (pedido del dueño, 2026-12-21: nunca dos «Agregar al
        // carrito» a la vez en pantalla). Al volver a ver el botón, la barra se esconde.
        this.copiarPrecio();
        this.el.hidden = false;
        if (!("IntersectionObserver" in window)) {
            this.el.classList.add("is-visible");
            return;
        }
        // El margen de arriba cuenta el menú fijo: un botón tapado por el menú ya no se ve.
        const observador = new IntersectionObserver(([entrada]) => {
            this.el.classList.toggle("is-visible", !entrada.isIntersecting);
        }, { rootMargin: "-110px 0px 0px 0px" });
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

// ---------------------------------------------------------------------------------------------------------------------
// Lo que cambia por visitante. La página anónima se guarda en el borde, así que esto se pide aparte (nunca guardado) y
// solo si la dueña encendió alguna de estas funciones (la marca .o_impulso_vivo). Todo sale de datos reales.
let promesaEstado = null;
function estadoImpulso() {
    if (!promesaEstado) {
        promesaEstado = fetch("/impulso/estado", { cache: "no-store", credentials: "same-origin" })
            .then((r) => r.json())
            .catch(() => null);
    }
    return promesaEstado;
}

const enCompra = () => /^\/shop\/(cart|checkout|address|payment|confirmation)/.test(location.pathname)
    || location.pathname.startsWith("/payment");

function crear(etiqueta, clase, html) {
    const nodo = document.createElement(etiqueta);
    nodo.className = clase;
    if (html) {
        nodo.innerHTML = html;
    }
    return nodo;
}

function texto(valor) {
    const d = document.createElement("div");
    d.textContent = valor;
    return d.innerHTML;
}

export class ImpulsoVivo extends Interaction {
    static selector = ".o_impulso_vivo";

    async start() {
        this.pide = this.el.dataset;
        const estado = await this.waitFor(estadoImpulso());
        if (!estado) {
            return;
        }
        if (this.pide.recordatorio && !enCompra()) {
            this.recordatorio(estado);
        }
        if (this.pide.popup && !enCompra()) {
            this.salida(estado);
        }
        if (this.pide.envio && estado.envio) {
            this.envioMini(estado.envio);
        }
    }

    /** «Dejaste cosas en tu carrito»: solo con un carrito de verdad y pasados los minutos que puso la dueña. */
    recordatorio(estado) {
        const c = estado.carrito;
        if (!c || !c.productos || c.minutos < c.minimo_recordatorio || sessionStorage.getItem("impulso-recordatorio")) {
            return;
        }
        const barra = crear("div", "o_impulso_recordatorio",
            `<span class="o_impulso_recordatorio_txt"><i class="fa fa-shopping-cart" aria-hidden="true"></i>
             Dejaste ${c.unidades} ${c.unidades === 1 ? "producto" : "productos"} en tu carrito (${texto(c.total)}).</span>
             <a class="btn btn-sm o_impulso_btn_franja" href="${c.url}">Terminar mi compra</a>
             <button type="button" class="o_impulso_recordatorio_cerrar" aria-label="Cerrar el recordatorio"><i class="fa fa-times" aria-hidden="true"></i></button>`);
        barra.setAttribute("role", "region");
        barra.setAttribute("aria-label", "Recordatorio de tu carrito");
        barra.querySelector("button").addEventListener("click", () => {
            sessionStorage.setItem("impulso-recordatorio", "1");
            barra.remove();
        });
        document.body.appendChild(barra);
        this.registerCleanup(() => barra.remove());
    }

    /** Aviso al salir (solo en pantalla con ratón, una vez por visita, y solo con algo real que decir). */
    salida(estado) {
        const oferta = estado.oferta;
        const c = estado.carrito;
        if (!(oferta || (c && c.productos)) || !window.matchMedia("(hover: hover) and (pointer: fine)").matches
            || sessionStorage.getItem("impulso-salida")) {
            return;
        }
        const alSalir = (ev) => {
            if (ev.clientY > 0 || ev.relatedTarget || sessionStorage.getItem("impulso-salida")) {
                return;
            }
            sessionStorage.setItem("impulso-salida", "1");
            document.removeEventListener("mouseout", alSalir);
            this.abrirSalida(estado);
        };
        document.addEventListener("mouseout", alSalir);
        this.registerCleanup(() => document.removeEventListener("mouseout", alSalir));
    }

    abrirSalida(estado) {
        const c = estado.carrito;
        const o = estado.oferta;
        const titulo = c && c.productos ? "Tu carrito te espera" : texto(o.texto);
        const cuerpo = c && c.productos
            ? `Tienes ${c.unidades} ${c.unidades === 1 ? "producto" : "productos"} (${texto(c.total)}).`
            : (o.fin_texto ? `Termina el ${texto(o.fin_texto)}.` : "");
        const url = c && c.productos ? c.url : o.url;
        const velo = crear("div", "o_impulso_salida_velo");
        const caja = crear("div", "o_impulso_salida",
            `<button type="button" class="o_impulso_salida_cerrar" aria-label="Cerrar"><i class="fa fa-times" aria-hidden="true"></i></button>
             <h2 id="impulso-salida-titulo">${titulo}</h2><p>${cuerpo}</p>
             <a class="btn btn-primary" href="${url}">${c && c.productos ? "Terminar mi compra" : "Ver la oferta"}</a>`);
        caja.setAttribute("role", "dialog");
        caja.setAttribute("aria-modal", "true");
        caja.setAttribute("aria-labelledby", "impulso-salida-titulo");
        velo.appendChild(caja);
        const cerrar = () => {
            velo.remove();
            document.removeEventListener("keydown", teclas);
        };
        const teclas = (ev) => ev.key === "Escape" && cerrar();
        velo.addEventListener("click", (ev) => ev.target === velo && cerrar());
        caja.querySelector("button").addEventListener("click", cerrar);
        document.addEventListener("keydown", teclas);
        document.body.appendChild(velo);
        caja.querySelector("a").focus();
        this.registerCleanup(cerrar);
    }

    /** La barra de envío gratis dentro del aviso que sale al agregar al carrito (mini-carrito de Odoo). */
    envioMini(envio) {
        const pintar = () => {
            const aviso = document.querySelector(".o_notification");
            if (!aviso || aviso.querySelector(".o_impulso_envio_mini")) {
                return;
            }
            const caja = crear("div", "o_impulso_envio_mini",
                `<p>${envio.logrado ? "Tu envío es gratis." : `Te faltan ${texto(envio.falta)} para el envío gratis.`}</p>
                 <div class="progress" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${envio.pct}">
                     <div class="progress-bar"></div></div>`);
            caja.querySelector(".progress-bar").style.width = `${envio.pct}%`; // por CSSOM: sin estilo en línea
            aviso.appendChild(caja);
        };
        // El mini-carrito aparece después de agregar: se vuelve a pedir el estado y se pinta cuando sale el aviso.
        const observador = new MutationObserver(async () => {
            if (document.querySelector(".o_notification") && !document.querySelector(".o_impulso_envio_mini")) {
                const nuevo = await fetch("/impulso/estado", { cache: "no-store", credentials: "same-origin" })
                    .then((r) => r.json()).catch(() => null);
                if (nuevo && nuevo.envio) {
                    envio = nuevo.envio;
                    pintar();
                }
            }
        });
        observador.observe(document.body, { childList: true, subtree: true });
        this.registerCleanup(() => observador.disconnect());
    }
}

const interacciones = registry.category("public.interactions");
interacciones.add("dcasa_impulso.vivo", ImpulsoVivo);
interacciones.add("dcasa_impulso.reloj", ImpulsoReloj);
interacciones.add("dcasa_impulso.anuncios", ImpulsoAnuncios);
interacciones.add("dcasa_impulso.volumen", ImpulsoVolumen);
interacciones.add("dcasa_impulso.barra_movil", ImpulsoBarraMovil);
