import { describe, expect, it, vi } from "vitest"
import {
  ALARME_CONTAGEM,
  atualizarContagem,
  COR_BADGE,
  COR_DESAFIO,
  garantirAlarmeContagem,
  marcarDesafio,
  type Badge,
} from "../src/contagem"
import type { Contagem } from "../src/tipos"

function badgeFalso(inicial = "") {
  const estado = { texto: inicial, cor: "" }
  const badge: Badge = {
    lerTexto: async () => estado.texto,
    porTexto: async (t) => {
      estado.texto = t
    },
    porCor: async (c) => {
      estado.cor = c
    },
  }
  return { estado, badge }
}

const contagem = (n: number): Contagem => ({ oportunidades_novas: n, melhor: null })

describe("atualizarContagem", () => {
  it("põe o número em verde quando há oportunidades", async () => {
    const { estado, badge } = badgeFalso()
    await atualizarContagem({ contarOportunidades: async () => contagem(3) }, badge)
    expect(estado.texto).toBe("3")
    expect(estado.cor).toBe("#059669")
    expect(COR_BADGE).toBe("#059669")
  })

  it("zero limpa o badge", async () => {
    const { estado, badge } = badgeFalso("5")
    await atualizarContagem({ contarOportunidades: async () => contagem(0) }, badge)
    expect(estado.texto).toBe("")
  })

  it("o ! do desafio vence: nem consulta a API", async () => {
    const { estado, badge } = badgeFalso("!")
    const contarOportunidades = vi.fn(async () => contagem(3))
    await atualizarContagem({ contarOportunidades }, badge)
    expect(contarOportunidades).not.toHaveBeenCalled()
    expect(estado.texto).toBe("!")
  })

  it("o ! que chega durante a consulta vence o número", async () => {
    const { estado, badge } = badgeFalso("")
    const api = {
      contarOportunidades: async () => {
        await marcarDesafio(badge) // a rodada terminou num desafio enquanto a API respondia
        return contagem(3)
      },
    }
    await atualizarContagem(api, badge)
    expect(estado.texto).toBe("!")
    expect(estado.cor).toBe(COR_DESAFIO)
  })

  it("o ! que chega durante uma consulta que falhou também fica", async () => {
    const { estado, badge } = badgeFalso("2")
    const api = {
      contarOportunidades: async (): Promise<Contagem> => {
        await marcarDesafio(badge)
        throw new Error("servidor do radar fora do ar")
      },
    }
    await atualizarContagem(api, badge)
    expect(estado.texto).toBe("!")
  })

  it("servidor fora do ar deixa o badge vazio sem lançar", async () => {
    const { estado, badge } = badgeFalso("4")
    const api = {
      contarOportunidades: async (): Promise<Contagem> => {
        throw new Error("servidor do radar fora do ar")
      },
    }
    await expect(atualizarContagem(api, badge)).resolves.toBeUndefined()
    expect(estado.texto).toBe("")
  })
})

describe("marcarDesafio", () => {
  it("põe o ! e tira o verde que um número anterior deixou", async () => {
    const { estado, badge } = badgeFalso("3")
    estado.cor = COR_BADGE
    await marcarDesafio(badge)
    expect(estado.texto).toBe("!")
    expect(estado.cor).toBe("#d90000")
    expect(estado.cor).not.toBe(COR_BADGE)
    expect(COR_DESAFIO).toBe("#d90000")
  })
})

describe("garantirAlarmeContagem", () => {
  it("cria o alarme de 30 minutos quando ele não existe", async () => {
    const alarmes = { get: vi.fn(async () => undefined), create: vi.fn(async () => {}) }
    await garantirAlarmeContagem(alarmes)
    expect(alarmes.get).toHaveBeenCalledWith(ALARME_CONTAGEM)
    expect(alarmes.create).toHaveBeenCalledWith(ALARME_CONTAGEM, { periodInMinutes: 30 })
  })

  it("não recria o alarme que já existe (recriar zeraria os 30 minutos)", async () => {
    const existente = { name: ALARME_CONTAGEM, scheduledTime: 0, periodInMinutes: 30 }
    const alarmes = { get: vi.fn(async () => existente), create: vi.fn(async () => {}) }
    await garantirAlarmeContagem(alarmes)
    expect(alarmes.create).not.toHaveBeenCalled()
  })
})
