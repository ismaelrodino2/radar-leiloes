import { act, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { ErroApi } from "../../src/api"
import { App } from "../../src/radar/App"
import type { PropsMapaLeaflet } from "../../src/radar/mapa/MapaLeaflet"
import { apiFalsa } from "./apiFalsa"
import { DETALHE, ITEM } from "./dados"

// O Leaflet não roda em jsdom.
vi.mock("../../src/radar/mapa/MapaLeaflet", () => ({
  MapaLeaflet: ({ grupos }: PropsMapaLeaflet) => <div data-testid="mapa">{grupos.length} grupos</div>,
}))

const RODAPE = "Estudo e triagem, não assessoria jurídica nem financeira."

afterEach(() => {
  window.location.hash = ""
})

describe("App", () => {
  it("API fora do ar mostra a tela de erro", async () => {
    render(<App api={apiFalsa({ falha: new ErroApi("servidor do radar fora do ar") })} />)
    // A lista só é pedida depois da abertura, então a tela de erro chega um passo depois.
    expect(await screen.findByText(/uv run python -m radar api/)).toBeInTheDocument()
    expect(screen.getAllByText(/servidor do radar fora do ar/).length).toBeGreaterThan(0)
    expect(screen.getByText(RODAPE)).toBeInTheDocument()
  })

  it("o cabeçalho tem a marca com nome acessível", async () => {
    render(<App api={apiFalsa({ imoveis: [ITEM] })} />)
    expect(screen.getByLabelText("Radar de Leilões")).toBeInTheDocument()
    await screen.findAllByText(/Vila Aurora/)
  })

  it("token recusado manda conferir as opções", async () => {
    render(<App api={apiFalsa({ falha: new ErroApi("token recusado: confira nas opções", 401) })} />)
    expect(await screen.findByRole("button", { name: "abrir as opções" })).toBeInTheDocument()
    expect(screen.getAllByText(/token recusado/).length).toBeGreaterThan(0)
  })

  it("sem configuração manda rodar o configurar", async () => {
    render(<App api={apiFalsa({ falha: new ErroApi("rode `radar configurar` primeiro", 409) })} />)
    expect(await screen.findByText(/uv run python -m radar configurar/)).toBeInTheDocument()
  })

  it("abre a tela pelo hash e mostra o rodapé", async () => {
    window.location.hash = "#/imovel/1000000000001"
    const api = apiFalsa({ imoveis: [ITEM], detalhe: DETALHE })
    render(<App api={api} />)
    expect(await screen.findByText("Por que interessa")).toBeInTheDocument()
    expect(api.detalhar).toHaveBeenCalledWith("1000000000001")
    expect(screen.getByText(RODAPE)).toBeInTheDocument()
  })

  it("ir ao detalhe e voltar não registra outra abertura: as novidades continuam", async () => {
    const novidade = { ...ITEM, numero: "1000000000021", cidade: "Serra Inventada", novidade: "novo" as const }
    const api = apiFalsa({
      imoveis: [ITEM],
      detalhe: DETALHE,
      inicio: { desde: "2026-12-14T10:00:00Z", melhores: [], novidades: [novidade] },
    })
    render(<App api={api} />)
    expect(await screen.findByText(/Serra Inventada – SP/)).toBeInTheDocument()
    act(() => {
      window.location.hash = "#/imovel/1000000000001"
      window.dispatchEvent(new HashChangeEvent("hashchange"))
    })
    expect(await screen.findByText("Por que interessa")).toBeInTheDocument()
    act(() => {
      window.location.hash = "#/"
      window.dispatchEvent(new HashChangeEvent("hashchange"))
    })
    expect(await screen.findByText(/Serra Inventada – SP/)).toBeInTheDocument()
    expect(api.abrirInicio).toHaveBeenCalledTimes(1)
  })
  it("do detalhe, '← Imóveis' volta para o mapa quando a lista estava no mapa", async () => {
    window.location.hash = "#/?ver=mapa"
    const noMapa = { ...ITEM, ponto: { lat: -30.0, lon: -51.2 }, precisao_ponto: "numero" as const, motivo_sem_ponto: null }
    render(<App api={apiFalsa({ imoveis: [noMapa], detalhe: DETALHE })} />)
    expect(await screen.findByTestId("mapa")).toBeInTheDocument()
    act(() => {
      window.location.hash = "#/imovel/1000000000001"
      window.dispatchEvent(new HashChangeEvent("hashchange"))
    })
    expect(await screen.findByText("Por que interessa")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "← Imóveis" })).toHaveAttribute("href", "#/?ver=mapa")
    // Volta para a tabela, para a visão do mapa não vazar para os outros testes.
    act(() => {
      window.location.hash = "#/"
      window.dispatchEvent(new HashChangeEvent("hashchange"))
    })
    expect(await screen.findByRole("table")).toBeInTheDocument()
  })
})
