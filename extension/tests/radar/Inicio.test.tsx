import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import type { Inicio, ItemImovel } from "../../src/radar/api"
import { CartaoDestaque, CartaoNovidade, Destaques, SeloNovidade } from "../../src/radar/inicio"
import { ITEM } from "./dados"

const DESDE = "2026-12-14T10:00:00Z"

function item(numero: string, sobra: string, cidade = "Serra Inventada"): ItemImovel {
  return { ...ITEM, numero, sobra, cidade, estado: "verificado" }
}

describe("Destaques", () => {
  it("os melhores mostram a sobra grande e o nº 1 primeiro", () => {
    const inicio: Inicio = {
      desde: DESDE,
      melhores: [item("1000000000011", "38000.00"), item("1000000000012", "20000.00"), item("1000000000013", "12000.00")],
      novidades: [],
    }
    render(<Destaques inicio={inicio} />)
    const melhores = within(screen.getByRole("region", { name: "Os melhores agora" }))
    const posicoes = melhores.getAllByText(/^Nº \d$/).map((e) => e.textContent)
    expect(posicoes).toEqual(["Nº 1", "Nº 2", "Nº 3"])
    const primeiro = melhores.getAllByRole("link")[0] as HTMLElement
    expect(within(primeiro).getByText("Nº 1")).toBeInTheDocument()
    expect(within(primeiro).getByText("R$ 38 mil")).toBeInTheDocument()
    expect(within(primeiro).getByText("de sobra no seu caixa")).toBeInTheDocument()
    expect(within(primeiro).getByText("Serra Inventada – SP · CENTRO")).toBeInTheDocument()
    expect(within(primeiro).getByText("R$ 150.000,00")).toBeInTheDocument()
    expect(within(primeiro).getByText("sem nota")).toBeInTheDocument()
    expect(primeiro).toHaveAttribute("href", "#/imovel/1000000000011")
  })

  it("selo de novidade: novo, voltou e caiu com o percentual", () => {
    const { container, rerender } = render(<SeloNovidade item={{ ...ITEM, novidade: "novo" }} />)
    expect(screen.getByText("NOVO")).toHaveClass("bg-marca", "text-white")
    rerender(<SeloNovidade item={{ ...ITEM, novidade: "voltou" }} />)
    expect(screen.getByText("voltou")).toHaveClass("bg-marca-suave")
    rerender(<SeloNovidade item={{ ...ITEM, novidade: "caiu", queda_percentual: "12.00" }} />)
    expect(screen.getByText("▼ caiu 12,00%")).toHaveClass("bg-marca-suave")
    rerender(<SeloNovidade item={{ ...ITEM, novidade: null }} />)
    expect(container).toBeEmptyDOMElement()
  })

  it("desconto real aparece quando há valor de mercado; senão, abaixo da avaliação", () => {
    const { rerender } = render(<CartaoDestaque item={{ ...ITEM, desconto_real: "25.00" }} posicao={1} grande />)
    expect(screen.getByText("desconto real 25,00%")).toBeInTheDocument()
    rerender(<CartaoDestaque item={ITEM} posicao={1} grande />)
    expect(screen.getByText("20,00% abaixo da avaliação")).toBeInTheDocument()
    expect(screen.queryByText(/desconto real/)).toBeNull()
  })

  it("sem foto não há imagem; com foto, a miniatura", () => {
    const { rerender } = render(<CartaoDestaque item={ITEM} posicao={2} grande={false} />)
    expect(screen.queryByRole("img")).toBeNull()
    rerender(<CartaoDestaque item={{ ...ITEM, fotos: ["javascript:alert(1)"] }} posicao={2} grande={false} />)
    expect(screen.queryByRole("img")).toBeNull()
    const foto = "https://venda-imoveis.caixa.gov.br/fotos/EXEMPLO1.jpg"
    rerender(<CartaoDestaque item={{ ...ITEM, fotos: [foto] }} posicao={2} grande={false} />)
    expect(screen.getByRole("img")).toHaveAttribute("src", foto)
  })

  it("sem melhores e sem novidades mostra as frases calmas", () => {
    render(<Destaques inicio={{ desde: DESDE, melhores: [], novidades: [] }} />)
    expect(screen.getByText("Nenhum imóvel passou em tudo agora.")).toBeInTheDocument()
    expect(screen.getByText("Nada novo desde 14/12/2026 07:00.")).toBeInTheDocument()
    expect(screen.queryByText(/desde a sua última visita/)).toBeNull()
  })

  it("novidade com red flag mostra o selo vermelho, e nada mais é vermelho no topo", () => {
    const comRisco: ItemImovel = {
      ...item("1000000000021", "9000.00", "Água Clara do Teste"),
      estado: "red_flag",
      novidade: "novo",
      red_flags: [{ regra: "ocupado", fonte: "descrição do CSV", nota: null }],
    }
    const inicio: Inicio = {
      desde: DESDE,
      melhores: [{ ...item("1000000000011", "38000.00"), novidade: "caiu", queda_percentual: "8.00" }],
      novidades: [comRisco, { ...item("1000000000022", "5000.00"), novidade: "voltou" }],
    }
    const { container } = render(<Destaques inicio={inicio} />)
    const novidades = within(screen.getByRole("region", { name: "Novidades" }))
    expect(novidades.getByText("desde a sua última visita, em 14/12/2026 07:00")).toBeInTheDocument()
    expect(novidades.getByText("red flag")).toHaveClass("text-destructive", "border-destructive")
    expect(novidades.getAllByRole("link")).toHaveLength(2)
    const vermelhos = [...container.querySelectorAll(".text-destructive, .border-destructive")]
    expect(vermelhos.map((e) => e.textContent)).toEqual(["red flag"])
  })

  it("novidade mostra a sobra em destaque, e só pela folga em vermelho", () => {
    const { rerender } = render(<CartaoNovidade item={{ ...ITEM, sobra: "9000.00", novidade: "novo" }} />)
    expect(screen.getByText("R$ 9 mil")).not.toHaveClass("text-destructive")
    expect(screen.getByText("de sobra no seu caixa")).toBeInTheDocument()
    expect(screen.getByText("NOVO")).toBeInTheDocument()
    rerender(<CartaoNovidade item={{ ...ITEM, sobra: "-1500.00", so_pela_folga: true }} />)
    expect(screen.getByText("cabe só pela folga")).toHaveClass("text-destructive")
  })
})
