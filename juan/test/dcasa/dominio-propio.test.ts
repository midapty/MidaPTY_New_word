/**
 * El paso de la tienda a su dominio propio (docs/DOMINIO.md): Juan acepta el dominio nuevo Y la dirección workers.dev a la vez, porque
 * Odoo y Juan no cambian en el mismo instante. Un enlace del propio sitio nunca se toma por ajeno, valga lo que valga `URL_SITIO`.
 */
import { describe, expect, it } from "vitest";
import { ORIGENES_DE_LA_TIENDA_POR_DEFECTO } from "../../src/config";
import { DOMINIOS_DEL_SITIO, enlacesAjenos, hostsPermitidos } from "../../src/dcasa/estricto";
import { hostsDelSitio } from "../../src/tienda/do";

const WORKERS = "https://midapty.midapty.workers.dev";
const DOMINIO = "https://midapty.com";

describe("Juan y el dominio propio de la tienda", () => {
  it("con URL_SITIO en workers.dev, un enlace del dominio propio es del sitio (y al revés)", () => {
    for (const urlSitio of [WORKERS, DOMINIO, undefined]) {
      const permitidos = hostsPermitidos(urlSitio, ...DOMINIOS_DEL_SITIO);
      const texto = "Mírala aquí: https://midapty.com/shop/cama-full-6220 o https://www.midapty.com/shop y https://midapty.midapty.workers.dev/shop/x";
      expect(enlacesAjenos(texto, permitidos)).toEqual([]);
    }
  });

  it("un dominio que solo se le parece sigue siendo ajeno", () => {
    const permitidos = hostsPermitidos(DOMINIO, ...DOMINIOS_DEL_SITIO);
    for (const ajeno of ["https://midapty.com.evil.example/shop", "https://evilmidapty.com/shop", "https://midapty.co/shop"]) {
      expect(enlacesAjenos(`Entra a ${ajeno}`, permitidos), ajeno).not.toEqual([]);
    }
  });

  it("el chat de la tienda acepta el dominio, su www y las direcciones workers.dev", () => {
    for (const origen of ["https://midapty.com", "https://www.midapty.com", WORKERS, "https://midapty-staging.midapty.workers.dev"]) {
      expect(ORIGENES_DE_LA_TIENDA_POR_DEFECTO).toContain(origen);
    }
    const hosts = hostsDelSitio({ URL_SITIO: WORKERS });
    for (const host of ["midapty.com", "www.midapty.com", "midapty.midapty.workers.dev"]) expect(hosts).toContain(host);
  });
});
