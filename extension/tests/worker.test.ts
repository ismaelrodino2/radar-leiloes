import { executarRodada } from "../src/rodada"
import { comWorkerAcordado } from "../src/navegador"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

// O worker liga tudo no topo do módulo; o teste troca o chrome e os módulos com I/O por dublês e o
// importa de novo a cada caso.

vi.mock("../src/config", () => ({ lerConfiguracao: vi.fn(async () => ({ url: "http://x", token: "t" })) }))
vi.mock("../src/api", () => ({ criarApiRadar: vi.fn(() => ({ contarOportunidades: contarOportunidades })) }))
vi.mock("../src/linkRadar", () => ({ ligarLinkRadar: vi.fn() }))
vi.mock("../src/estadoRodada", () => ({ limparRodadaObsoleta: vi.fn(async () => {}) }))
vi.mock("../src/navegador", () => ({
  comWorkerAcordado: vi.fn(),
  criarNavegadorChrome: vi.fn(),
  fecharAbasEsquecidas: vi.fn(async () => 0),
}))
vi.mock("../src/rodada", () => ({ executarRodada: vi.fn() }))

const contarOportunidades = vi.fn(async () => ({ oportunidades_novas: 2, melhor: null }))

type Ouvinte = (...args: unknown[]) => void

function montarChrome(alarmeExistente: boolean) {
  const ouvintes: Record<string, Ouvinte[]> = {}
  const evento = (nome: string) => ({ addListener: (f: Ouvinte) => void (ouvintes[nome] ??= []).push(f) })
  const create = vi.fn(async () => {})
  vi.stubGlobal("chrome", {
    action: {
      getBadgeText: vi.fn(async () => ""),
      setBadgeText: vi.fn(async () => {}),
      setBadgeBackgroundColor: vi.fn(async () => {}),
    },
    alarms: {
      get: vi.fn(async () => (alarmeExistente ? { name: "contagem", scheduledTime: 0, periodInMinutes: 30 } : undefined)),
      create,
      onAlarm: evento("alarme"),
    },
    runtime: { onMessage: evento("mensagem"), onStartup: evento("subiu"), onInstalled: evento("instalou") },
    storage: { session: { set: vi.fn(async () => {}) } },
  })
  return { ouvintes, create }
}

async function carregarWorker(alarmeExistente = true) {
  const chromeFalso = montarChrome(alarmeExistente)
  vi.resetModules()
  await import("../src/worker")
  await vi.waitFor(() => expect(chrome.alarms.get).toHaveBeenCalled())
  return chromeFalso
}

const disparar = async (fs: Ouvinte[] | undefined, ...args: unknown[]) => {
  for (const f of fs ?? []) f(...args)
  await new Promise((r) => setTimeout(r, 0))
}

describe("worker: contagem do ícone", () => {
  beforeEach(() => contarOportunidades.mockClear())
  afterEach(() => vi.unstubAllGlobals())

  it("acordar não recria o alarme que já existe nem conta sozinho", async () => {
    const { create } = await carregarWorker(true)
    await new Promise((r) => setTimeout(r, 0))
    expect(create).not.toHaveBeenCalled()
    expect(contarOportunidades).not.toHaveBeenCalled()
  })

  it("sem o alarme (navegador reiniciou), cria de novo", async () => {
    const { create } = await carregarWorker(false)
    await vi.waitFor(() => expect(create).toHaveBeenCalledWith("contagem", { periodInMinutes: 30 }))
  })

  it("o alarme conta uma vez só", async () => {
    const { ouvintes } = await carregarWorker()
    await disparar(ouvintes.alarme, { name: "contagem" })
    await vi.waitFor(() => expect(contarOportunidades).toHaveBeenCalledTimes(1))
    await new Promise((r) => setTimeout(r, 10))
    expect(contarOportunidades).toHaveBeenCalledTimes(1)
  })

  it("o pedido da página conta uma vez só", async () => {
    const { ouvintes } = await carregarWorker()
    await disparar(ouvintes.mensagem, { tipo: "contagem" })
    await vi.waitFor(() => expect(contarOportunidades).toHaveBeenCalledTimes(1))
    await new Promise((r) => setTimeout(r, 10))
    expect(contarOportunidades).toHaveBeenCalledTimes(1)
  })

  it("conta quando o navegador sobe e quando a extensão é instalada ou atualizada", async () => {
    const { ouvintes } = await carregarWorker()
    await disparar(ouvintes.subiu)
    await vi.waitFor(() => expect(contarOportunidades).toHaveBeenCalledTimes(1))
    await disparar(ouvintes.instalou, { reason: "update" })
    await vi.waitFor(() => expect(contarOportunidades).toHaveBeenCalledTimes(2))
  })

  it("fim da rodada com erro também conta", async () => {
    vi.mocked(comWorkerAcordado).mockImplementation(async (f) => f())
    vi.mocked(executarRodada).mockRejectedValue(new Error("caiu"))
    const { ouvintes } = await carregarWorker()
    await disparar(ouvintes.mensagem, { tipo: "iniciar" })
    await vi.waitFor(() => expect(contarOportunidades).toHaveBeenCalledTimes(1))
  })
})
