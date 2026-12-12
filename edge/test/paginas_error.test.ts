/** «No encontrado» y «Acceso no permitido» del borde: en español y con la marca; nada de «Not Found» ni «Forbidden». */
import { describe, expect, it } from "vitest";
import { filtrarAutomatizados } from "../src/bots";
import { respuestaNoExiste } from "../src/puerta";
import { respuestaNoEncontrada, respuestaProhibida } from "../src/paginas_error";

const PIDE_PAGINA = { headers: { Accept: "text/html" } };

describe("respuestas de error del borde en español", () => {
  it("404 para una persona: página con logo, marino y dorado", async () => {
    const res = respuestaNoEncontrada(new Request("https://midapty.example/x", PIDE_PAGINA), { NEGOCIO_NOMBRE: "Mi tienda" });
    const html = await res.text();
    expect(res.status).toBe(404);
    expect(res.headers.get("Content-Type")).toContain("text/html");
    expect(html).toContain("<h1>No encontramos esa página</h1>");
    expect(html).toContain("<title>No encontramos esa página · Mi tienda</title>");
    expect(html).toContain("<svg");
    expect(html).toContain("#C9A227");
    expect(html).toContain("font-family:Poppins");
    expect(html).not.toMatch(/Not Found|Forbidden/i);
  });

  it("403 para una persona: página en español", async () => {
    const res = respuestaProhibida(new Request("https://midapty.example/x", PIDE_PAGINA));
    const html = await res.text();
    expect(res.status).toBe(403);
    expect(html).toContain("<h1>No puedes entrar aquí</h1>");
    expect(html).not.toMatch(/Not Found|Forbidden/i);
  });

  it("a una máquina (sin HTML, o POST) una línea de texto en español", async () => {
    const a = respuestaNoEncontrada(new Request("https://midapty.example/x"));
    expect(await a.text()).toBe("No encontrado.\n");
    expect(a.headers.get("Content-Type")).toContain("text/plain");
    const b = respuestaProhibida(new Request("https://midapty.example/x", { method: "POST", ...PIDE_PAGINA }));
    expect(await b.text()).toBe("Acceso no permitido.\n");
    expect(a.headers.get("Cache-Control")).toBe("no-store");
  });

  it("la ruta del equipo que no existe (puerta) y el filtro de bots usan las mismas respuestas", async () => {
    expect(await respuestaNoExiste().text()).toBe("No encontrado.\n");
    const sondeo = await filtrarAutomatizados(new Request("https://midapty.example/.env"), new URL("https://midapty.example/.env"));
    expect(sondeo?.status).toBe(404);
    expect(await sondeo?.text()).toBe("No encontrado.\n");
    const escaner = await filtrarAutomatizados(
      new Request("https://midapty.example/", { headers: { "User-Agent": "sqlmap/1.7" } }),
      new URL("https://midapty.example/"),
    );
    expect(escaner?.status).toBe(403);
    expect(await escaner?.text()).toBe("Acceso no permitido.\n");
  });
});
