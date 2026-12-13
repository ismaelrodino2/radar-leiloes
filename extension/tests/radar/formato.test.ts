import { describe, expect, it } from "vitest"
import {
  formatarData,
  formatarPercentual,
  formatarReais,
  linkExterno,
  rotuloEstado,
  rotuloMotivo,
  rotuloRegra,
} from "../../src/radar/formato"

// Intl usa espaço inseparável entre "R$" e o número; os testes comparam com espaço comum.
const semNbsp = (s: string) => s.replace(/\u00a0/g, " ")

describe("formato", () => {
  it("formata dinheiro e percentual", () => {
    expect(semNbsp(formatarReais("150000.00"))).toBe("R$ 150.000,00")
    expect(formatarPercentual("20.00")).toBe("20,00%")
  })

  it("formata dinheiro negativo e zero", () => {
    expect(semNbsp(formatarReais("-1500.00"))).toBe("-R$ 1.500,00")
    expect(semNbsp(formatarReais("0.00"))).toBe("R$ 0,00")
  })

  it("formata data sem mexer no dia", () => {
    expect(formatarData("2026-12-12")).toBe("12/12/2026")
  })

  it("formata data e hora no horário de Brasília", () => {
    expect(formatarData("2027-02-01T10:00:00-03:00")).toBe("01/02/2027 10:00")
    expect(formatarData("2026-12-10T15:00:00+00:00")).toBe("10/12/2026 12:00")
  })

  it("dá nome aos estados", () => {
    expect(rotuloEstado("cabe_no_caixa")).toBe("Cabe no caixa")
    expect(rotuloEstado("verificado")).toBe("Verificado pelo radar")
    expect(rotuloEstado("red_flag")).toBe("Red flag")
    expect(rotuloEstado("nao_verificado")).toBe("Não verificado")
    expect(rotuloEstado("fora_do_funil")).toBe("Fora do funil")
    expect(rotuloEstado("saiu_da_lista")).toBe("Saiu da lista")
  })

  it("dá nome às regras e aos motivos", () => {
    expect(rotuloRegra("nao_aceita_financiamento")).toBe("não aceita financiamento")
    expect(rotuloRegra("ocupado")).toBe("ocupado")
    expect(rotuloMotivo("condominio_tributos")).toBe("condomínio e tributos")
    expect(rotuloMotivo("preço")).toBe("preço")
  })

  it("link externo ganha https só quando não tem esquema", () => {
    expect(linkExterno("www.leiloeiro-exemplo.test/leilao")).toBe("https://www.leiloeiro-exemplo.test/leilao")
    expect(linkExterno("http://leiloeiro-exemplo.test")).toBe("http://leiloeiro-exemplo.test")
    expect(linkExterno("HTTPS://leiloeiro-exemplo.test")).toBe("HTTPS://leiloeiro-exemplo.test")
  })
})
