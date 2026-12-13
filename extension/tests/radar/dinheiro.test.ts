import { describe, expect, it } from "vitest"
import { dinheiroParaEditar, lerDinheiro, MENSAGEM_DINHEIRO, MENSAGEM_DINHEIRO_VAZIO } from "../../src/radar/dinheiro"

describe("lerDinheiro", () => {
  it.each([
    ["30000", "30000"],
    ["30.000", "30000"],
    ["30.000,50", "30000.50"],
    ["30000,5", "30000.5"],
    ["1.234.567,89", "1234567.89"],
    ["0,99", "0.99"],
    ["250.000", "250000"],
    ["  30.000,00 ", "30000.00"],
  ])("aceita %s do jeito brasileiro", (texto, valor) => {
    expect(lerDinheiro(texto)).toEqual({ ok: true, valor })
  })

  it.each(["2.5", "30.00", "1,234.56", "30,000", "30.0000", "3.0000", "30,", "30,123", "1.23.456", "R$ 30", "-5", "abc", "30.000.00", ".500", "1e5"])(
    "recusa %s",
    (texto) => {
      expect(lerDinheiro(texto)).toEqual({ ok: false, erro: MENSAGEM_DINHEIRO })
    },
  )

  it("campo vazio pede um valor", () => {
    expect(lerDinheiro("   ")).toEqual({ ok: false, erro: MENSAGEM_DINHEIRO_VAZIO })
  })

  it("a mensagem ensina o formato", () => {
    expect(MENSAGEM_DINHEIRO).toBe("use vírgula para os centavos, ex.: 30.000,00")
  })
})

describe("dinheiroParaEditar", () => {
  it("põe o valor da API no formato que o campo aceita", () => {
    expect(dinheiroParaEditar("30000.00")).toBe("30.000,00")
    expect(dinheiroParaEditar("1234567.5")).toBe("1.234.567,50")
    expect(dinheiroParaEditar("0.00")).toBe("0,00")
  })

  it("o que ele devolve volta igual pelo leitor", () => {
    expect(lerDinheiro(dinheiroParaEditar("250000.00"))).toEqual({ ok: true, valor: "250000.00" })
  })
})
