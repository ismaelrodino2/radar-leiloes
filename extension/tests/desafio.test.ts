import { describe, expect, it } from "vitest"
import { pareceDesafio, urlPermitida } from "../src/desafio"

const DETALHE = "https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel=1"

describe("pareceDesafio", () => {
  it.each([
    ["https://outro.site/x", "texto normal", true],
    ["https://validate.perfdrive.com/abc", "", true],
    [DETALHE, "Confirme que você é humano", true],
    [DETALHE, "Protegido por Radware", true],
    [DETALHE, "Resolva o CAPTCHA", true],
    [DETALHE, "Imóvel residencial em PORTO ALEGRE", false],
  ])("pareceDesafio(%s)", (url, texto, esperado) => expect(pareceDesafio(url, texto)).toBe(esperado))
})

describe("urlPermitida", () => {
  it.each([
    [DETALHE, true],
    ["https://venda-imoveis.caixa.gov.br/", true],
    ["http://venda-imoveis.caixa.gov.br/x", false],
    ["https://venda-imoveis.caixa.gov.br.evil.com/x", false],
    ["https://outro.site/x", false],
    ["", false],
  ])("urlPermitida(%s)", (url, esperado) => expect(urlPermitida(url)).toBe(esperado))
})
