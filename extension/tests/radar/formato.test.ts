import { describe, expect, it } from "vitest"
import {
  formatarData,
  formatarDia,
  formatarPercentual,
  formatarPercentualCurto,
  formatarPontos,
  formatarReais,
  formatarReaisCurto,
  linkSeguro,
  rotuloEstado,
  rotuloDesconto,
  rotuloMotivo,
  REGRAS_EM_ORDEM,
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

  it("formata pontos da nota com sinal (menos tipográfico)", () => {
    expect(formatarPontos(-3)).toBe("\u22123")
    expect(formatarPontos(2)).toBe("+2")
    expect(formatarPontos(0)).toBe("0")
  })

  it("formata só o dia de uma data e hora, no horário de Brasília", () => {
    expect(formatarDia("2026-12-13T02:00:00+00:00")).toBe("12/12/2026")
    expect(formatarDia("2026-12-13")).toBe("13/12/2026")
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
    expect(rotuloMotivo("estado")).toBe("estado fora da lista")
  })

  it("dá nome às regras de localização", () => {
    expect(rotuloRegra("lugar_evitado")).toBe("lugar que você evita")
    expect(rotuloMotivo("localizacao_fraca")).toBe("localização fraca")
  })

  it("dá nome à regra de terreno, como regra e como motivo", () => {
    expect(rotuloRegra("terreno")).toBe("terreno ou gleba")
    expect(rotuloMotivo("terreno")).toBe("terreno ou gleba")
    expect(REGRAS_EM_ORDEM).toContain("terreno")
  })

  it("link seguro ganha https só quando não tem esquema", () => {
    expect(linkSeguro("www.leiloeiro-exemplo.test/leilao")).toBe("https://www.leiloeiro-exemplo.test/leilao")
    expect(linkSeguro("www.x.com.br")).toBe("https://www.x.com.br/")
    expect(linkSeguro("www.x.com.br:8080/leilao")).toBe("https://www.x.com.br:8080/leilao")
    expect(linkSeguro("http://leiloeiro-exemplo.test/a")).toBe("http://leiloeiro-exemplo.test/a")
    expect(linkSeguro("HTTPS://leiloeiro-exemplo.test/a")).toBe("https://leiloeiro-exemplo.test/a")
  })

  it("link seguro recusa tudo que não é http ou https", () => {
    expect(linkSeguro("javascript:alert(1)")).toBeNull()
    expect(linkSeguro("javascript://%0aalert(1)")).toBeNull()
    expect(linkSeguro(" JavaScript:alert(1)")).toBeNull()
    expect(linkSeguro("data:text/html,<script>alert(1)</script>")).toBeNull()
    expect(linkSeguro("vbscript:msgbox(1)")).toBeNull()
    expect(linkSeguro("ftp://leiloeiro-exemplo.test")).toBeNull()
    expect(linkSeguro("")).toBeNull()
    expect(linkSeguro("http://")).toBeNull()
  })

  it("formata dinheiro curto", () => {
    expect(semNbsp(formatarReaisCurto("38400.00"))).toBe("R$ 38 mil")
    expect(formatarReaisCurto("700.00")).toBe(formatarReais("700.00"))
  })

  it("dinheiro curto nunca arredonda para cima (corta), com uma casa abaixo de 10", () => {
    const curto = (v: string) => semNbsp(formatarReaisCurto(v))
    expect(curto("999.00")).toBe("R$ 999,00")
    expect(curto("1000.00")).toBe("R$ 1 mil")
    expect(curto("1500.00")).toBe("R$ 1,5 mil")
    expect(curto("9999.00")).toBe("R$ 9,9 mil")
    expect(curto("9500.00")).toBe("R$ 9,5 mil")
    expect(curto("38400.00")).toBe("R$ 38 mil")
    expect(curto("38999.99")).toBe("R$ 38 mil")
    expect(curto("999999.00")).toBe("R$ 999 mil")
    expect(curto("1250000.00")).toBe("R$ 1,2 mi")
  })

  it("dinheiro curto negativo corta para longe do zero (nunca diminui uma falta)", () => {
    const curto = (v: string) => semNbsp(formatarReaisCurto(v))
    expect(curto("-1999.00")).toBe("-R$ 2 mil")
    expect(curto("-1500.00")).toBe("-R$ 1,5 mil")
    expect(curto("-38400.00")).toBe("-R$ 39 mil")
  })

  it("rotula o desconto, real ou sobre a avaliação", () => {
    expect(rotuloDesconto("48.00", "52.00")).toBe("desconto real 52,00%")
    expect(rotuloDesconto("48.00", null)).toBe("48,00% abaixo da avaliação")
  })
})

describe("formatarPercentualCurto", () => {
  it("tira casas decimais inúteis", () => {
    expect(formatarPercentualCurto("80.00")).toBe("80%")
    expect(formatarPercentualCurto("72.50")).toBe("72,5%")
    expect(formatarPercentualCurto("72.55")).toBe("72,55%")
    expect(formatarPercentualCurto("0.00")).toBe("0%")
  })
})
