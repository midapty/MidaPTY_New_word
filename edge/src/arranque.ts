/**
 * Respuesta 503 «amable» mientras Odoo arranca o restaura la base desde R2 (I-07). Vive aparte de
 * handler.ts porque también la usa la caché de páginas (src/tienda/paginas.ts): una página guardada
 * cuyos estilos y JS no están en el borde se cambia por esta cuando Odoo no puede servirlos.
 */
import { POPPINS_BOLD_WOFF2, POPPINS_REGULAR_WOFF2 } from "./arranque_fuentes";
import { withSecurityHeaders } from "./routing";

/** Segundos que se le piden al navegador/cliente antes de reintentar. */
export const REINTENTO_SEGUNDOS = 15;

/**
 * El nombre del negocio sale de UNA sola fuente: `NEGOCIO_NOMBRE` (docker/negocio.env en la imagen y el mismo valor en
 * `vars` de wrangler.jsonc). Esta página sale sin Odoo, así que no puede leerlo del sitio: lo recibe de la variable.
 * Sin variable, un texto neutro: nunca un nombre escrito a mano.
 */
export const NOMBRE_NEUTRO = "La tienda";

export function nombreDelNegocio(env?: { NEGOCIO_NOMBRE?: string } | null): string {
  return (env?.NEGOCIO_NOMBRE ?? "").trim() || NOMBRE_NEUTRO;
}

/**
 * El WhatsApp de ventas: el número va en formato internacional, sin «+» (wa.me). PENDIENTE: todavía no hay WhatsApp
 * del negocio; vacío = la página sale sin el botón (no se inventa un número).
 */
export const WHATSAPP_WA_ME = "";

/**
 * En vez de un error pelado, una página corta que se recarga sola. Nunca se guarda en caché. A
 * quien no pide HTML (Brian, Telegram, JSON-RPC, POST) se le da texto.
 */
export function respuestaArrancando(
  request: Request,
  reintento = REINTENTO_SEGUNDOS,
  env?: { NEGOCIO_NOMBRE?: string } | null,
): Response {
  const empresa = nombreDelNegocio(env);
  const headers = new Headers({
    "Retry-After": String(reintento),
    "Cache-Control": "no-store",
    "X-Tienda-Estado": "arrancando",
  });
  const aceptaHtml = (request.headers.get("Accept") || "").includes("text/html");
  if (!aceptaHtml || request.method !== "GET") {
    headers.set("Content-Type", "text/plain; charset=utf-8");
    return withSecurityHeaders(
      new Response(`${empresa} está arrancando. Vuelve a intentar en ${reintento} segundos.\n`, { status: 503, headers }),
    );
  }
  headers.set("Content-Type", "text/html; charset=utf-8");
  return withSecurityHeaders(new Response(paginaArrancando(reintento, empresa), { status: 503, headers }));
}

/** El logo aprobado (docs/MARCA_MIDAPTY.md): monograma «M» dorado con destello, «Mida» marino y «PTY» dorado de texto. */
const LOGO_SVG = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="-4 -4 567.9 128.0" class="logo" role="img" aria-label="LOGO_ETIQUETA">
<g transform="scale(1.2000)"><path d="M16 80 V28 L50 62 L84 28 V80" fill="none" stroke="#C9A227" stroke-width="11" stroke-linecap="round" stroke-linejoin="round"/><path d="M88 2 L90.6 9.4 L98 12 L90.6 14.6 L88 22 L85.4 14.6 L78 12 L85.4 9.4 Z" fill="#C9A227"/></g>
<path fill="#0F1E3D" d="M226.27 26.21V93.6H209.86V53.18L194.78 93.6H181.54L166.37 53.09V93.6H149.95V26.21H169.34L188.26 72.86L206.98 26.21Z M234.54 25.63Q234.54 21.79 237.28 19.25Q240.02 16.7 244.34 16.7Q248.56 16.7 251.3 19.25Q254.03 21.79 254.03 25.63Q254.03 29.38 251.3 31.92Q248.56 34.46 244.34 34.46Q240.02 34.46 237.28 31.92Q234.54 29.38 234.54 25.63ZM252.5 40.03V93.6H236.08V40.03Z M282.75 39.26Q288.03 39.26 292.4 41.47Q296.77 43.68 299.26 47.42V22.56H315.68V93.6H299.26V85.92Q296.96 89.76 292.69 92.06Q288.42 94.37 282.75 94.37Q276.13 94.37 270.75 90.96Q265.38 87.55 262.26 81.26Q259.14 74.98 259.14 66.72Q259.14 58.46 262.26 52.22Q265.38 45.98 270.75 42.62Q276.13 39.26 282.75 39.26ZM287.55 53.57Q282.66 53.57 279.25 57.07Q275.84 60.58 275.84 66.72Q275.84 72.86 279.25 76.46Q282.66 80.06 287.55 80.06Q292.45 80.06 295.86 76.51Q299.26 72.96 299.26 66.82Q299.26 60.67 295.86 57.12Q292.45 53.57 287.55 53.57Z M345.94 39.26Q351.6 39.26 355.87 41.57Q360.14 43.87 362.45 47.62V40.03H378.86V93.6H362.45V86.02Q360.05 89.76 355.78 92.06Q351.5 94.37 345.84 94.37Q339.31 94.37 333.94 90.96Q328.56 87.55 325.44 81.26Q322.32 74.98 322.32 66.72Q322.32 58.46 325.44 52.22Q328.56 45.98 333.94 42.62Q339.31 39.26 345.94 39.26ZM350.74 53.57Q345.84 53.57 342.43 57.07Q339.02 60.58 339.02 66.72Q339.02 72.86 342.43 76.46Q345.84 80.06 350.74 80.06Q355.63 80.06 359.04 76.51Q362.45 72.96 362.45 66.82Q362.45 60.67 359.04 57.12Q355.63 53.57 350.74 53.57Z"/>
<path fill="#A8841C" d="M415.36 69.41H405.18V93.6H388.77V26.21H415.36Q423.42 26.21 428.99 28.99Q434.56 31.78 437.34 36.67Q440.13 41.57 440.13 47.9Q440.13 53.76 437.44 58.61Q434.75 63.46 429.18 66.43Q423.62 69.41 415.36 69.41ZM423.42 47.9Q423.42 43.87 421.12 41.66Q418.82 39.46 414.11 39.46H405.18V56.35H414.11Q418.82 56.35 421.12 54.14Q423.42 51.94 423.42 47.9Z M495.15 26.21V39.36H477.3V93.6H460.88V39.36H443.02V26.21Z M559.2 26.21 535.87 71.33V93.6H519.46V71.33L496.13 26.21H514.75L527.81 54.43L540.77 26.21Z"/>
</svg>`;

function paginaArrancando(reintento: number, empresa: string): string {
  return paginaMarca(empresa, {
    pestana: `${empresa} · Un momento`,
    titulo: "Estamos abriendo la tienda",
    cuerpo: `  <p>Dame un momento: la página se recarga sola en ${reintento} segundos.</p>
  <div class="barra" aria-hidden="true"><i></i></div>
