/**
 * Clientes de WhatsApp que no muestran su teléfono (2026-12-22): Meta manda un identificador (BSUID) en `from_user_id` y omite `from`,
 * `wa_id` y `recipient_id`. El mensaje no se pierde, la respuesta sale por `recipient` y sus cifras nunca se toman por un celular.
 */
import { describe, expect, it } from "vitest";
import type { Env } from "../../src/env";
import { clienteDelAviso, destinatario, esBsuid } from "../../src/canales/bsuid";
import { cuerpoDePlantilla } from "../../src/canales/plantillas";
import { crearWhatsappCloud } from "../../src/canales/whatsappCloud";
import { hmacHex } from "../../src/seguridad";

const SECRETO = "secreto-de-la-app-0123456789abcdef";
const IDENT = "PA.13491208655302741918";
const TELEFONO = "50760000001";
const TIENDA = "50760009999";
const env = { META_APP_SECRET: SECRETO, META_VERIFY_TOKEN: "v", WHATSAPP_CLOUD_TOKEN: "t", WHATSAPP_PHONE_NUMBER_ID: "109876543210" } as unknown as Env;

function nube(responder: (n: number, url: string) => Response = (n) => Response.json({ messages: [{ id: `wamid.OUT${n}` }] })) {
  const cuerpos: any[] = [];
  const urls: string[] = [];
  const f: typeof fetch = async (recurso, init) => {
    urls.push(String(recurso));
    cuerpos.push(init?.body ? JSON.parse(String(init.body)) : null);
    return responder(cuerpos.length - 1, String(recurso));
  };
  return { cuerpos, urls, adaptador: crearWhatsappCloud({ fetch: f, dormir: async () => {} }) };
}

async function recibir(value: object) {
  const crudo = JSON.stringify({ object: "whatsapp_business_account", entry: [{ id: "WABA", changes: [{ field: "messages", value }] }] });
  const req = new Request("https://juan.example/webhooks/whatsapp-cloud", { method: "POST", headers: { "x-hub-signature-256": `sha256=${await hmacHex(SECRETO, crudo)}` }, body: crudo });
  return nube().adaptador.recibir(req, env);
}

const contactos = [{ profile: { name: "Karen", username: "@karen" }, user_id: IDENT }];
const texto = (extra: object) => ({ from_user_id: IDENT, id: "wamid.1", timestamp: "1790000000", type: "text", text: { body: "Hola" }, ...extra });

describe("el identificador", () => {
  it("se reconoce por su forma y no se confunde con un teléfono", () => {
    for (const id of [IDENT, "US.ENT.11815799212886844830", `PA.${"a".repeat(128)}`]) expect(esBsuid(id)).toBe(true);
    for (const id of [TELEFONO, `+${TELEFONO}`, "PA.", "pa.123", "PA.12 3", `PA.${"a".repeat(129)}`, ""]) expect(esBsuid(id)).toBe(false);
    expect(destinatario(TELEFONO)).toEqual({ to: TELEFONO });
    expect(destinatario(IDENT)).toEqual({ recipient: IDENT });
  });

  it("el teléfono gana si viene; un valor mal formado no cuenta", () => {
    expect(clienteDelAviso(TELEFONO, IDENT)).toBe(TELEFONO);
    expect(clienteDelAviso(undefined, IDENT)).toBe(IDENT);
    expect(clienteDelAviso(undefined, "cualquier cosa")).toBeUndefined();
    expect(clienteDelAviso(123, { a: 1 })).toBeUndefined();
  });
});

