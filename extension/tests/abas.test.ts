import { afterEach, describe, expect, it, vi } from "vitest"
import { abrirPaginaDoRadar } from "../src/abas"

afterEach(() => vi.unstubAllGlobals())

describe("abrirPaginaDoRadar", () => {
  it("abre radar.html da extensão numa aba nova", async () => {
    const create = vi.fn(async () => ({}))
    vi.stubGlobal("chrome", {
      runtime: { getURL: (c: string) => `chrome-extension://id/${c}` },
      tabs: { create },
    })
    await abrirPaginaDoRadar()
    expect(create).toHaveBeenCalledWith({ url: "chrome-extension://id/radar.html" })
  })
})
