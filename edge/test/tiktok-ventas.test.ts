import { describe, expect, it } from "vitest";

import { SECRETOS_PARA_ARRANCAR, variablesDelContenedor } from "../src/handler";

describe("TIKTOK_EVENTS_TOKEN (ventas hacia TikTok, docs/TIKTOK.md)", () => {
  it("llega al contenedor cuando existe; vacía no se pasa, y no impide arrancar", () => {
    expect(variablesDelContenedor({ TIKTOK_EVENTS_TOKEN: "clave-inventada" }).TIKTOK_EVENTS_TOKEN).toBe("clave-inventada");
    expect(variablesDelContenedor({ TIKTOK_EVENTS_TOKEN: "" })).not.toHaveProperty("TIKTOK_EVENTS_TOKEN");
    expect(SECRETOS_PARA_ARRANCAR).not.toContain("TIKTOK_EVENTS_TOKEN");
  });
});
