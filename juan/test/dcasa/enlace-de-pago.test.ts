/**
 * El enlace de pago que manda Juan (2026-12-31, pedido del dueño): `enlace_de_pago` de Odoo trae el enlace y su frase.
 *
 *   · si el modelo lo pidió, el enlace SIEMPRE le llega al cliente, aunque el modelo se olvide de escribirlo o lo cambie;
 *   · si dice «aquí tienes el enlace de pago» sin pedirlo, no sale así: se corrige;
 *   · si Odoo dice que no, no se inventa ninguno.
 */
import { describe, expect, it } from "vitest";
import { crearMundo } from "../helpers/mundo";
import { DEF_ENLACE_DE_PAGO, ENLACE_DE_PAGO, FRASE_DE_PAGO, HERRAMIENTAS_DE_PRUEBA } from "../helpers/odooFalso";
import { detectarEnlaceSinHerramienta, notaDeCorreccion } from "../../src/dcasa/salvaguardas";
import { conEnlaceDePago, RegistroDelTurno, tomarEnlaceDePago } from "../../src/motor/herramientas";

function mundo() {
  const m = crearMundo({});
  m.odoo.defs = [...HERRAMIENTAS_DE_PRUEBA, DEF_ENLACE_DE_PAGO];
  return m;
}
const salio = (m: ReturnType<typeof mundo>) => m.canal.ultimaSalida!.burbujas.join("\n");
const veces = (texto: string) => texto.split(ENLACE_DE_PAGO).length - 1;

describe("enlace_de_pago en el chat", () => {
  it("con la frase de Odoo: sale el enlace entero, una sola vez", async () => {
    const m = mundo();
    m.guion([{ llamadas: [{ nombre: "enlace_de_pago", args: {} }] }, { texto: FRASE_DE_PAGO }]);
    await m.conversar("¿cómo puedo pagar?");
    expect(m.odoo.de("enlace_de_pago")).toHaveLength(1);
    expect(veces(salio(m))).toBe(1);
    expect(salio(m)).toContain("3️⃣ Toca «Pagar $533.93»");
  });

  it("si el modelo lo pidió y no lo escribió, el sistema lo agrega", async () => {
    const m = mundo();
    m.guion([{ llamadas: [{ nombre: "enlace_de_pago", args: {} }] }, { texto: "¡Claro! Aquí tienes el enlace para pagar." }]);
    await m.conversar("quiero pagar");
    expect(veces(salio(m))).toBe(1);
  });

  it("si dice que lo manda sin haberlo pedido, se corrige y sale con el enlace de verdad", async () => {
    const m = mundo();
    m.guion([
      { texto: "¡Claro! Aquí tienes el enlace para pagar." },
      { llamadas: [{ nombre: "enlace_de_pago", args: {} }] },
      { texto: FRASE_DE_PAGO },
    ]);
    await m.conversar("quiero pagar");
    expect(veces(salio(m))).toBe(1);
  });

  it("si Odoo dice que no, no sale ningún enlace", async () => {
    const m = mundo();
    m.odoo.sinEnlaceDePago = true;
    m.guion([{ llamadas: [{ nombre: "enlace_de_pago", args: {} }] }, { llamadas: [{ nombre: "pasar_a_vendedora", args: { motivo: "quiere pagar" } }] }, { texto: "Una persona del equipo te atiende." }]);
    await m.conversar("quiero pagar");
    expect(salio(m)).not.toContain("http");
  });
});

describe("las piezas", () => {
  it("solo se anota un enlace https que la frase trae", () => {
    for (const malo of [null, { enviado: false, enlace: ENLACE_DE_PAGO, frase_para_el_cliente: FRASE_DE_PAGO }, { enviado: true, enlace: "javascript:x", frase_para_el_cliente: "javascript:x" }, { enviado: true, enlace: ENLACE_DE_PAGO, frase_para_el_cliente: "sin enlace" }]) {
      const reg = new RegistroDelTurno();
      tomarEnlaceDePago(malo, reg);
      expect(reg.enlaceDePago).toBeNull();
      expect(conEnlaceDePago("hola", reg)).toBe("hola");
    }
  });

  it("detecta decir que ahí va el enlace, no ofrecerlo ni hablar del que ya se mandó", () => {
    for (const t of ["Aquí tienes el enlace para pagar.", "Te mando el enlace de pago ahora mismo.", "Te dejo tu link para que pagues con Yappy.", "Puedes pagar en este enlace."]) expect(detectarEnlaceSinHerramienta(t), t).not.toEqual([]);
    for (const t of ["¿Te mando el enlace para pagar?", "Si quieres, te mando el enlace de pago.", "El enlace de pago que te mandé vence hoy.", "Aquí tienes el enlace para marcar tu casa.", `Aquí tienes el enlace para pagar: ${ENLACE_DE_PAGO}`]) expect(detectarEnlaceSinHerramienta(t), t).toEqual([]);
    expect(notaDeCorreccion([{ tipo: "enlace_sin_herramienta", detalle: "aqui tienes el enlace" }])).toMatch(/llama a enlace_de_pago/);
  });
});
