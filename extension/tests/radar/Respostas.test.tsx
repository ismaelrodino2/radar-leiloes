import { cleanup, render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"
import type { DetalheImovel } from "../../src/radar/api"
import { Respostas } from "../../src/radar/telas/Respostas"
import { DETALHE, LOCALIZACAO_FRACA } from "./dados"

function mostrar(d: DetalheImovel, aoAnotarValor = vi.fn()) {
  render(<Respostas d={d} aoAnotarValor={aoAnotarValor} />)
  return aoAnotarValor
}

/** O cartão de uma resposta, pelo título. */
function cartao(nome: string) {
  return screen.getByRole("region", { name: nome })
}

const NAO_ACEITA = {
  regra: "nao_aceita_financiamento" as const,
  fonte: "página da Caixa",
  nota: "não aceita financiamento habitacional",
}

describe("Respostas", () => {
  it("as 4 respostas aparecem nesta ordem", () => {
    mostrar(DETALHE)
    expect(screen.getAllByRole("region").map((r) => r.getAttribute("aria-label"))).toEqual([
      "Localização",
      "Vale mesmo?",
      "Entrada",
      "Financiamento",
    ])
  })

  it("nenhum cartão é verde", () => {
    const casos: DetalheImovel[] = [
      DETALHE,
      { ...DETALHE, localizacao: LOCALIZACAO_FRACA, valor_mercado: "200000.00", desconto_real: "25.00" },
      { ...DETALHE, so_pela_folga: true, sobra: "-1500.00", aceita_financiamento: false, red_flags: [NAO_ACEITA] },
    ]
    for (const d of casos) {
      const { container, unmount } = render(<Respostas d={d} aoAnotarValor={vi.fn()} />)
      const elementos = [container, ...container.querySelectorAll("*")]
      expect(elementos.filter((e) => /marca|green|emerald/.test(e.getAttribute("class") ?? ""))).toEqual([])
      unmount()
    }
  })

  it("sem nota mostra só o texto da precisão", () => {
    mostrar(DETALHE)
    const loc = cartao("Localização")
    expect(within(loc).getByText("Localização ainda não medida.")).toBeInTheDocument()
    expect(loc).toHaveTextContent(/^Localização\s*Localização ainda não medida\.$/)
    expect(loc.textContent).not.toMatch(/0/)
    expect(loc.textContent).not.toMatch(/nota/i)
  })

  it("localização fraca em vermelho e provisória", () => {
    mostrar({ ...DETALHE, localizacao: LOCALIZACAO_FRACA })
    const loc = within(cartao("Localização"))
    expect(loc.getByText("−3")).toHaveClass("text-destructive")
    expect(loc.getByText("localização fraca")).toHaveClass("text-destructive")
    expect(loc.getByText("provisória")).toBeInTheDocument()
    expect(loc.getByText("Endereço achado pelo número.")).toBeInTheDocument()
  })

  it("nota boa, calibrada, sem vermelho e sem provisória", () => {
    const localizacao = { ...LOCALIZACAO_FRACA, nota: 6, fraca: false, aviso_calibracao: null }
    mostrar({ ...DETALHE, localizacao })
    const loc = cartao("Localização")
    expect(within(loc).getByText("+6")).not.toHaveClass("text-destructive")
    expect(within(loc).queryByText("localização fraca")).toBeNull()
    expect(within(loc).queryByText("provisória")).toBeNull()
    expect(loc.querySelector(".text-destructive")).toBeNull()
  })

  it("com valor de mercado mostra o desconto real e o valor anotado", () => {
    mostrar({ ...DETALHE, valor_mercado: "200000.00", desconto_real: "25.00" })
    const vale = within(cartao("Vale mesmo?"))
    expect(vale.getByText("desconto real 25,00%")).toBeInTheDocument()
    expect(vale.getByText(/^sobre o valor de mercado que você anotou \(R\$\s200\.000,00\)$/)).toBeInTheDocument()
    expect(vale.getByText("20,00% abaixo da avaliação")).toBeInTheDocument()
    expect(vale.queryByRole("button", { name: "anotar o valor de mercado" })).toBeNull()
  })

  it("sem valor de mercado oferece anotar e chama aoAnotarValor", async () => {
    const aoAnotarValor = mostrar(DETALHE)
    const vale = within(cartao("Vale mesmo?"))
    expect(vale.getByText("20,00%")).toBeInTheDocument()
    expect(vale.getByText("sobre a avaliação do banco")).toBeInTheDocument()
    expect(vale.queryByText(/desconto real/)).toBeNull()
    await userEvent.click(vale.getByRole("button", { name: "anotar o valor de mercado" }))
    expect(aoAnotarValor).toHaveBeenCalledTimes(1)
  })

  it("entrada mostra o caixa necessário e a sobra", () => {
    mostrar(DETALHE)
    const entrada = within(cartao("Entrada"))
    expect(entrada.getByText(/^R\$\s60\.300,00$/)).toBeInTheDocument()
    expect(entrada.getByText("sobra no seu caixa")).toBeInTheDocument()
    expect(entrada.getByText(/^R\$\s700,00$/)).not.toHaveClass("text-destructive")
    expect(entrada.queryByText("cabe só pela folga")).toBeNull()
  })

  it("sobra negativa vira falta no seu caixa, sem sinal e neutra", () => {
    mostrar({ ...DETALHE, sobra: "-8084.41", so_pela_folga: false })
    const entrada = within(cartao("Entrada"))
    expect(entrada.getByText("falta no seu caixa")).toBeInTheDocument()
    expect(entrada.queryByText("sobra no seu caixa")).toBeNull()
    expect(entrada.getByText(/^R\$\s8\.084,41$/)).not.toHaveClass("text-destructive")
    expect(entrada.queryByText(/-|\u2212/)).toBeNull()
  })

  it("localização parcial mostra parcial ao lado da nota", () => {
    const localizacao = { ...LOCALIZACAO_FRACA, nota: 2, fraca: false, parcial: true }
    mostrar({ ...DETALHE, localizacao })
    expect(within(cartao("Localização")).getByText("parcial")).toBeInTheDocument()
    cleanup()
    mostrar({ ...DETALHE, localizacao: { ...localizacao, parcial: false } })
    expect(within(cartao("Localização")).queryByText("parcial")).toBeNull()
  })

  it("cabe só pela folga aparece em vermelho na Entrada", () => {
    mostrar({ ...DETALHE, sobra: "-1500.00", so_pela_folga: true })
    const entrada = within(cartao("Entrada"))
    expect(entrada.getByText("cabe só pela folga")).toHaveClass("text-destructive")
    expect(entrada.getByText(/1\.500,00/)).toHaveClass("text-destructive")
  })

  it("financiamento vermelho só com a regra nos red flags ou alertas", () => {
    const vermelho = (d: DetalheImovel) => {
      const { unmount } = render(<Respostas d={d} aoAnotarValor={vi.fn()} />)
      const fin = cartao("Financiamento")
      const resultado = {
        texto: within(fin).getByText(/aceita$/).textContent,
        vermelho: fin.classList.contains("text-destructive") && fin.classList.contains("border-destructive"),
        algumVermelho: fin.matches("[class*='destructive']") || fin.querySelector("[class*='destructive']") !== null,
      }
      unmount()
      return resultado
    }
    const naoAceita = { ...DETALHE, aceita_financiamento: false }
    expect(vermelho({ ...naoAceita, red_flags: [NAO_ACEITA] })).toMatchObject({ texto: "não aceita", vermelho: true })
    expect(vermelho({ ...naoAceita, alertas: ["nao_aceita_financiamento"] })).toMatchObject({
      texto: "não aceita",
      vermelho: true,
    })
    // Regra desligada e sem alerta: "não aceita" fica neutro.
    expect(vermelho(naoAceita)).toEqual({ texto: "não aceita", vermelho: false, algumVermelho: false })
    expect(vermelho(DETALHE)).toEqual({ texto: "aceita", vermelho: false, algumVermelho: false })
  })

  it("com financiar mostra você financia", () => {
    mostrar(DETALHE)
    expect(within(cartao("Financiamento")).getByText("você financia 80%")).toBeInTheDocument()
  })

  it("sem financiar não mostra você financia", () => {
    mostrar({ ...DETALHE, financiamento_preferido: null })
    const fin = cartao("Financiamento")
    expect(within(fin).getByText("aceita")).toBeInTheDocument()
    expect(fin.textContent).not.toMatch(/financia\b|você/)
  })
})