${WHATSAPP_WA_ME ? `  <p>¿Tienes prisa?</p>
  <a href="https://wa.me/${WHATSAPP_WA_ME}">Escríbenos por WhatsApp</a>` : ""}`,
    recargarCada: reintento,
  });
}

export interface OpcionesPaginaMarca {
  pestana: string;
  titulo: string;
  /** HTML ya listo (los textos que lleve son fijos o ya escapados). */
  cuerpo: string;
  /** Segundos para que la página se recargue sola; sin valor, no se recarga. */
  recargarCada?: number;
}

/** La página corta con la marca que sirve el borde por su cuenta (arrancando, 404, 403): logo, marino y dorado, Poppins. */
export function paginaMarca(empresa: string, o: OpcionesPaginaMarca): string {
  // Marca aprobada (docs/MARCA_MIDAPTY.md): marino #0F1E3D (letra y fondo del logo), dorado #C9A227 (detalle), dorado
  // claro #F3E3A6 (botón, con letra marino: 12.8 de contraste) y Poppins (Bold en el titular, Regular en el texto),
  // incrustada en la página porque, mientras Odoo arranca, no hay de dónde bajar la letra (y sin Google Fonts). El
  // dorado nunca va de letra sobre blanco salvo el «PTY» del logo (#A8841C, 3.5: letra grande).
  return `<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
${o.recargarCada ? `<meta http-equiv="refresh" content="${o.recargarCada}">\n` : ""}
<meta name="robots" content="noindex">
<meta name="theme-color" content="#0F1E3D">
<title>${esc(o.pestana)}</title>
<style>
  @font-face{font-family:Poppins;font-weight:400;font-style:normal;font-display:swap;src:url(data:font/woff2;base64,${POPPINS_REGULAR_WOFF2}) format("woff2")}
  @font-face{font-family:Poppins;font-weight:700;font-style:normal;font-display:swap;src:url(data:font/woff2;base64,${POPPINS_BOLD_WOFF2}) format("woff2")}
  *{box-sizing:border-box}
  body{margin:0;background:#FFFFFF;color:#0F1E3D;font-family:Poppins,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
    min-height:100vh;display:flex;align-items:center;justify-content:center;padding:16px}
  main{max-width:440px;width:100%;text-align:center;background:#FFFFFF;border:1px solid #F3E3A6;border-top:6px solid #C9A227;
    border-radius:24px;padding:32px 24px 28px}
  .logo{display:block;width:min(260px,80%);height:auto;margin:0 auto 24px}
  h1{font-weight:700;color:#0F1E3D;font-size:1.75rem;line-height:1.2;letter-spacing:-.02em;margin:0 0 12px}
  p{line-height:1.6;margin:0 0 12px;color:#0F1E3D}
  .barra{height:6px;border-radius:999px;background:#F3E3A6;overflow:hidden;margin:20px auto 16px;max-width:260px}
  .barra i{display:block;height:100%;width:40%;border-radius:999px;background:#C9A227}
  @media (prefers-reduced-motion:no-preference){.barra i{animation:ir 1.6s ease-in-out infinite alternate}}
  @keyframes ir{from{margin-left:0}to{margin-left:60%}}
  a{display:inline-block;margin-top:8px;background:#F3E3A6;color:#0F1E3D;font-weight:700;text-decoration:none;
    padding:12px 24px;border-radius:999px;min-height:44px;box-sizing:border-box}
  a:focus-visible{outline:3px solid #0F1E3D;outline-offset:2px}
</style>
</head>
<body>
<main>
  ${LOGO_SVG.replace("LOGO_ETIQUETA", esc(empresa))}
  <h1>${esc(o.titulo)}</h1>
${o.cuerpo}
</main>
</body>
</html>
`;
}

function esc(texto: string): string {
  return texto.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c] as string);
}
