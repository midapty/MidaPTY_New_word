/**
 * Traído de la tienda hermana (2026-12-30): dijo un costo de envío que no era en una oración que ya no nombraba el envío, la cotización
 * quedó hecha y se le dijo que no se pudo, y el aviso al equipo («si») se perdió. Aquí, cada una de esas cosas.
 */
import { describe, expect, it } from "vitest";
import { detectarPromesas, type RespaldoDeEnvio } from "../../src/dcasa/salvaguardas";
import { OdooCliente } from "../../src/odoo/cliente";
import { crearMundo } from "../helpers/mundo";

const lugar = (normal: number): RespaldoDeEnvio => ({
  lugares: [{ nombres: ["escuela inventada", "san francisco"], normal, final: null, ahorro: null, gratis: false, condicional: false, minimo: null, compra: null, llevaItbms: false, cargos: [] }] as never,
  total: null,
});

describe("el costo del envío dicho en la oración que sigue", () => {
  const FRASES = [
    "El envío va a Escuela Inventada (San Francisco). El costo es $2.50 🙌🏻 ¿Qué producto te interesa hoy?",
    "El envío es para San Francisco. Son $2.50.",
    "El envío va a San Francisco. Tiene un costo de $2.50",
    "El envío va a San Francisco. 🙌🏻 Cuesta $2.50.",
    "El envío va a San Francisco. La tarifa es de $2.50.",
    "El envío va a San Francisco. Te sale en $2.50.",
  ];
  it("sin respaldo de la herramienta, no sale", () => {
    for (const f of FRASES) expect(detectarPromesas(f, new Set(), undefined), f).toContain("costo de entrega");
  });
  it("con otro precio en la herramienta, tampoco; con el suyo, sí", () => {
    for (const f of FRASES) {
      expect(detectarPromesas(f, new Set(), lugar(4)), f).toContain("costo de entrega");
      expect(detectarPromesas(f, new Set(), lugar(2.5)), f).toEqual([]);
    }
  });
  it("el precio de un producto o el total después de hablar del envío no se toca", () => {
    for (const f of [
      "Hacemos envíos a todo Panamá. El precio es $50.",
      "Te enviamos la caja a tu casa. El costo es $50.",
      "Hacemos envíos a tu casa. El costo de la caja es $50.",
      "Tu pedido lleva el envío a San Francisco. Son $44.",
      "El envío va a San Francisco. El total es $44.",
      "El envío va a San Francisco. Son $50 las cremas.",
    ]) expect(detectarPromesas(f, new Set(), undefined), f).not.toContain("costo de entrega");
  });
});

describe("cotizar se pide otra vez si Odoo no contestó", () => {
  const cliente = (respuestas: (Response | Error)[]) => {
    const rutas: string[] = [];
    const fetcher = {
      fetch: async (u: RequestInfo | URL) => {
        rutas.push(String(u));
        const r = respuestas.shift()!;
        if (r instanceof Error) throw r;
        return r;
      },
    };
    return { rutas, odoo: new OdooCliente(fetcher as never, "x", { dormir: async () => {} }) };
  };
  const bien = () => new Response(JSON.stringify({ ok: true, resultado: { creada: true } }), { status: 200 });
  it("una vez más, y con la segunda basta", async () => {
    const c = cliente([new Error("plazo vencido"), bien()]);
    expect(await c.odoo.herramienta("cotizar", {}, 1)).toMatchObject({ ok: true });
    expect(c.rutas).toHaveLength(2);
  });
  it("solo una vez más: si vuelve a fallar, es un fallo pasajero", async () => {
    const c = cliente([new Error("plazo vencido"), new Error("plazo vencido"), bien()]);
    expect(await c.odoo.herramienta("cotizar", {}, 1)).toMatchObject({ ok: false, transitorio: true });
    expect(c.rutas).toHaveLength(2);
  });
  it("las que podrían duplicar algo no se repiten", async () => {
    for (const nombre of ["crear_oportunidad", "agregar_envio", "anotar_conversacion", "pasar_a_vendedora"]) {
      const c = cliente([new Error("plazo vencido"), bien()]);
      expect(await c.odoo.herramienta(nombre, {}, 1), nombre).toMatchObject({ ok: false, transitorio: true });
      expect(c.rutas, nombre).toHaveLength(1);
    }
  });
  it("un «no» de Odoo no se repite", async () => {
    const c = cliente([new Response(JSON.stringify({ ok: false, error: "falta la variante" }), { status: 422 }), bien()]);
    expect(await c.odoo.herramienta("cotizar", {}, 1)).toMatchObject({ ok: false, rechazo: "falta la variante" });
    expect(c.rutas).toHaveLength(1);
  });
});

