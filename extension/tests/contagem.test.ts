import { describe, expect, it, vi } from "vitest"
import { atualizarContagem, COR_BADGE, COR_DESAFIO, marcarDesafio, type Badge } from "../src/contagem"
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