describe("lo que llega sin teléfono", () => {
  it("el mensaje entra con el identificador y el nombre, sin celular", async () => {
    const r = await recibir({ contacts: contactos, messages: [texto({})] });
    expect(r.entrantes).toHaveLength(1);
    expect(r.entrantes[0]).toMatchObject({ canal: "whatsapp_cloud", id_externo: IDENT, nombre: "Karen", texto: "Hola", propio: false });
    expect(r.entrantes[0].celular).toBeUndefined();
  });

  it("si el teléfono viene, todo sigue igual: es la llave", async () => {
    const r = await recibir({ contacts: [{ ...contactos[0], wa_id: TELEFONO }], messages: [texto({ from: TELEFONO })] });
    expect(r.entrantes[0]).toMatchObject({ id_externo: TELEFONO, celular: TELEFONO, nombre: "Karen" });
  });

  it("la cita sabe si el citado lo mandó la tienda o el cliente", async () => {
    const cita = async (context: object) => (await recibir({ messages: [texto({ context })] })).entrantes[0].cita;
    expect(await cita({ from: TIENDA, id: "wamid.T" })).toEqual({ id: "wamid.T", deLaTienda: true });
    expect(await cita({ from_user_id: IDENT, id: "wamid.C" })).toEqual({ id: "wamid.C", deLaTienda: false });
  });

  it("el eco de la tienda, la reacción y las palomitas van a su conversación", async () => {
    const r = await recibir({
      message_echoes: [{ from: TIENDA, to_user_id: IDENT, id: "wamid.E", timestamp: "1790000001", type: "text", text: { body: "Sí hay" } }],
      messages: [{ from_user_id: IDENT, id: "wamid.R", timestamp: "1790000002", type: "reaction", reaction: { message_id: "wamid.E", emoji: "👍" } }],
      statuses: [{ id: "wamid.E", status: "read", timestamp: "1790000003", recipient_user_id: IDENT }],
    });
    expect(r.entrantes[0]).toMatchObject({ id_externo: IDENT, propio: true });
    expect(r.eventos).toMatchObject([{ tipo: "reaccion", id_externo: IDENT, emoji: "👍" }, { tipo: "estado", id_externo: IDENT, estado: "leido" }]);
  });
});

describe("lo que sale", () => {
  it("textos, archivos y el botón de ubicación van por `recipient`, nunca con `to`", async () => {
    const { cuerpos, adaptador } = nube();
    await adaptador.enviar("whatsapp_cloud", { para: IDENT, burbujas: ["Hola"], medios: [{ tipo: "imagen", url: "https://x/a.jpg" }, { tipo: "documento", url: "https://x/a.pdf" }], pedirUbicacion: "¿Dónde?" } as any, env);
    expect(cuerpos.map((c) => c.type)).toEqual(["text", "image", "document", "interactive"]);
    for (const c of cuerpos) {
      expect(c.recipient).toBe(IDENT);
      expect(c).not.toHaveProperty("to");
    }
  });

  it("la plantilla también; con teléfono sigue en `to`", () => {
    const p = { nombre: "saludo", idioma: "es", variables: [] };
    expect(cuerpoDePlantilla({ ...p, para: IDENT })).toMatchObject({ recipient: IDENT });
    expect(cuerpoDePlantilla({ ...p, para: IDENT })).not.toHaveProperty("to");
    expect(cuerpoDePlantilla({ ...p, para: TELEFONO })).toMatchObject({ to: TELEFONO });
  });

  it("131070: pide el control por el identificador, y un «no» no frena a los clientes con teléfono", async () => {
    const { cuerpos, urls, adaptador } = nube((_n, url) =>
      url.includes("thread_control") ? Response.json({ error: { code: 100 } }, { status: 400 }) : Response.json({ error: { code: 131070, message: "otra app" } }, { status: 400 }),
    );
    const enviar = (para: string) => adaptador.enviar("whatsapp_cloud", { para, burbujas: ["Hola"], medios: [] } as any, env);
    await expect(enviar(IDENT)).rejects.toThrow("131070");
    await expect(enviar(TELEFONO)).rejects.toThrow("131070");
    const pedidos = cuerpos.filter((_c, i) => urls[i].includes("thread_control"));
    expect(pedidos).toMatchObject([{ action: "take", recipient: IDENT }, { action: "take", to: TELEFONO }]);
    expect(pedidos[0]).not.toHaveProperty("to");
  });
});
