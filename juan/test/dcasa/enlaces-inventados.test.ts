/**
 * Lista cerrada de enlaces de pago y de compra (2027-01-01): Juan solo manda uno que devolvió una herramienta EN ESTE TURNO, exacto, o uno
 * de los oficiales fijos (el sitio y su tienda). Antes la guardia solo miraba el dominio, y solo en el Seguimiento de ventas: un
 * «…/checkout/S00209» o un «/mi-compra/…» inventado con el dominio propio salía. Un enlace inventado se quita y se corrige: si hay uno
 * bueno, va ese; si no, no se promete ninguno.
 */
import { describe, expect, it } from "vitest";
import { claveDeEnlace, clavesDeEnlacesEn, enlacesDeCobroInventados, enlacesEn, enlacesOficiales, nombresDelNegocio } from "../../src/dcasa/enlaces";
import { analizar, notaDeCorreccion, quitarGraves, type ContextoRevision } from "../../src/dcasa/salvaguardas";
import { crearMundo } from "../helpers/mundo";
import { DEF_ENLACE_DE_PAGO, ENLACE_DE_PAGO, FRASE_DE_PAGO, HERRAMIENTAS_DE_PRUEBA } from "../helpers/odooFalso";

const SITIO = "https://midapty.example";
const NOMBRES = nombresDelNegocio("MidaPTY", SITIO);
const OFICIALES = enlacesOficiales(SITIO);
const lista = (...extra: string[]) => new Set([...OFICIALES, ...extra.map((u) => claveDeEnlace(u)!)]);
const inventados = (t: string, l = lista()) => enlacesDeCobroInventados(t, l, NOMBRES);

describe("qué es un enlace de cobro inventado", () => {
  it("el nombre del negocio sale de la configuración, no de una lista fija", () => {
    expect(NOMBRES).toEqual(expect.arrayContaining(["midapty"]));
    expect(nombresDelNegocio("el equipo de Zeta Hogar", "https://zeta.example")).toEqual(expect.arrayContaining(["zetahogar", "zeta"]));
    // Con otro nombre, «midapty» ya no cuenta como del negocio.
    expect(enlacesEn("paga en midapty.xy", nombresDelNegocio("Zeta", "https://zeta.example"))).toEqual([]);
    expect(enlacesEn("paga en zeta.xy", nombresDelNegocio("Zeta", "https://zeta.example"))).toEqual(["zeta.xy"]);
  });

  it("con el dominio propio o sin él, con o sin «https://»: si no lo dio una herramienta, no sale", () => {
    for (const t of [
      "Paga aquí: https://midapty.example/checkout/S00209",
      "Tu enlace: https://midapty.com/mi-compra/7/abc123def456",
      "midapty.com/mi-compra/9/zz99",
      "Completa tu compra en www.midapty.com/shop/cart",
      "[Pagar](/checkout/S00209)",
      "Entra a /mi-compra/3/abcd para pagar.",
      "Puedes pagar con Yappy en pagos-midapty.com",
      "Puedes pagar en midapty.xy",
      "Paga en https://cobros.example/pay/123",
      "https://midapty.example/my/orders/31?access_token=abc",
    ])
      expect(inventados(t), t).not.toEqual([]);
  });

  it("el que devolvió la herramienta en este turno, exacto, sí sale; con otra firma no", () => {
    expect(inventados(FRASE_DE_PAGO, lista(ENLACE_DE_PAGO))).toEqual([]);
    expect(inventados(`Paga aquí: ${ENLACE_DE_PAGO}.`, lista(ENLACE_DE_PAGO))).toEqual([]);
    expect(inventados(`Paga aquí: ${ENLACE_DE_PAGO}x`, lista(ENLACE_DE_PAGO))).not.toEqual([]);
    expect(inventados(`Paga aquí: ${ENLACE_DE_PAGO.replace("/7/", "/8/")}`, lista(ENLACE_DE_PAGO))).not.toEqual([]);
  });

  it("de un resultado de herramienta se anota el enlace exacto, aunque venga dentro del JSON con su salto de línea", () => {
    const claves = clavesDeEnlacesEn({ enviado: true, enlace: ENLACE_DE_PAGO, frase_para_el_cliente: FRASE_DE_PAGO });
    expect(claves).toContain(claveDeEnlace(ENLACE_DE_PAGO));
    expect(claves.every((c) => !c.includes("\\"))).toBe(true);
  });

  it("lo que no es de cobro no se toca: la tienda, una ficha de producto, un correo, una cifra", () => {
    for (const t of [
      "Mira el catálogo en https://midapty.example/shop",
      "Puedes comprar en https://midapty.example",
      "La ficha está en https://midapty.example/shop/crema-hidratante-12",
      "Escríbenos a hola@midapty.com",
      "Cuesta $10.30 y trae 3.5 oz.",
      "Listo.Te lo confirmo.",
    ])
      expect(inventados(t), t).toEqual([]);
  });
});

