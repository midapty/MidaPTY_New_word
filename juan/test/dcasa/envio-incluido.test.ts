/** El envío por provincia que cotiza Odoo (2026-12-31): «ya va incluido en el precio» pasa solo si lo respalda la herramienta. */
import { describe, expect, it } from "vitest";
import { crearMundo } from "../helpers/mundo";
import { ENVIOS } from "../helpers/odooFalso";

const FRASE = ENVIOS.david.frase_para_el_cliente;

describe("el envío que ya va en el precio", () => {
  it("con el respaldo de cotizar_envio, la frase llega entera; sin consultarlo, no", async () => {
    const m = crearMundo({});
    m.guion([{ llamadas: [{ nombre: "cotizar_envio", args: { lugar: "David, Chiriquí" } }] }, { texto: FRASE }]);
    await m.conversar("¿cuánto es el envío a David?");
    expect(m.canal.ultimaSalida!.burbujas.join("\n")).toContain("ya va incluido en el precio");
    const sin = crearMundo({});
    sin.guion([{ texto: FRASE }, { texto: FRASE }, { texto: FRASE }]);
    await sin.conversar("¿cuánto es el envío a David?");
    expect(sin.canal.ultimaSalida!.burbujas.join("\n")).not.toContain("no pagas nada aparte");
  });
});
