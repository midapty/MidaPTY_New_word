/**
 * Respuesta 503 «amable» mientras Odoo arranca o restaura la base desde R2 (I-07). Vive aparte de
 * handler.ts porque también la usa la caché de páginas (src/tienda/paginas.ts): una página guardada
 * cuyos estilos y JS no están en el borde se cambia por esta cuando Odoo no puede servirlos.
 */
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

function paginaArrancando(reintento: number, empresa: string): string {
  // Marca del negocio (docs/MARCA_MIDAPTY.md): neutra y provisional (grises), titular como frase en Montserrat 700 y el botón en
  // pastilla con letra oscura (el color de acento es relleno: nunca letra). Mientras Odoo arranca no hay quien sirva la
  // Montserrat del sitio: si el teléfono no la tiene, sale la letra del sistema.
  return `<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="${reintento}">
<meta name="robots" content="noindex">
<title>${empresa} · Un momento</title>
<style>
  body{margin:0;background:#FAFAFA;color:#262626;font-family:Montserrat,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
    min-height:100vh;display:flex;align-items:center;justify-content:center;padding:16px;box-sizing:border-box}
  main{max-width:420px;text-align:center}
  h1{font-weight:700;color:#262626;font-size:2rem;line-height:1.15;letter-spacing:-.03em;margin:0 0 12px}
  p{line-height:1.6;margin:0 0 12px;color:rgba(38, 38, 38,.7)}
  a{display:inline-block;margin-top:8px;background:#D4D4D4;color:#262626;font-weight:700;text-decoration:none;
    padding:12px 24px;border-radius:999px;min-height:44px;box-sizing:border-box}
  a:focus-visible{outline:2px solid #262626;outline-offset:2px}
</style>
</head>
<body>
<main>
  <h1>Estamos abriendo la tienda</h1>
  <p>Dame un momento: la página se recarga sola en ${reintento} segundos.</p>
${WHATSAPP_WA_ME ? `  <p>¿Tienes prisa?</p>
  <a href="https://wa.me/${WHATSAPP_WA_ME}">Escríbenos por WhatsApp</a>` : ""}
</main>
</body>
</html>
`;
}
