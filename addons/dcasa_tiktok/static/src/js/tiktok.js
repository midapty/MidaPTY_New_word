/**
 * Píxel de TikTok con consentimiento (docs/TIKTOK.md).
 *
 * El servidor escribe `data-tiktok-pixel="<id>"` solo si el píxel está encendido y esta página se puede medir
 * (`website._tiktok_html`). Sin ese atributo este archivo no hace nada. Con él, los eventos esperan en memoria hasta que
 * la persona acepta las cookies; si no acepta, se descartan y nunca se le pide nada a TikTok.
 *
 * Las compras las avisa el servidor cuando se pagan (models/venta.py): el navegador no sabe si el pedido se pagó.
 */
import { leerConsentimiento } from "@website_dcasa/js/analitica";

const URL_EVENTOS = "https://analytics.tiktok.com/i18n/pixel/events.js";
const METODOS = [
    "page", "track", "identify", "instances", "debug", "on", "off", "once", "ready", "alias", "group",
    "enableCookie", "disableCookie", "holdConsent", "revokeConsent", "grantConsent",
];

export const estado = { id: null, listo: false, rechazado: false, cola: [] };

export function rastrear(evento, datos = {}) {
    if (!estado.id || estado.rechazado) {
        return;
    }
    if (estado.listo) {
        window.ttq.track(evento, datos);
    } else {
        estado.cola.push([evento, datos]);
    }
}

/** El cargador estándar de TikTok: guarda las llamadas en una cola que `events.js` recoge al llegar. */
function instalarCargador(id) {
    window.TiktokAnalyticsObject = "ttq";
    const ttq = (window.ttq = window.ttq || []);
    ttq.methods = METODOS;
    ttq.setAndDefer = (objeto, metodo) => {
        objeto[metodo] = (...argumentos) => objeto.push([metodo, ...argumentos]);
    };
    for (const metodo of METODOS) {
        ttq.setAndDefer(ttq, metodo);
    }
    ttq.instance = (nombre) => {
        const instancia = ttq._i[nombre] || [];
        for (const metodo of METODOS) {
            ttq.setAndDefer(instancia, metodo);
        }
        return instancia;
    };
    ttq._i = { [id]: Object.assign([], { _u: URL_EVENTOS }) };
    ttq._t = { [id]: Date.now() };
    ttq._o = { [id]: {} };
    const direccion = `${URL_EVENTOS}?sdkid=${id}&lib=ttq`;
    const script = document.createElement("script");
    script.async = true;
    script.src = direccion;
    if (script.dataset.needCookiesApproval) {
        // El vigilante de terceros de Odoo lee la cookie del aviso, que se escribe DESPUÉS de «aceptar»: la persona ya
        // aceptó, así que se suelta igual que lo hace él (como en analitica.js).
        delete script.dataset.needCookiesApproval;
        delete script.dataset.nocookieSrc;
        script._src = direccion;
    }
    document.head.appendChild(script);
}

/** El clic del anuncio llega en la dirección. Se guarda, ya con permiso, para unirlo con la compra. */
function guardarClic() {
    const clic = new URLSearchParams(window.location.search).get("ttclid");
    if (clic && /^[\w.-]{1,600}$/.test(clic)) {
        const segura = window.location.protocol === "https:" ? "; Secure" : "";
        document.cookie = `ttclid=${clic}; Max-Age=${30 * 86400}; path=/; SameSite=Lax${segura}`;
    }
}

export function activar() {
    if (estado.listo || !estado.id || estado.rechazado) {
        return;
    }
    estado.listo = true;
    guardarClic();
    instalarCargador(estado.id);
    window.ttq.page();
    for (const [evento, datos] of estado.cola.splice(0)) {
        window.ttq.track(evento, datos);
    }
}

function borrarCookies() {
    const partes = window.location.hostname.split(".");
    const dominios = ["", ...partes.slice(0, -1).map((_parte, i) => `; domain=.${partes.slice(i).join(".")}`)];
    for (const nombre of ["_ttp", "_tt_enable_cookie", "ttclid"]) {
        for (const dominio of dominios) {
            document.cookie = `${nombre}=; Max-Age=0; path=/${dominio}`;
        }
    }
}

export function rechazar() {
    estado.rechazado = true;
    estado.cola.length = 0;
    if (estado.listo) {
        window.ttq.revokeConsent();
    }
    borrarCookies();
}

function producto(id, nombre, precio, cantidad) {
    return { content_id: String(id), content_type: "product", content_name: nombre, quantity: cantidad, price: precio };
}

function numero(valor) {
    return Number.parseFloat(valor) || 0;
}

function alAgregar(ev) {
    const items = Array.isArray(ev.detail) ? ev.detail : [];
    if (!items.length) {
        return;
    }
    const contents = items.map((i) => producto(i.item_id, i.item_name, numero(i.price), numero(i.quantity) || 1));
    const valor = contents.reduce((suma, i) => suma + i.price * i.quantity, 0);
    rastrear("AddToCart", { contents, value: Math.round(valor * 100) / 100, currency: items[0].currency });
}

/** «Agregar» de un clic de las tarjetas: un formulario normal, que no avisa con el evento del carrito. */
function alEnviar(ev) {
    const forma = ev.target?.closest?.('form[action="/dcasa/carrito/agregar"]');
    if (forma && !ev.defaultPrevented) {
        rastrear("AddToCart");
    }
}

/** El inicio del pago se cuenta en el botón: las páginas del pago muestran la dirección y no llevan el píxel. */
function alIrAPagar(ev) {
    if (ev.target?.closest?.('a[href*="/shop/checkout"]')) {
        rastrear("InitiateCheckout");
    }
}

function eventosDeLaPagina() {
    const nodo = document.getElementById("tiktok-producto");
    if (nodo) {
        const visto = JSON.parse(nodo.textContent);
        rastrear("ViewContent", {
            contents: [producto(visto.id, visto.nombre, visto.precio, 1)],
            value: visto.precio,
            currency: visto.moneda,
        });
    }
}

function iniciar() {
    const id = document.querySelector("[data-tiktok-pixel]")?.dataset.tiktokPixel;
    document.addEventListener("click", (ev) => {
        if (ev.target?.closest?.("a.o_dcasa_cookies_preferencias")) {
            borrarCookies();
        }
    }, true);
    if (!id || !/^[A-Z0-9]{15,25}$/.test(id) || estado.id) {
        return;
    }
    estado.id = id;
    const consentimiento = leerConsentimiento();
    if (consentimiento === false) {
        rechazar();
        return;
    }
    if (consentimiento) {
        activar();
    }
    document.addEventListener("optionalCookiesAccepted", activar);
    document.addEventListener("optionalCookiesDenied", rechazar);
    eventosDeLaPagina();
    document.addEventListener("click", alIrAPagar, true);
    // add_to_cart_event no burbujea: se escucha en la fase de captura.
    document.addEventListener("add_to_cart_event", alAgregar, true);
    document.addEventListener("submit", alEnviar);
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", iniciar, { once: true });
} else {
    iniciar();
}
