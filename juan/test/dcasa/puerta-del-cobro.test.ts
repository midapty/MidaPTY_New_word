/**
 * La puerta del cobro (2027-01-01): `enlace_de_pago` solo llega a Odoo si el cliente pidió pagar o dijo que sí cuando se le ofreció.
 * Si no, el motor no lo llama y el modelo recibe un «no» que le dice qué hacer. Las frases están escritas como escribe la gente, de tú, con
 * productos de belleza, hogar y salud. Un elemento con varias frases son varias burbujas seguidas.
 */
import { describe, expect, it } from "vitest";
import { conElTotalDelResumen, confirmaElResumen, permisoDeCobro, totalesDichos, yaDijoQueSi } from "../../src/dcasa/enlaces";
import { crearMundo } from "../helpers/mundo";
import { DEF_ENLACE_DE_PAGO, ENLACE_DE_PAGO, FRASE_DE_PAGO, HERRAMIENTAS_DE_PRUEBA } from "../helpers/odooFalso";

/** El resumen con su total y la pregunta de si está correcto. */
const RESUMEN =
  "Tu pedido S00031:\n• 1 × Crema hidratante facial: $18.50\n• Envío a domicilio: San Francisco: $3.50\n\n*Total: $22.00*\n\n¿Me confirmas que todo está correcto (producto, envío y total)?";
/** La oferta de pagar, después de la cotización. */
const OFERTA = "Listo, tu cotización S00031 va en el PDF. *Total: $22.00*. ¿Te mando el enlace para pagar?";
type Frase = string | string[];
const abre = (f: Frase, bot = RESUMEN, antes = false) => confirmaElResumen([f].flat(), bot) || permisoDeCobro([f].flat(), bot, antes).ok;

