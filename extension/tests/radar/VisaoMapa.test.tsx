import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"
import type { ItemImovel } from "../../src/radar/api"
import type { PropsMapaLeaflet } from "../../src/radar/mapa/MapaLeaflet"
import { VisaoMapa } from "../../src/radar/mapa/VisaoMapa"
import { ITEM, ITEM_FOLGA } from "./dados"

// O Leaflet não roda em jsdom: o dublê mostra um botão por grupo e repassa o clique.
vi.mock("../../src/radar/mapa/MapaLeaflet", () => ({
  MapaLeaflet: ({ grupos, aoSelecionar }: PropsMapaLeaflet) => (
    <div data-testid="mapa">
      {grupos.map((g) => (
        <button key={g.chave} onClick={() => aoSelecionar(g.chave)}>
          {`grupo de ${g.itens.length} ${g.cor}${g.vazado ? " vazado" : ""}`}
        </button>
      ))}
    </div>
  ),
}))

const PONTO = { lat: -30.0, lon: -51.2 }

function com(numero: string, muda: Partial<ItemImovel> = {}): ItemImovel {
  return { ...ITEM, numero, ponto: PONTO, precisao_ponto: "numero", motivo_sem_ponto: null, ...muda }
}

const SEM_PONTO_A = com("3", { ponto: null, precisao_ponto: null, motivo_sem_ponto: "nao_achado", bairro: "CENTRO" })
const SEM_PONTO_B = com("4", {
  ponto: null,
  precisao_ponto: null,
  motivo_sem_ponto: "nao_medido",
  passou_na_etapa1: false,
})