describe("si la cotización no sale, la venta no se pierde", () => {
  const cotizar = { llamadas: [{ nombre: "cotizar", args: { lineas: [{ codigo: "LAMP-001", cantidad: 1 }] } }] };
  const conCotizarCaido = (m: ReturnType<typeof crearMundo>) => {
    const original = m.odoo.herramienta.bind(m.odoo);
    m.odoo.herramienta = async (nombre, args, conv) => {
      if (nombre !== "cotizar") return original(nombre, args, conv);
      m.odoo.llamadas.push({ nombre, args, conversacion_id: conv });
      return { ok: false, error: "plazo vencido", transitorio: true };
    };
  };
  const pases = (m: ReturnType<typeof crearMundo>) => m.odoo.llamadas.filter((l) => l.nombre === "pasar_a_vendedora");

  it("Odoo no contestó: se le dice que quedó anotado y la conversación pasa a una persona", async () => {
    const m = crearMundo();
    conCotizarCaido(m);
    const guion = m.guion([cotizar, { texto: "Ya tengo anotada tu lámpara. Una vendedora te escribe por aquí con el total para pagar." }]);
    await m.conversar("sí, prepárame la lámpara");
    await m.pasar(2_000);
    expect(m.canal.textos.join("\n")).toContain("Ya tengo anotada tu lámpara");
    expect(pases(m)).toHaveLength(1);
    expect(String(pases(m)[0].args.motivo)).toContain("cotización");
    // Al modelo se le dijo que el pedido no se perdió (no «ofrécele una vendedora» a secas).
    expect(guion.prompts().at(-1)).toContain("Su pedido NO se perdió");
  });

  it("con la cotización hecha, nadie pasa la conversación", async () => {
    const m = crearMundo();
    m.guion([cotizar, { texto: "Listo, te la preparé." }]);
    await m.conversar("sí, prepárame la lámpara");
    await m.pasar(2_000);
    expect(pases(m)).toHaveLength(0);
  });
});

describe("el equipo se entera de qué contestó", () => {
  const buscarRaro = { llamadas: [{ nombre: "buscar_conocimiento", args: { consulta: "aceptan perros" } }] };
  it("un «si» llega con la pregunta que contestaba", async () => {
    const m = crearMundo();
    m.guion([{ texto: "¡Hola! ¿Quieres saber si puedes ir con tu perro a verla?" }, buscarRaro, { texto: "Ahorita no pude consultarlo. Eso te lo confirma una vendedora." }]);
    await m.conversar("quiero ir a ver la lámpara");
    await m.conversar("si");
    await m.pasar(2_000);
    expect(m.odoo.preguntasSinRespuesta).toHaveLength(1);
    const pregunta = String(m.odoo.preguntasSinRespuesta[0].pregunta);
    expect(pregunta).toContain("«si»");
    expect(pregunta).toContain("¿Quieres saber si puedes ir con tu perro a verla?");
    // Decir casi tal cual lo que se le manda decir cuando algo falla no es una fuga del prompt.
    expect(m.canal.textos.join("\n")).toContain("Ahorita no pude consultarlo");
  });
  it("lo que sí dice algo va tal cual", async () => {
    const m = crearMundo();
    m.guion([buscarRaro, { texto: "Eso te lo confirma una vendedora." }]);
    await m.conversar("¿aceptan perros en la tienda?");
    await m.pasar(2_000);
    expect(m.odoo.preguntasSinRespuesta[0].pregunta).toBe("¿aceptan perros en la tienda?");
  });
});
