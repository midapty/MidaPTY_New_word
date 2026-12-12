/**
 * Las páginas que sirve el borde por su cuenta (mientras Odoo arranca y la de la puerta del equipo) llevan la marca
 * del negocio (docs/MARCA_MIDAPTY.md, 2026-11-19): crema, letra navy, titulares como frase, el naranja solo de
 * relleno con letra navy encima, y nada del azul, del amarillo ni de las letras de la tienda.
 */
import { describe, expect, it } from "vitest";
import { respuestaArrancando } from "../src/arranque";
import { respuestaPuertaIncompleta, respuestaPuertaNoAbre } from "../src/puerta_aviso";

const DE_DCASA = /1340B1|FED00F|0B2160|0E2A6B|Anton|Oswald|text-transform:uppercase;letter-spacing:\.0/i;

function marcaDelNegocio(html: string) {
  expect(html).toContain("background:#FAFAFA");
  expect(html).toContain("color:#262626");
  expect(html).toContain("font-family:Montserrat");
  // El botón: naranja de relleno con letra navy, en pastilla.
  expect(html).toMatch(/background:#D4D4D4;color:#262626;font-weight:700/);
  expect(html).toContain("border-radius:999px");
  // El naranja nunca va de letra: «color:#D4D4D4» no aparece.
  expect(html).not.toMatch(/(^|[;{\s])color:#D4D4D4/i);
  expect(html).not.toMatch(DE_DCASA);
}

/** La paleta aprobada (docs/MARCA_MIDAPTY.md) en «Estamos abriendo la tienda» y las páginas 404/403 del borde. */
function marcaAprobada(html: string) {
  expect(html).toContain("#0F1E3D"); // marino
  expect(html).toContain("#C9A227"); // dorado
  expect(html).toContain("background:#F3E3A6;color:#0F1E3D;font-weight:700"); // botón: dorado claro, letra marino
  expect(html).toContain("font-family:Poppins");
  expect(html).toMatch(/@font-face\{font-family:Poppins;font-weight:700/);
  expect(html).toContain("<svg"); // el logo
  expect(html).toContain('aria-label="'); // con nombre accesible
  expect(html).toContain("prefers-reduced-motion");
  expect(html).not.toMatch(/Montserrat|#FAFAFA|#262626|#D4D4D4/);
  expect(html).not.toMatch(DE_DCASA);
  expect(html).not.toMatch(/fonts\.googleapis|https?:\/\/[^"' ]*\.(woff2?|ttf)/i); // sin Google Fonts ni letra de fuera
}

describe("marca del negocio en las páginas del borde", () => {
  it("la de «estamos abriendo la tienda» lleva logo, marino, dorado y Poppins", async () => {
    const res = respuestaArrancando(new Request("https://midapty.example/", { headers: { Accept: "text/html" } }));
    const html = await res.text();
    marcaAprobada(html);
    expect(res.status).toBe(503);
    expect(html).toContain("<h1>Estamos abriendo la tienda</h1>");
    expect(html).toContain('<meta http-equiv="refresh" content="15">');
    expect(html).toContain("<title>La tienda · Un momento</title>");
    expect(html).toContain('aria-label="La tienda"');
  });

  it("la de «estamos abriendo la tienda» dice el nombre del negocio y lo escapa", async () => {
    const res = respuestaArrancando(
      new Request("https://midapty.example/", { headers: { Accept: "text/html" } }), 20, { NEGOCIO_NOMBRE: 'Mi <b>"tienda"' },
    );
    const html = await res.text();
    expect(html).toContain("<title>Mi &lt;b&gt;&quot;tienda&quot; · Un momento</title>");
    expect(html).not.toContain("<b>");
  });

  it("a quien no pide HTML se le da texto en español", async () => {
    const res = respuestaArrancando(new Request("https://midapty.example/", { method: "POST" }));
    expect(await res.text()).toMatch(/está arrancando\. Vuelve a intentar/);
  });

  it("la de la puerta del equipo cuando no abre", async () => {
    const res = respuestaPuertaNoAbre(
      new Request("https://midapty.example/master"),
      { motivo: "sin token" },
      { ruta: "/master", modo: "1", entorno: "staging", ahora: () => 0, negocio: "Zeta" },
    );
    const html = await res.text();
    marcaDelNegocio(html);
    expect(html).toContain("<title>Zeta · Acceso del equipo</title>");
    expect(html).not.toMatch(/tommalo/i);
  });

  it("la de la puerta, sin nombre del negocio, no inventa uno", async () => {
    const res = respuestaPuertaNoAbre(
      new Request("https://x.example/master"),
      { motivo: "sin token" },
      { ruta: "/master", modo: "1", ahora: () => 0 },
    );
    expect(await res.text()).toContain("<title>Acceso del equipo</title>");
  });

  it("la de la puerta incompleta", async () => {
    const res = respuestaPuertaIncompleta(
      new Request("https://midapty.example/master"),
      { estado: "incompleta", modo: "0", faltan: ["DCASA_ACCESS_AUD"], ruta: "/master" },
      { entorno: "staging", ahora: () => 0 },
    );
    const html = await res.text();
    expect(html).toContain("background:#FAFAFA");
    expect(html).not.toMatch(DE_DCASA);
  });
});
