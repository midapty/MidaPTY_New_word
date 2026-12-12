/**
 * Combo de campaña (un producto con una pieza de su lista a un precio de combo). Odoo agrega a la ficha del producto (ver_producto /
 * buscar_productos) la llave `combo_de_campana`, con su nombre, las piezas que entran, `precio_texto` («+ ITBMS») y `precio_con_itbms_texto`
 * (el total ya con el impuesto). Aquí se prueba que la guardia de salida trata bien esas cifras.
 */
import { describe, expect, it } from "vitest";
import { analizar, asegurarItbms } from "../../src/dcasa/salvaguardas";
import { procesarResultado, RegistroDelTurno } from "../../src/motor/herramientas";
import { crearMundo } from "../helpers/mundo";

const COMBO = {
  nombre: "Combo de Oferta de Reyes Magos",
  colchones: [
    { nombre: "Colchón Ortopédico Queen", codigo: "COL-Q-010", producto_id: 310, disponibilidad: "disponible" },
    { nombre: "Colchón Pillow Top Queen", codigo: "COL-Q-011", producto_id: 311, disponibilidad: "pocas" },
  ],
  precio_texto: "$159.99 + ITBMS",
  precio_con_itbms_texto: "$171.19",
  nota: "Precio de la cama con uno de estos colchones.",
};
const FICHA = { producto: { codigo: "CAMA-Q-001", nombre: "Cama Queen Milán", precio: 499, mas_itbms: true, disponibilidad: "disponible", combo_de_campana: COMBO } };

// Se quitó la prueba «la regla del combo de campaña está en el prompt» (cama + colchón) de Juan: esa regla del prompt es de D'Casa y no entró;
// el prompt de Juan no habla de combos de cama y colchón (esta tienda es de belleza, hogar y salud). Queda lo que sí vale para cualquier
// producto: la guardia deja pasar las cifras del combo que dio la herramienta y no inventa otras. La regla genérica del combo vive en el
// prompt de Andrés (test/tienda/combo-campana.test.ts).

describe("las cifras del combo pasan la guardia sin un «+ ITBMS» de más", () => {
  it("precio_con_itbms_texto respalda la cifra pero no es un precio «+ ITBMS»", () => {
    const reg = new RegistroDelTurno();
    procesarResultado(FICHA, reg, undefined);
    expect([...reg.preciosProducto]).toEqual(expect.arrayContaining([499, 159.99]));
    expect(reg.preciosProducto.has(171.19)).toBe(false);
    expect(reg.cifras.has(171.19)).toBe(true);
  });

  it("«$171.19 con ITBMS» no recibe otro «+ ITBMS», aunque la cifra fuera un precio de producto", () => {
    expect(asegurarItbms("Te queda en $171.19 con ITBMS.", new Set([171.19]))).toBe("Te queda en $171.19 con ITBMS.");
    expect(asegurarItbms("Te queda en $171.19 (ITBMS incluido).", new Set([171.19]))).toBe("Te queda en $171.19 (ITBMS incluido).");
    expect(asegurarItbms("Te queda en $171.19.", new Set([171.19]))).toBe("Te queda en $171.19 + ITBMS.");
  });

  it("la oferta del combo sale tal cual", () => {
    const reg = new RegistroDelTurno();
    procesarResultado(FICHA, reg, undefined);
    const texto = "Con colchón tenemos el Combo de Oferta de Reyes Magos: la cama con el Colchón Ortopédico Queen o el Pillow Top Queen a $159.99 + ITBMS ($171.19 con ITBMS).";
    const a = analizar(texto, { preciosProducto: reg.preciosProducto, cifrasConocidas: reg.cifras });
    expect(a.graves).toEqual([]);
    expect(a.limpio).toBe(texto);
  });

  it("de punta a punta: la ficha trae el combo y la respuesta sale con sus dos precios", async () => {
    const m = crearMundo();
    m.odoo.manejadores.ver_producto = () => FICHA;
    m.guion([
      { llamadas: [{ nombre: "ver_producto", args: { codigo: "CAMA-Q-001" } }] },
      { texto: "La Cama Queen Milán con colchón la tienes en el Combo de Oferta de Reyes Magos: $159.99 + ITBMS ($171.19 con ITBMS). ¿Cuál colchón te gusta?" },
    ]);
    await m.conversar("cuánto la cama queen milán con colchón?");
    expect(m.canal.textos.at(-1)).toBe("La Cama Queen Milán con colchón la tienes en el Combo de Oferta de Reyes Magos: $159.99 + ITBMS ($171.19 con ITBMS). ¿Cuál colchón te gusta?");
  });
});
