// @vitest-environment jsdom
import { describe, expect, it } from "vitest"
import { lerDocumento } from "../src/navegador"

describe("lerDocumento", () => {
  it("guarda o JavaScript do botão que abre o PDF por onclick", () => {
    document.body.innerHTML = `
      <a href="#" onclick="abrirDocumento('/editais/EL00070326CPVEEX.PDF')">Baixar edital e anexos</a>
      <a href="https://leiloeiro-exemplo.com.br/lote/1">Dê seu lance</a>`
    const [botao, lance] = lerDocumento().links
    expect(botao?.onclick).toBe("abrirDocumento('/editais/EL00070326CPVEEX.PDF')")
    expect(lance).toEqual({ texto: "Dê seu lance", href: "https://leiloeiro-exemplo.com.br/lote/1" })
  })
})
