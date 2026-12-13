import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { criarNavegadorChrome } from "../src/navegador"
import { carregou, leituraSemScript } from "../src/leitura"
import { TempoEsgotado } from "../src/tipos"

const CAIXA = "https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel=1"
const DESAFIO = "https://validate.perfdrive.com/abc"

describe("helpers puros", () => {
  it("carregou exige complete e URL real", () => {
    expect(carregou({ status: "complete", url: CAIXA })).toBe(true)
    expect(carregou({ status: "complete", url: "about:blank" })).toBe(false)
    expect(carregou({ status: "complete", url: "" })).toBe(false)
    expect(carregou({ status: "complete" })).toBe(false)
    expect(carregou({ status: "loading", url: CAIXA })).toBe(false)
  })
  it("leituraSemScript", () => {
    expect(leituraSemScript(DESAFIO)).toEqual({ urlFinal: DESAFIO, texto: "", links: [], imagens: [] })
  })
})

interface FakeAba {
  status?: string
  url?: string
}

function montarChrome(abas: FakeAba[], scripting: () => Promise<unknown>) {
  let i = 0
  const ouvintes: ((id: number, info: { status?: string }) => void)[] = []
  const chamadas = { remove: [] as number[], executeScript: 0 }
  const chromeFalso = {
    tabs: {
      create: async () => ({ id: 7 }),
      get: async () => abas[Math.min(i++, abas.length - 1)],
      group: async () => 1,
      remove: async (id: number) => void chamadas.remove.push(id),
      onUpdated: {
        addListener: (f: (id: number, info: { status?: string }) => void) => void ouvintes.push(f),
        removeListener: (f: (id: number, info: { status?: string }) => void) => {
          ouvintes.splice(ouvintes.indexOf(f), 1)
        },
      },
    },
    tabGroups: { query: async () => [], update: async () => undefined },
    scripting: {
      executeScript: async () => {
        chamadas.executeScript += 1
        return scripting()
      },
    },
  }
  vi.stubGlobal("chrome", chromeFalso)
  return { chamadas, ouvintes }
}

describe("criarNavegadorChrome", () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it("URL final fora da Caixa: não roda script e fecha a aba", async () => {
    const { chamadas } = montarChrome([{ status: "complete", url: DESAFIO }], async () => [])
    const leitura = await criarNavegadorChrome().lerPagina(CAIXA, 1000)
    expect(leitura).toEqual(leituraSemScript(DESAFIO))
    expect(chamadas.executeScript).toBe(0)
    expect(chamadas.remove).toEqual([7])
  })

  it("não lê o about:blank inicial: espera a navegação real", async () => {
    const abas: FakeAba[] = [
      { status: "complete", url: "about:blank" },
      { status: "complete", url: CAIXA },
    ]
    const { chamadas, ouvintes } = montarChrome(abas, async () => [
      { result: { urlFinal: CAIXA, texto: "ok", links: [], imagens: [] } },
    ])
    const promessa = criarNavegadorChrome().lerPagina(CAIXA, 1000)
    await vi.advanceTimersByTimeAsync(10)
    expect(chamadas.executeScript).toBe(0)
    ouvintes.forEach((f) => f(7, { status: "complete" }))
    const leitura = await promessa
    expect(leitura.texto).toBe("ok")
    expect(chamadas.remove).toEqual([7])
  })

  it("tempo esgotado: TempoEsgotado e fecha a aba", async () => {
    const { chamadas } = montarChrome([{ status: "loading", url: CAIXA }], async () => [])
    const promessa = criarNavegadorChrome().lerPagina(CAIXA, 1000)
    const checagem = expect(promessa).rejects.toBeInstanceOf(TempoEsgotado)
    await vi.advanceTimersByTimeAsync(1500)
    await checagem
    expect(chamadas.remove).toEqual([7])
  })

  it("erro do executeScript: propaga e fecha a aba", async () => {
    const { chamadas } = montarChrome([{ status: "complete", url: CAIXA }], async () => {
      throw new Error("Cannot access contents")
    })
    await expect(criarNavegadorChrome().lerPagina(CAIXA, 1000)).rejects.toThrow("Cannot access")
    expect(chamadas.remove).toEqual([7])
  })
})