const NO_ES_UN_SI: Frase[] = [
  "dejame ver y te aviso", "deja q lo hable con mi esposa", "te escribo mas tardecita", "ahorita no tengo plata", "todavia no me pagan", "pago el viernes q es quincena",
  "cuanto demora en llegar?", "y el envio esta incluido?", "eso es por unidad o por caja?", "ta caro", "uy muy caro el envio", "no era la de 50 ml, era la de 100",
  "eran 2 sérums no uno", "me equivoque de direccion", "la direccion no es esa", "es en arraijan no en san francisco", "tienen de otra marca?",
  "y si compro dos me hacen descuento?", "si pero cuanto sale sin envio?", "ok y a que hora llegaria?", "ok deja preguntarle a mi mama", "si dejame revisar",
  "ok gracias luego te escribo", "ok lo voy a pensar", "lo pienso", "gracias", "gracias por la info", "muchas gracias por la información", "ah ok", "ya te hice el yappy", "ya te pague ayer",
  "acabo de yapearte", "ya te mande la captura", "listo ya transferi", "yo pago cuando me llegue", "solo pago contra entrega", "prefiero efectivo",
  "se puede pagar en efectivo al motorizado?", "me pueden dar numero de cuenta para ach?", "quien habla?", "esto es una estafa?", "son de confianza?",
  "donde estan ubicados?", "tienen local para ir a ver?", "ya no la quiero", "mejor cancelalo", "cancela eso porfa", "no gracias ya consegui", "ya compre en otro lado",
  "no me escriban mas", "numero equivocado", "yo no pedi eso", "jajaja", "??", "a", "hola", "buenas tardes tienen protector solar?", "cuantas capsulas trae el frasco?",
  "¿cuánto es?", "cuanto es?", "¿cuánto cuesta la freidora de aire?", "la almohada es de memory foam?", "no se si me sirva para piel grasa", "quiero agregar un tensiómetro",
  "agregame unas vitaminas", "cambiame la licuadora por la de 6 velocidades", "y para san miguelito cuanto es el envio?", "puede ser para el lunes?", "la quincena me la llevo",
  "para el 15 si dios quiere", "despues te confirmo", "te confirmo en la noche", "te confirmo mañana temprano", "no puedo confirmar ahora estoy trabajando",
  "estoy en el trabajo ahora", "no he podido ver el mensaje", "si me interesa pero ahorita no puedo", "si pero quita el envio que yo paso",
  "ok pero yo queria el juego de sabanas queen", "dale pero cambiame la direccion", "si, pero esa no es la direccion", "si pero me falta una crema", "ok pero esta mal el total",
  "👎", "🤔", "😂😂", "❤️", ["hola", "disculpa", "cuanto es q sale la crema?"], ["ok", "pero espera", "tengo q preguntarle a mi esposo"], ["si", "ah no espera", "era la de 100 ml"],
  ["ok", "cuantas trae cada caja"], ["si", "a que hora llega?"], "(nota de voz) hola mira yo quería saber si eso me lo pueden traer hoy mismo o cómo es",
  "(nota de voz) ay no mira eso me sale muy caro déjame y yo veo si consigo por acá", "mi esposo es el que paga, el te escribe", "no tengo yappy",
  "no me llego la foto", "q tal es la calidad?", "manda foto de la caja", "tienes promo?", "lo dejamos pa enero", "no me alcanza", "solo tengo 20 dolares ahorita",
  "me lo guardas hasta el sabado?", "apartamelo porfa", "cual es el total de dos?", "si claro, pero primero dime cuando llega", "ok, y si no me sirve me lo cambian?",
  "mandamelo por correo la cotizacion", "una pregunta", "sí, tengo una duda", "si todavia estoy decidiendo", "sigo viendo opciones", "no esta correcto", "incorrecto",
  "no, el nombre está mal", "nada olvidalo",
];
const EMPIEZA_COMO_UN_SI: Frase[] = [
  "no esta correcto", "no esta bien", "no es correcto", "no, no esta bien", "no esta bien el total", "no confirmo", "no estoy de acuerdo", "no me parece",
  "si pero no es ese tamaño", "ok pero no es en san francisco", "si pero la direccion es otra", "ok pero son dos", "si espera", "ok espera", "si un momento",
  "ok dame un momento", "si dejame ver", "ok dejame consultarlo", "si luego", "ok luego", "ok despues", "ok mas tarde", "ok yo te escribo",
  "ok yo te escribo cuando tenga la plata", "ok te aviso", "ok deja que cobre", "ok esta caro", "si esta caro", "esta bien gracias, voy a ver en otro lado",
  "esta bien, lo pienso", "ok lo hablo con mi esposo", "ok entonces no", "ok ya no",
];
const ACEPTA_O_PIDE_PAGAR: Frase[] = [
  "si", "sí", "sii", "siii todo bien", "sip", "si todo correcto", "si esta bien", "sí, está perfecto", "todo bien", "todo correcto", "correcto", "asi es", "ok", "okey",
  "oki", "ok perfecto", "dale", "dale pues", "claro", "claro que si", "perfecto", "perfecto gracias", "listo", "confirmo", "si confirmo", "esta bien", "ta bien",
  "de acuerdo", "va", "vale", "exacto", "eso es", "si porfa", "si por favor", "si gracias", "👍", "👌", "si 👍", "como pago", "cómo pago?", "como te pago",
  "como hago para pagar", "x donde pago", "donde pago", "a q numero hago el yappy", "pasame el yappy", "pásame el link", "mandame el link", "me mandas el link",
  "link", "el enlace?", "quiero pagar", "quiero pagar ya", "ya voy a pagar", "listo para pagar", "te pago ahora", "se puede pagar con yappy?", "puedo pagar con tarjeta?",
  "aceptan yappy?", "tarjeta", "yappy", "con yappy", "por yappy", "si y como pago?", "ok y como hago el pago?", "si, mandame el enlace", "si mandamelo", "mandalo",
  "adelante", "me lo llevo", "lo quiero", "si lo compro", ["si", "todo bien"], ["ok", "como pago?"], ["Hola", "si", "mandame el link"],
  "(nota de voz) sí todo está bien mándame para pagarte", "(nota de voz) ok perfecto entonces me mandas el enlace y yo te pago ahora", "cobrame de una vez",
];
const EL_ENLACE_NO_LE_SIRVE: Frase[] = [
  "ese link ya no sirve", "ya no me abre el link", "el link ya no funciona", "no me abre", "no me sirve el link", "sale error", "ya vencio", "mandame otro link",
  "no puedo pagar me sale error", "no me deja pagar", "perdi el link", "no se como pagar",
];
/** Lo que pidió el dueño en palabras: esto abre siempre que se le haya ofrecido pagar; esto nunca. */
const ABREN = ["sí", "dale", "ok", "cómo pago", "pásame el link", "quiero pagar", "yappy"];
const NO_ABREN = ["¿cuánto es?", "gracias", "lo pienso"];