describe("VisaoMapa", () => {
  it("mostra os grupos com ponto e a lista dos sem ponto com o motivo", () => {
    render(<VisaoMapa itens={[com("1"), com("2", { ponto: { lat: -30.1, lon: -51.3 } }), SEM_PONTO_A, SEM_PONTO_B]} abrir={vi.fn()} />)
    expect(screen.getByTestId("mapa")).toBeInTheDocument()
    expect(screen.getAllByRole("button", { name: /^grupo de 1 verde$/ })).toHaveLength(2)
    expect(screen.getByText("Sem ponto no mapa (2)")).toBeInTheDocument()
    expect(screen.getByText("endereço não achado no mapa")).toBeInTheDocument()
    expect(screen.getByText("ainda sem medição de localização")).toBeInTheDocument()
  })

  it("a chave 'só os que passaram' começa desligada e, ligada, tira quem não passou", async () => {
    const itens = [com("1"), com("2", { passou_na_etapa1: false, ponto: { lat: -30.1, lon: -51.3 } }), SEM_PONTO_A, SEM_PONTO_B]
    render(<VisaoMapa itens={itens} abrir={vi.fn()} />)
    const chave = screen.getByRole("switch", { name: "só os que passaram na etapa 1" })
    expect(chave).not.toBeChecked()
    expect(screen.getAllByRole("button", { name: /^grupo de/ })).toHaveLength(2)
    await userEvent.click(chave)
    expect(screen.getAllByRole("button", { name: /^grupo de/ })).toHaveLength(1)
    expect(screen.getByText("Sem ponto no mapa (1)")).toBeInTheDocument()
  })

  it("com a chave ligada e ninguém passando, avisa e zera a lista dos sem ponto", async () => {
    render(<VisaoMapa itens={[com("1", { passou_na_etapa1: false }), SEM_PONTO_B]} abrir={vi.fn()} />)
    await userEvent.click(screen.getByRole("switch", { name: "só os que passaram na etapa 1" }))
    expect(screen.getByText("Nenhum imóvel com ponto no mapa aqui.")).toBeInTheDocument()
    expect(screen.getByText("Sem ponto no mapa (0)")).toBeInTheDocument()
  })

  it("sem nenhum ponto, mostra a mensagem e não monta o mapa", () => {
    render(<VisaoMapa itens={[SEM_PONTO_A]} abrir={vi.fn()} />)
    expect(screen.getByText("Nenhum imóvel com ponto no mapa aqui.")).toBeInTheDocument()
    expect(screen.queryByTestId("mapa")).toBeNull()
    expect(screen.getByText("Sem ponto no mapa (1)")).toBeInTheDocument()
  })

  it("clicar no grupo mostra preço, sobra e o link do detalhe", async () => {
    const abrir = vi.fn()
    render(<VisaoMapa itens={[com("1", { bairro: "SÃO JOÃO" })]} abrir={abrir} />)
    await userEvent.click(screen.getByRole("button", { name: /^grupo de 1/ }))
    const cartao = within(screen.getByRole("region", { name: "Imóveis neste ponto" }))
    expect(cartao.getByText(/150\.000,00/)).toBeInTheDocument()
    expect(cartao.getByText(/700,00/)).toBeInTheDocument()
    await userEvent.click(cartao.getByRole("link", { name: "1" }))
    expect(abrir).toHaveBeenCalledWith("1")
  })

  it("um grupo de dois imóveis lista os dois", async () => {
    render(<VisaoMapa itens={[com("1"), com("2")]} abrir={vi.fn()} />)
    await userEvent.click(screen.getByRole("button", { name: /^grupo de 2/ }))
    const cartao = within(screen.getByRole("region", { name: "Imóveis neste ponto" }))
    expect(cartao.getByRole("link", { name: "1" })).toBeInTheDocument()
    expect(cartao.getByRole("link", { name: "2" })).toBeInTheDocument()
  })

  it("o balão mostra o texto de precisão e o selo de novidade que a API mandou", async () => {
    const item = com("1", {
      precisao_ponto: "rua",
      texto_precisao: "Endereço achado só pela rua (aprox. pela rua).",
      novidade: "novo",
    })
    render(<VisaoMapa itens={[item]} abrir={vi.fn()} />)
    await userEvent.click(screen.getByRole("button", { name: /^grupo de 1 verde vazado$/ }))
    const cartao = within(screen.getByRole("region", { name: "Imóveis neste ponto" }))
    expect(cartao.getByText("Endereço achado só pela rua (aprox. pela rua).")).toBeInTheDocument()
    expect(cartao.getByText("NOVO")).toBeInTheDocument()
  })

  it("vermelho só no que o servidor marcou, nunca na legenda", async () => {
    render(<VisaoMapa itens={[{ ...ITEM_FOLGA, ponto: PONTO, precisao_ponto: "numero", motivo_sem_ponto: null }]} abrir={vi.fn()} />)
    const legenda = within(screen.getByRole("group", { name: "Legenda" }))
    for (const texto of ["passou na etapa 1", "red flag", "outros"]) {
      expect(legenda.getByText(texto)).not.toHaveClass("text-destructive")
    }
    await userEvent.click(screen.getByRole("button", { name: /^grupo de 1/ }))
    expect(screen.getByText("cabe só pela folga")).toHaveClass("text-destructive")
  })
  it("isola o mapa numa pilha própria para o Leaflet não cobrir o rodapé nem os avisos", () => {
    render(<VisaoMapa itens={[com("1")]} abrir={vi.fn()} />)
    expect(screen.getByTestId("mapa").parentElement).toHaveClass("isolate")
  })

  it("a lista dos sem ponto rola por conta própria, com o título fixo, e não estica a página", () => {
    render(<VisaoMapa itens={[com("1"), SEM_PONTO_A, SEM_PONTO_B]} abrir={vi.fn()} />)
    const lista = screen.getByRole("region", { name: "Sem ponto no mapa" })
    expect(lista).toHaveClass("overflow-y-auto")
    expect(screen.getByRole("heading", { name: /Sem ponto no mapa/ })).toHaveClass("sticky")
  })
})
