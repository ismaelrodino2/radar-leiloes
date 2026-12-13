import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { ligarLinkRadar } from "../src/linkRadar"

type Detalhe = { tabId: number; frameId: number; url: string }
type Ouvinte = (d: Detalhe) => void

function montarChrome() {
  const ouvintes: { evento: string; f: Ouvinte; filtro: unknown }[] = []
  const evento = (nome: string) => ({
    addListener: (f: Ouvinte, filtro: unknown) => void ouvintes.push({ evento: nome, f, filtro }),
  })
  const update = vi.fn(async () => ({}))
  vi.stubGlobal("chrome", {
    webNavigation: { onBeforeNavigate: evento("antes"), onErrorOccurred: evento("erro") },
    tabs: { update },
    runtime: { getURL: (p: string) => `chrome-extension://id-falso/${p}` },
  })
  return { ouvintes, update }
}

describe("link radar.localhost", () => {
  let chromeFalso: ReturnType<typeof montarChrome>
  beforeEach(() => {
    chromeFalso = montarChrome()
    ligarLinkRadar()
  })
  afterEach(() => vi.unstubAllGlobals())

  it("ouve só o host radar.localhost, antes de navegar e quando o pedido bloqueado falha", () => {
    expect(chromeFalso.ouvintes.map((o) => o.evento)).toEqual(["antes", "erro"])
    for (const o of chromeFalso.ouvintes) expect(o.filtro).toEqual({ url: [{ hostEquals: "radar.localhost" }] })
  })

  it("troca a aba pela página do Radar", () => {
    chromeFalso.ouvintes[0]!.f({ tabId: 5, frameId: 0, url: "http://radar.localhost/" })
    expect(chromeFalso.update).toHaveBeenCalledWith(5, { url: "chrome-extension://id-falso/radar.html" })
  })

  it("também troca quando o pedido chegou por redirecionamento", () => {
    chromeFalso.ouvintes[1]!.f({ tabId: 8, frameId: 0, url: "http://radar.localhost/" })
    expect(chromeFalso.update).toHaveBeenCalledWith(8, { url: "chrome-extension://id-falso/radar.html" })
  })

  it("ignora iframes e abas sem id (pré-carregamento)", () => {
    const f = chromeFalso.ouvintes[0]!.f
    f({ tabId: 5, frameId: 3, url: "http://radar.localhost/" })
    f({ tabId: -1, frameId: 0, url: "http://radar.localhost/" })
    expect(chromeFalso.update).not.toHaveBeenCalled()
  })

  it("não quebra o worker se a aba já foi fechada", async () => {
    chromeFalso.update.mockRejectedValueOnce(new Error("No tab with id: 5"))
    expect(() => chromeFalso.ouvintes[0]!.f({ tabId: 5, frameId: 0, url: "http://radar.localhost/" })).not.toThrow()
    await Promise.resolve()
  })
})
