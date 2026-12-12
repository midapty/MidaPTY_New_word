/**
 * Las respuestas «No encontrado» y «Acceso no permitido» que da el borde por su cuenta: en español y con la marca (antes
 * salían «Not Found» y «Forbidden», en inglés y sin nada más). A quien pide una página (GET con `Accept: text/html`) se
 * le da la página corta con el logo; a los demás (máquinas, JSON, POST) una línea de texto en español.
 */
import { nombreDelNegocio, paginaMarca } from "./arranque";

type Entorno = { NEGOCIO_NOMBRE?: string } | null | undefined;

const TEXTOS = {
  404: {
    titulo: "No encontramos esa página",
    texto: "Revisa la dirección o vuelve al inicio de la tienda.",
    plano: "No encontrado.",
  },
  403: {
    titulo: "No puedes entrar aquí",
    texto: "Esta página no está disponible para ti. Vuelve al inicio de la tienda.",
    plano: "Acceso no permitido.",
  },
} as const;

export function respuestaDeError(
  estado: 404 | 403,
  request?: Request | null,
  env?: Entorno,
  extra: Record<string, string> = { "Cache-Control": "no-store" },
): Response {
  const t = TEXTOS[estado];
  const headers = new Headers(extra);
  const aceptaHtml = (request?.headers.get("Accept") || "").includes("text/html");
  if (request && aceptaHtml && request.method === "GET") {
    const empresa = nombreDelNegocio(env);
    headers.set("Content-Type", "text/html; charset=utf-8");
    const html = paginaMarca(empresa, {
      pestana: `${t.titulo} · ${empresa}`,
      titulo: t.titulo,
      cuerpo: `  <p>${t.texto}</p>\n  <a href="/">Ir al inicio</a>`,
    });
    return new Response(html, { status: estado, headers });
  }
  headers.set("Content-Type", "text/plain; charset=utf-8");
  return new Response(`${t.plano}\n`, { status: estado, headers });
}

export const respuestaNoEncontrada = (request?: Request | null, env?: Entorno) => respuestaDeError(404, request, env);
export const respuestaProhibida = (request?: Request | null, env?: Entorno) => respuestaDeError(403, request, env);
