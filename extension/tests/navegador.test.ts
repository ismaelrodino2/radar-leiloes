import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { comWorkerAcordado, criarNavegadorChrome, fecharAbasEsquecidas } from "../src/navegador"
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

describe("comWorkerAcordado", () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  function montarRuntime() {
    const chamadas = { platformInfo: 0 }
    vi.stubGlobal("chrome", {
      runtime: {
        getPlatformInfo: async () => {
          chamadas.platformInfo += 1
          return { os: "win" }
        },
      },
    })
    return chamadas
  }

  it("chama a API do Chrome a cada 20 s enquanto a rodada roda, e para no fim", async () => {
    const chamadas = montarRuntime()
    let terminar: (v: string) => void = () => undefined
    const promessa = comWorkerAcordado(() => new Promise<string>((r) => (terminar = r)))
    await vi.advanceTimersByTimeAsync(45_000)
    expect(chamadas.platformInfo).toBe(2)
    terminar("fim")
    expect(await promessa).toBe("fim")
    await vi.advanceTimersByTimeAsync(60_000)
    expect(chamadas.platformInfo).toBe(2)
  })

  it("para também quando a rodada falha", async () => {
    const chamadas = montarRuntime()
    const promessa = comWorkerAcordado(async () => {
      await new Promise((r) => setTimeout(r, 25_000))
      throw new Error("falhou")
    })
    const checagem = expect(promessa).rejects.toThrow("falhou")
    await vi.advanceTimersByTimeAsync(25_000)
    await checagem
    await vi.advanceTimersByTimeAsync(60_000)
    expect(chamadas.platformInfo).toBe(1)
  })
})

describe("fecharAbasEsquecidas", () => {
  afterEach(() => vi.unstubAllGlobals())

  it("fecha só as abas da Caixa do grupo Radar", async () => {
    const removidas: number[][] = []
    const abasPorGrupo: Record<number, { id?: number; url?: string; pendingUrl?: string }[]> = {
      5: [
        { id: 1, url: CAIXA },
        { id: 2, url: "https://exemplo.com/" },
        { id: 3, url: "", pendingUrl: CAIXA },
        { url: CAIXA },
      ],
    }
    const consultas: unknown[] = []
    vi.stubGlobal("chrome", {
      tabGroups: {
        query: async (filtro: unknown) => {
          consultas.push(filtro)
          return [{ id: 5 }]
        },
      },
      tabs: {
        query: async ({ groupId }: { groupId: number }) => abasPorGrupo[groupId] ?? [],
        remove: async (ids: number[]) => void removidas.push(ids),
      },
    })
    expect(await fecharAbasEsquecidas()).toBe(2)
    expect(consultas).toEqual([{ title: "Radar" }])
    expect(removidas).toEqual([[1, 3]])
  })

  it("sem grupo Radar, não fecha nada", async () => {
    const removidas: number[][] = []
    vi.stubGlobal("chrome", {
      tabGroups: { query: async () => [] },
      tabs: { query: async () => [], remove: async (ids: number[]) => void removidas.push(ids) },
    })
    expect(await fecharAbasEsquecidas()).toBe(0)
    expect(removidas).toEqual([])
  })
})
