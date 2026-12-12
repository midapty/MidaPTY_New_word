/**
 * La marca del panel en el navegador: el logo y el nombre que muestran la barra superior y el menú del celular.
 *
 * Los manda el servidor en `session.dcasa_marca` (models/ir_http.py, Ajustes › Marca del panel). Sin logo propio vienen
 * vacíos y queda el de fábrica (el de MidaPTY).
 *
 * El NOMBRE no está escrito aquí: sale de una sola fuente, `NEGOCIO_NOMBRE` → la empresa (res.company). Sin nombre propio
 * en la marca del panel se usa el de la empresa activa, que es el mismo.
 */
import { session } from "@web/session";
import { user } from "@web/core/user";
import { patch } from "@web/core/utils/patch";
import { NavBar } from "@web/webclient/navbar/navbar";

export const LOGO_DE_FABRICA = "/dcasa_base/static/img/logo.png";
// El mismo logo en versión para fondo azul marino (letras blancas, fondo del mismo azul): el de la barra superior.
export const LOGO_NEGATIVO_DE_FABRICA = "/dcasa_base/static/img/logo-negativo.svg";
export const MONOGRAMA_NEGATIVO_DE_FABRICA = "/dcasa_base/static/img/monograma-negativo.svg";

export function logoDelPanel() {
    return session.dcasa_marca?.logo || LOGO_DE_FABRICA;
}

export function nombreDelPanel() {
    return session.dcasa_marca?.nombre || user.activeCompany?.name || "";
}

/** ¿La empresa subió su propio logo? Entonces va sobre una pastilla clara en la barra azul (no se sabe de qué color es). */
export function tieneLogoPropio() {
    return Boolean(session.dcasa_marca?.logo);
}

/** El logo para la barra superior (fondo oscuro): el de la empresa sobre pastilla, o el negativo de fábrica. */
export function logoParaBarraOscura() {
    return tieneLogoPropio() ? session.dcasa_marca.logo : LOGO_NEGATIVO_DE_FABRICA;
}

// El cajón del menú del celular es una plantilla de NavBar (web.NavBar.AppsMenu.Sidebar, ver xml/menu_celular.xml).
patch(NavBar.prototype, {
    get dcasaLogo() {
        return logoDelPanel();
    },
    get dcasaNombre() {
        return nombreDelPanel();
    },
});
