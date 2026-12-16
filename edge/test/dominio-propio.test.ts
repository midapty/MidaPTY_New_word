/**
 * El paso de producción a su dominio propio (docs/DOMINIO.md). El dominio NO va escrito en wrangler.jsonc: lo enciende la
 * variable DOMINIO_PROPIO del environment «production» de GitHub. Así el código se despliega antes de que el dominio exista
 * en Cloudflare y un despliegue nunca falla (ni deja a Odoo armando enlaces que no abren) por un dominio que todavía no es
 * de la cuenta.
 */
import { describe, expect, it } from "vitest";
import desplegar from "../../.github/workflows/desplegar.yml?raw";
import desplegarJuan from "../../.github/workflows/desplegar-juan.yml?raw";
import prepararConfig from "../../.github/scripts/preparar_config.mjs?raw";
import { forwardedHeaders, route } from "../src/routing";

const DOMINIO = "midapty.com";
const u = (ruta: string, anfitrion: string) => new URL(`https://${anfitrion}${ruta}`);

describe("el borde con el dominio propio como canónico", () => {
  it("www redirige al dominio (301 al leer, 308 al enviar) conservando ruta y consulta", () => {
    expect(route(u("/shop?x=1", `www.${DOMINIO}`), "GET", DOMINIO)).toEqual({
      kind: "redirect",
      location: `https://${DOMINIO}/shop?x=1`,
      status: 301,
    });
    expect(route(u("/payment/tilopay/webhook", `www.${DOMINIO}`), "POST", DOMINIO)).toMatchObject({ kind: "redirect", status: 308 });
  });

  it("el dominio y workers.dev se atienden igual: ninguno redirige (salud, respaldo, webhooks ya registrados)", () => {
    for (const anfitrion of [DOMINIO, "midapty.midapty.workers.dev"]) {
      expect(route(u("/shop", anfitrion), "GET", DOMINIO)).toMatchObject({ kind: "origin" });
      expect(route(u("/brian/telegram/abc", anfitrion), "POST", DOMINIO)).toMatchObject({ kind: "origin" });
      expect(route(u("/__edge/health", anfitrion), "GET", DOMINIO)).toEqual({ kind: "health" });
      expect(route(u("/__edge/respaldo", anfitrion), "POST", DOMINIO)).toEqual({ kind: "respaldo" });
    }
    // La salud también contesta en www (sirve para comprobar que el certificado de www ya está).
    expect(route(u("/__edge/health", `www.${DOMINIO}`), "GET", DOMINIO)).toEqual({ kind: "health" });
  });

  it("Odoo recibe el anfitrión por el que entró la visita (la sesión y los formularios funcionan en los dos)", () => {
    for (const anfitrion of [DOMINIO, "midapty.midapty.workers.dev"]) {
      expect(forwardedHeaders(new Request(`https://${anfitrion}/web/login`)).get("X-Forwarded-Host")).toBe(anfitrion);
    }
  });
});

describe("DOMINIO_PROPIO en el despliegue", () => {
  const indice = (texto: string) => {
    const i = desplegar.indexOf(texto);
    expect(i, texto).toBeGreaterThan(-1);
    return i;
  };

  it("llega del environment de GitHub, no del código", () => {
    expect(desplegar).toContain("DOMINIO_PROPIO: ${{ vars.DOMINIO_PROPIO }}");
    expect(prepararConfig).toContain("process.env.DOMINIO_PROPIO");
  });

  it("se comprueba la zona y el permiso ANTES del respaldo previo y de wrangler deploy, y solo en producción", () => {
    const comprobar = indice(".github/scripts/comprobar_dominio.sh");
    expect(comprobar).toBeLessThan(indice("- name: Respaldo previo (I-02)"));
    expect(comprobar).toBeLessThan(indice("- name: wrangler deploy (Worker + contenedor + secretos, en una operación)"));
    expect(desplegar).toContain("inputs.entorno == 'production' && vars.DOMINIO_PROPIO != ''");
  });

  it("el canónico es el dominio propio que la configuración sí lleva; si no hay, el de URL_SITIO", () => {
    expect(desplegar).toContain("DOMINIO_APLICADO: ${{ steps.config.outputs.dominio }}");
    const porDominio = indice('CANONICAL_HOST="$DOMINIO_APLICADO"');
    const porUrl = indice('CANONICAL_HOST="$anfitrion"');
    expect(porDominio).toBeLessThan(porUrl);
    expect(porUrl).toBeLessThan(indice("for name in CANONICAL_HOST"));
  });

  it("la salud del despliegue sigue por URL_SITIO; el dominio recién conectado solo se informa, no frena", () => {
    const salud = indice("run: .github/scripts/esperar_salud.sh");
    const informa = indice("- name: El dominio propio responde (solo informa)");
    expect(salud).toBeLessThan(informa);
    const paso = desplegar.slice(informa, indice("- name: Resumen (para volver atrás)"));
    expect(paso).not.toMatch(/exit 1/);
    expect(paso).toContain("::warning::");
  });

  it("la configuración agrega el dominio y su www como Custom Domains, deja workers.dev y vacía `routes` en los otros entornos", () => {
    expect(prepararConfig).toContain("({ pattern, custom_domain: true })");
    expect(prepararConfig).toContain("config.workers_dev = true");
    expect(prepararConfig).toMatch(/for \(const otro of Object\.values\(config\.env \?\? \{\}\)\) \{\s+otro\.routes = /);
    // Fuera de producción la variable se ignora: staging nunca se lleva el dominio.
    expect(prepararConfig).toContain("solo vale en «production»");
  });

  it("Juan toma la dirección del sitio de la misma variable al desplegarse a producción", () => {
    expect(desplegarJuan).toContain("DOMINIO_PROPIO: ${{ vars.DOMINIO_PROPIO }}");
    expect(desplegarJuan).toContain('--var "URL_SITIO:https://${DOMINIO_PROPIO}"');
  });
});