describe("la guardia de salida", () => {
  const ctx = (claves = lista()): ContextoRevision => ({
    preciosProducto: new Set(),
    cifrasConocidas: new Set(),
    enlacesPermitidos: { claves, nombres: NOMBRES },
  });

  it("marca el enlace inventado y la nota le dice qué hacer", () => {
    const a = analizar("¡Listo! Paga aquí: https://midapty.example/checkout/S00209", ctx());
    expect(a.graves.map((g) => g.tipo)).toContain("enlace_inventado");
    expect(notaDeCorreccion(a.graves)).toMatch(/enlace_de_pago/);
    expect(quitarGraves(a.limpio, ctx())).not.toContain("checkout");
  });

  it("sin la llave no revisa (Sugerir y lo que escribe una persona siguen como antes)", () => {
    expect(analizar("Paga aquí: https://midapty.example/checkout/S00209", { preciosProducto: new Set(), cifrasConocidas: new Set() }).graves.map((g) => g.tipo)).not.toContain("enlace_inventado");
  });
});

describe("el enlace inventado en el motor", () => {
  function mundo() {
    const m = crearMundo({});
    m.odoo.defs = [...HERRAMIENTAS_DE_PRUEBA, DEF_ENLACE_DE_PAGO];
    return m;
  }
  const salio = (m: ReturnType<typeof mundo>) => m.canal.ultimaSalida!.burbujas.join("\n");

  it("lo inventa y lo repite tras la corrección: se quita, y no se le promete ningún enlace", async () => {
    const m = mundo();
    const malo = "¡Claro! Paga tu pedido aquí: https://midapty.example/checkout/S00209. Ahí mismo marcas tu casa en el enlace.";
    m.guion([{ texto: malo }, { texto: malo }]);
    await m.conversar("hola, ¿tienen protector solar?");
    expect(salio(m)).not.toMatch(/checkout|S00209/);
    expect(salio(m)).not.toMatch(/\benlace\b/i);
  });

  it("lo inventa con el dominio propio pero pidió el de verdad: sale el de la herramienta y no el inventado", async () => {
    const m = mundo();
    m.guion([{ llamadas: [{ nombre: "enlace_de_pago", args: {} }] }, { texto: "¡Listo! Paga aquí: https://midapty.com/mi-compra/9/inventado123" }, { texto: "¡Listo! Paga aquí: https://midapty.com/mi-compra/9/inventado123" }]);
    await m.conversar("quiero pagar");
    expect(salio(m)).toContain(ENLACE_DE_PAGO);
    expect(salio(m)).not.toContain("inventado123");
  });

  it("en la corrección lo arregla: sale el bueno", async () => {
    const m = mundo();
    m.guion([{ texto: "Paga aquí: https://midapty.example/checkout/S00209" }, { llamadas: [{ nombre: "enlace_de_pago", args: {} }] }, { texto: FRASE_DE_PAGO }]);
    await m.conversar("quiero pagar");
    expect(salio(m)).toContain(ENLACE_DE_PAGO);
    expect(salio(m)).not.toContain("checkout");
  });

  it("un seguimiento (sin herramientas) nunca lleva un enlace de pago", async () => {
    // Lo cubre la misma llave: el seguimiento revisa con la lista de los oficiales solos.
    expect(inventados("¿Sigues interesada? Paga aquí: https://midapty.example/mi-compra/1/zz")).not.toEqual([]);
  });
});
