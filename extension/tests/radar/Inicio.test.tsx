import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import type { Inicio, ItemImovel } from "../../src/radar/api"
import { rotuloRegra } from "../../src/radar/formato"
import { CartaoDestaque, CartaoNovidade, Destaques, SeloNovidade } from "../../src/radar/inicio"
import { ITEM } from "./dados"

const DESDE = "2026-12-14T10:00:00Z"

function item(numero: string, sobra: string, cidade = "Serra Inventada"): ItemImovel {
  return { ...ITEM, numero, sobra, cidade, estado: "verificado" }
}

describe("Destaques", () => {
  it("mostra o aviso de saúde como a API mandou, e nada quando está tudo bem", () => {
    const aviso = "Atenção: RS: a lista é de 24/12/2026 e não muda há 3 dias úteis ou mais; a fonte pode ter parado."
    const inicio: Inicio = { desde: DESDE, melhores: [], novidades: [], aviso_saude: aviso }
    const { rerender } = render(<Destaques inicio={inicio} />)
    expect(screen.getByRole("status")).toHaveTextContent(aviso)
    rerender(<Destaques inicio={{ ...inicio, aviso_saude: null }} />)
    expect(screen.queryByRole("status")).toBeNull()
  })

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

  it("cartão de novidade com red flag mostra o motivo", () => {
    const comRisco: ItemImovel = {
      ...ITEM,
      estado: "red_flag",
      novidade: "novo",
      red_flags: [
        { regra: "ocupado", fonte: "descrição do CSV", nota: null },
        { regra: "gravame", fonte: "descrição do CSV", nota: null },
      ],
    }
    render(<CartaoNovidade item={comRisco} />)
    const motivo = `${rotuloRegra("ocupado")} · ${rotuloRegra("gravame")}`
    expect(screen.getByText(motivo)).toBeInTheDocument()
    expect(screen.getByText(motivo)).not.toHaveClass("text-destructive")
  })

  it("novidade mostra a sobra em destaque, e só pela folga em vermelho", () => {
    const { rerender } = render(<CartaoNovidade item={{ ...ITEM, sobra: "9000.00", novidade: "novo" }} />)
    expect(screen.getByText("R$ 9 mil")).not.toHaveClass("text-destructive")
    expect(screen.getByText("de sobra no seu caixa")).toBeInTheDocument()
    expect(screen.getByText("NOVO")).toBeInTheDocument()
    rerender(<CartaoNovidade item={{ ...ITEM, sobra: "-1500.00", so_pela_folga: true }} />)
    expect(screen.getByText("cabe só pela folga")).toHaveClass("text-destructive")
  })

  it("quando a novidade está toda nos melhores, diz que não há nada mais de novo", () => {
    const novo = { ...item("1000000000011", "38000.00"), novidade: "novo" as const }
    const { rerender } = render(<Destaques inicio={{ desde: DESDE, melhores: [novo], novidades: [] }} />)
    expect(screen.getByText("Nada mais de novo desde 14/12/2026 07:00.")).toBeInTheDocument()
    expect(screen.queryByText("Nada novo desde 14/12/2026 07:00.")).toBeNull()
    rerender(<Destaques inicio={{ desde: DESDE, melhores: [{ ...novo, novidade: null }], novidades: [] }} />)
    expect(screen.getByText("Nada novo desde 14/12/2026 07:00.")).toBeInTheDocument()
    expect(screen.queryByText(/Nada mais de novo/)).toBeNull()
  })

  it("a nota da novidade fica vermelha quando é fraca e avisa quando é provisória", () => {
    const fraca = { ...ITEM, nota_localizacao: -3, localizacao_fraca: true, nota_provisoria: true }
    const { rerender } = render(<CartaoNovidade item={fraca} />)
    expect(screen.getByText("−3")).toHaveClass("text-destructive")
    expect(screen.getByText(/provisória/)).toBeInTheDocument()
    rerender(<CartaoNovidade item={{ ...ITEM, nota_localizacao: 2 }} />)
    expect(screen.getByText("+2")).not.toHaveClass("text-destructive")
    expect(screen.queryByText(/provisória/)).toBeNull()
  })

  it("o destaque avisa quando a nota é provisória", () => {
    const { rerender } = render(<CartaoDestaque item={{ ...ITEM, nota_localizacao: 2, nota_provisoria: true }} posicao={1} grande />)
    expect(screen.getByText("+2")).toBeInTheDocument()
    expect(screen.getByText(/provisória/)).toBeInTheDocument()
    rerender(<CartaoDestaque item={{ ...ITEM, nota_localizacao: 2 }} posicao={1} grande />)
    expect(screen.queryByText(/provisória/)).toBeNull()
  })

  it("novidade com red flag mostra a sobra sem verde", () => {
    const comRisco: ItemImovel = {
      ...ITEM,
      sobra: "9000.00",
      estado: "red_flag",
      red_flags: [{ regra: "ocupado", fonte: "descrição do CSV", nota: null }],
    }
    const { rerender } = render(<CartaoNovidade item={comRisco} />)
    expect(screen.getByText("R$ 9 mil")).not.toHaveClass("text-marca-texto")
    expect(screen.getByText("R$ 9 mil")).not.toHaveClass("text-destructive")
    rerender(<CartaoNovidade item={{ ...ITEM, sobra: "9000.00" }} />)
    expect(screen.getByText("R$ 9 mil")).toHaveClass("text-marca-texto")
  })

  it("lance mínimo leva o aviso nos dois cartões", () => {
    const lance = { ...ITEM, rotulo_preco: "lance mínimo" }
    const { rerender } = render(<CartaoNovidade item={lance} />)
    expect(screen.getByText("o lance final pode ser maior")).toBeInTheDocument()
    rerender(<CartaoDestaque item={lance} posicao={1} grande />)
    expect(screen.getByText("o lance final pode ser maior")).toBeInTheDocument()
    rerender(<CartaoNovidade item={ITEM} />)
    expect(screen.queryByText("o lance final pode ser maior")).toBeNull()
  })
})

