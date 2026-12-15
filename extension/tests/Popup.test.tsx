import { act, cleanup, render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"
import { Popup } from "../src/popup/Popup"
import type { Contagem } from "../src/tipos"

function stubChrome(rodada?: unknown) {
  vi.stubGlobal("chrome", {
    storage: {
      session: { get: async () => (rodada ? { rodada } : {}) },
      onChanged: { addListener: vi.fn(), removeListener: vi.fn() },
    },
    runtime: { getURL: (c: string) => `chrome-extension://id/${c}`, sendMessage: vi.fn(), openOptionsPage: vi.fn() },
    tabs: { create: vi.fn(async () => ({})) },
  })
}
const tres: Contagem = { oportunidades_novas: 3, melhor: { cidade: "Porto Alegre", uf: "RS", sobra: "38450.00" } }

// Desmonta antes de tirar o `chrome` falso: o efeito do popup usa o `chrome` ao desmontar.
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe("Popup", () => {
  it("abre a página do Radar numa aba nova", async () => {
    const create = vi.fn(async () => ({}))
    vi.stubGlobal("chrome", {
      storage: {
        session: { get: async () => ({}) },
        onChanged: { addListener: vi.fn(), removeListener: vi.fn() },
      },
      runtime: { getURL: (c: string) => `chrome-extension://id/${c}` },
      tabs: { create },
    })
    render(<Popup />)
    await userEvent.click(screen.getByRole("button", { name: "abrir o Radar" }))
    expect(create).toHaveBeenCalledWith({ url: "chrome-extension://id/radar.html" })
  })

  it("mostra as oportunidades novas e a melhor", async () => {
    stubChrome()
    render(<Popup contar={async () => tres} />)
    expect(await screen.findByText("oportunidades novas")).toBeInTheDocument()
    expect(screen.getByText("3")).toHaveClass("text-3xl", "font-extrabold", "tabular-nums")
    expect(screen.getByText(/a melhor: Porto Alegre – RS, sobra R\$\s38 mil/)).toBeInTheDocument()
  })

  it("uma oportunidade no singular", async () => {
    stubChrome()
    render(<Popup contar={async () => ({ oportunidades_novas: 1, melhor: null })} />)
    expect(await screen.findByText("oportunidade nova")).toBeInTheDocument()
    expect(screen.getByText("1")).toHaveClass("text-3xl")
    expect(screen.queryByText(/a melhor/)).toBeNull()
  })

  it("sem oportunidade o bloco some", async () => {
    stubChrome()
    const contar = vi.fn(async () => ({ oportunidades_novas: 0, melhor: null }))
    render(<Popup contar={contar} />)
    await waitFor(() => expect(contar).toHaveBeenCalled())
    await act(async () => {})
    expect(screen.queryByText(/oportunidade/)).toBeNull()
  })

  it("contagem que falha esconde o bloco e os botões continuam", async () => {
    stubChrome()
    const contar = vi.fn(async () => {
      throw new Error("fora do ar")
    })
    render(<Popup contar={contar} />)
    await waitFor(() => expect(contar).toHaveBeenCalled())
    expect(screen.queryByText(/oportunidade|erro|fora do ar/i)).toBeNull()
    expect(screen.getByRole("button", { name: "abrir o Radar" })).toBeEnabled()
    expect(screen.getByRole("button", { name: "▶ verificar fila" })).toBeEnabled()
  })

  it("barra de progresso durante a rodada", async () => {
    stubChrome({ rodando: true, progresso: { feitos: 2, total: 5 } })
    render(<Popup contar={async () => ({ oportunidades_novas: 0, melhor: null })} />)
    const barra = await screen.findByRole("progressbar")
    expect(barra).toHaveAttribute("aria-valuenow", "2")
    expect(barra).toHaveAttribute("aria-valuemax", "5")
    expect(screen.getByRole("button", { name: "▶ verificar fila" })).toBeDisabled()
  })

  it("rodapé com o aviso de triagem e o link Opções", async () => {
    stubChrome()
    render(<Popup contar={async () => ({ oportunidades_novas: 0, melhor: null })} />)
    expect(screen.getByText("Estudo e triagem, não assessoria jurídica nem financeira.")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Opções" })).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "Radar de Leilões" })).toBeInTheDocument()
  })
})