describe("la puerta del cobro con frases de verdad", () => {
  it("lo que pidió el dueño: «sí», «dale», «ok», «cómo pago», «pásame el link», «quiero pagar», «yappy» abren; «¿cuánto es?», «gracias», «lo pienso» no", () => {
    for (const bot of [RESUMEN, OFERTA]) {
      for (const f of ABREN) expect(abre(f, bot), `${f} | ${bot}`).toBe(true);
      for (const f of NO_ABREN) expect(abre(f, bot), `${f} | ${bot}`).toBe(false);
    }
  });

  it("sin oferta de por medio, pedir pagar abre y un «sí» suelto no (se le pregunta, no se le cobra)", () => {
    for (const f of ["quiero pagar", "cómo pago", "pásame el link", "yappy", "¿con qué puedo pagar?"]) expect(abre(f, "Hola, ¿qué producto buscas?"), f).toBe(true);
    for (const f of ["sí", "ok", "dale", "gracias"]) expect(permisoDeCobro([f], "Hola, ¿qué producto buscas?", false), f).toEqual({ ok: false, por: "falta" });
    // «¿Quieres que te lo sume a la cotización?» se contesta con agregar_envio, no con el cobro.
    expect(abre("sí", "El envío a San Francisco es de $3.50. ¿Quieres que te lo sume a la cotización?")).toBe(false);
  });

  it("no se le cobra a quien no dijo que sí", () => {
    for (const bot of [RESUMEN, OFERTA]) for (const f of [...NO_ES_UN_SI, ...EMPIEZA_COMO_UN_SI]) expect(abre(f, bot), `${String(f)} | ${bot.slice(0, 20)}`).toBe(false);
  });

  it("a quien acepta o pide pagar se le da el enlace o, como mucho, se le pregunta: nunca se le trata como un no", () => {
    for (const bot of [RESUMEN, OFERTA]) {
      const preguntan = ACEPTA_O_PIDE_PAGAR.filter((f) => !abre(f, bot));
      for (const f of preguntan) expect(permisoDeCobro([f].flat(), bot, false), String(f)).toEqual({ ok: false, por: "falta" });
      expect(preguntan, bot.slice(0, 20)).toEqual([]);
    }
  });

  it("ya tenía su enlace y no le sirve, no le llegó o no sabe usarlo: se le da otra vez", () => {
    for (const f of EL_ENLACE_NO_LE_SIRVE) expect(abre(f, "Ahí puedes pagar tu pedido.", true), String(f)).toBe(true);
  });

  it("dice que ya pagó: no se le da el enlace (lo revisa una persona)", () => {
    for (const f of ["ya te pague", "ya pagué", "listo ya te hice el yappy", "acabo de pagar"]) expect(permisoDeCobro([f], OFERTA, true), f).toEqual({ ok: false, por: "ya_pago" });
  });

  it("si repite la pregunta sin el monto, su sí cuenta: vale el total del último resumen", () => {
    for (const q of ["El total ya incluye el envío. ¿Me confirmas que todo está correcto?", "¿Me confirmas que todo está correcto?"]) {
      expect(totalesDichos(conElTotalDelResumen(q, 22)), q).toEqual([22]);
      expect(confirmaElResumen(["si"], conElTotalDelResumen(q, 22)), q).toBe(true);
    }
    expect(conElTotalDelResumen("¿Te parece bien?", 22)).toBe("¿Te parece bien?");
    expect(abre("si", "Te armo el total de las dos cremas. ¿Te parece bien?")).toBe(false);
  });

  it("«ya había dicho que sí»: con el enlace ya mandado o un sí al último resumen; un resumen nuevo empieza de cero", () => {
    expect(yaDijoQueSi([{ rol: "bot", texto: FRASE_DE_PAGO }])).toBe(true);
    expect(yaDijoQueSi([{ rol: "bot", texto: RESUMEN }, { rol: "cliente", texto: "si" }])).toBe(true);
    expect(yaDijoQueSi([{ rol: "bot", texto: RESUMEN }, { rol: "cliente", texto: "si" }, { rol: "bot", texto: RESUMEN }])).toBe(false);
    expect(yaDijoQueSi([{ rol: "bot", texto: RESUMEN }, { rol: "cliente", texto: "lo pienso" }])).toBe(false);
  });
});

describe("la puerta en el motor", () => {
  function mundo() {
    const m = crearMundo({});
    m.odoo.defs = [...HERRAMIENTAS_DE_PRUEBA, DEF_ENLACE_DE_PAGO];
    return m;
  }
  const salio = (m: ReturnType<typeof mundo>) => m.canal.ultimaSalida!.burbujas.join("\n");

  it("sin su sí, el motor no le pide el enlace a Odoo y el modelo recibe qué hacer", async () => {
    const m = mundo();
    const g = m.guion([{ llamadas: [{ nombre: "enlace_de_pago", args: {} }] }, { texto: "¡Claro! ¿Qué producto te interesa?" }]);
    await m.conversar("hola, ¿cuánto es?");
    expect(m.odoo.de("enlace_de_pago")).toHaveLength(0);
    expect(salio(m)).not.toContain(ENLACE_DE_PAGO);
    expect(g.prompts().at(-1)).toContain("falta_su_si");
  });

  it("dijo que ya pagó: tampoco se le pide el enlace a Odoo", async () => {
    const m = mundo();
    m.guion([{ llamadas: [{ nombre: "enlace_de_pago", args: {} }] }, { texto: "¡Gracias! Una persona del equipo lo revisa." }]);
    await m.conversar("ya te hice el yappy");
    expect(m.odoo.de("enlace_de_pago")).toHaveLength(0);
    expect(salio(m)).not.toContain("http");
  });

  it("pide pagar: pasa y sale el enlace", async () => {
    const m = mundo();
    m.guion([{ llamadas: [{ nombre: "enlace_de_pago", args: {} }] }, { texto: FRASE_DE_PAGO }]);
    await m.conversar("pásame el link para pagar");
    expect(m.odoo.de("enlace_de_pago")).toHaveLength(1);
    expect(salio(m)).toContain(ENLACE_DE_PAGO);
  });

  it("le ofreció el enlace y dice «dale»: pasa", async () => {
    const m = mundo();
    m.guion([
      { texto: "Listo, tu cotización va en el PDF. ¿Te mando el enlace para pagar?" },
      { llamadas: [{ nombre: "enlace_de_pago", args: {} }] },
      { texto: FRASE_DE_PAGO },
    ]);
    await m.conversar("hazme la cotización de la crema");
    expect(m.odoo.de("enlace_de_pago")).toHaveLength(0);
    await m.conversar("dale");
    expect(m.odoo.de("enlace_de_pago")).toHaveLength(1);
    expect(salio(m)).toContain(ENLACE_DE_PAGO);
  });

  it("le ofreció el enlace y dice «lo pienso»: no pasa", async () => {
    const m = mundo();
    m.guion([
      { texto: "Listo, tu cotización va en el PDF. ¿Te mando el enlace para pagar?" },
      { llamadas: [{ nombre: "enlace_de_pago", args: {} }] },
      { texto: "¡Claro! Aquí estoy cuando quieras." },
    ]);
    await m.conversar("hazme la cotización de la crema");
    await m.conversar("lo pienso");
    expect(m.odoo.de("enlace_de_pago")).toHaveLength(0);
    expect(salio(m)).not.toContain("http");
  });
});

describe("el prompt y la puerta dicen lo mismo", () => {
  it("la pregunta que el prompt le pide hacer es una que la puerta reconoce: su «sí» abre", async () => {
    const { promptEstable } = await import("../../src/dcasa/prompt");
    const { CONFIG_POR_DEFECTO } = await import("../../src/config");
    const prompt = promptEstable(CONFIG_POR_DEFECTO);
    const pregunta = /«(¿Te mando el enlace para pagar\?)»/.exec(prompt)?.[1];
    expect(pregunta).toBeDefined();
    for (const f of ["sí", "dale", "ok"]) expect(abre(f, `Listo, va tu cotización. ${pregunta}`), f).toBe(true);
  });
});
