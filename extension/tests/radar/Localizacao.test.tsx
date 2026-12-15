import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"
import { ErroApi } from "../../src/api"
import type { LugarEvitado } from "../../src/radar/api"
import { Detalhe } from "../../src/radar/telas/Detalhe"
import { apiFalsa } from "./apiFalsa"
import { DETALHE, LOCALIZACAO_FRACA } from "./dados"

const NUMERO = "1000000000001"
const BAIRRO: LugarEvitado = {
  id: 7,
  cidade: "Vila Aurora",
  uf: "SP",
  bairro: "CENTRO",
  criado_em: "2026-12-13T15:00:00+00:00",
  novo: true,
}

/** Abre a aba Localização do detalhe e devolve o painel dela. */
async function bloco() {
  const aba = await screen.findByRole("tab", { name: "Localização" })
  if (aba.getAttribute("aria-selected") !== "true") await userEvent.click(aba)
  return within(screen.getByRole("tabpanel", { name: "Localização" }))
}

describe("Localização no detalhe", () => {
  it("sem nota: diz que não foi medida e mostra o Google Maps numa aba nova", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    const b = await bloco()
    expect(b.getByText("Localização ainda não medida.")).toBeInTheDocument()
    const link = b.getByRole("link", { name: "ver no Google Maps" })
    expect(link).toHaveAttribute("href", DETALHE.localizacao.google_maps)
    expect(link).toHaveAttribute("target", "_blank")
    expect(b.queryByText(/OpenStreetMap/)).toBeNull()
    // Conteúdo de aba: sem o título de cartão repetindo o nome da aba.
    expect(b.queryByText("Localização")).toBeNull()
  })

  it("com nota fraca: nota em vermelho, parcelas com sinal, aviso de provisória e atribuição", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: { ...DETALHE, localizacao: LOCALIZACAO_FRACA } })} />)
    const b = await bloco()
    expect(b.getByText("nota −3, localização fraca")).toHaveClass("text-destructive")
    const vila = b.getByText("Vila a 80 m (IBGE 2022)").closest("li") as HTMLElement
    expect(within(vila).getByText("−2")).toBeInTheDocument()
    const comercio = b.getByText("42 comércios a até 1 km (OpenStreetMap)").closest("li") as HTMLElement
    expect(within(comercio).getByText("+1")).toBeInTheDocument()
    expect(b.getByText("Nota provisória, ainda não calibrada.")).toBeInTheDocument()
    expect(b.getByText("Endereço achado pelo número.")).toBeInTheDocument()
    expect(b.getByText(LOCALIZACAO_FRACA.atribuicao)).toBeInTheDocument()
  })

  it("nota boa não fica vermelha", async () => {
    const localizacao = { ...LOCALIZACAO_FRACA, nota: 1, fraca: false }
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: { ...DETALHE, localizacao } })} />)
    expect((await bloco()).getByText("nota +1")).not.toHaveClass("text-destructive")
  })

  it("nunca mais este bairro: grava, lê o detalhe de novo e oferece desfazer", async () => {
    const api = apiFalsa({ detalhe: DETALHE, lugarEvitado: BAIRRO })
    render(<Detalhe numero={NUMERO} api={api} duracaoToastMs={60_000} />)
    await userEvent.click((await bloco()).getByRole("button", { name: "nunca mais este bairro" }))
    expect(api.evitarLugar).toHaveBeenCalledWith("SP", "Vila Aurora", "CENTRO")
    const toast = await screen.findByRole("status")
    expect(toast).toHaveTextContent('Bairro CENTRO de Vila Aurora – SP na lista "nunca mais".')
    expect(api.detalhar).toHaveBeenCalledTimes(2)
    await userEvent.click(within(toast).getByRole("button", { name: "desfazer" }))
    expect(api.removerLugarEvitado).toHaveBeenCalledWith(7)
    expect(await screen.findByText("Desfeito.")).toBeInTheDocument()
    expect(api.detalhar).toHaveBeenCalledTimes(3)
  })

  it("nunca mais esta cidade manda bairro nulo", async () => {
    const api = apiFalsa({ detalhe: DETALHE, lugarEvitado: { ...BAIRRO, bairro: null } })
    render(<Detalhe numero={NUMERO} api={api} duracaoToastMs={60_000} />)
    await userEvent.click((await bloco()).getByRole("button", { name: "nunca mais esta cidade" }))
    expect(api.evitarLugar).toHaveBeenCalledWith("SP", "Vila Aurora", null)
    expect(await screen.findByRole("status")).toHaveTextContent('Cidade Vila Aurora – SP inteira na lista "nunca mais".')
  })

  it("lugar que já estava na lista: sem desfazer", async () => {
    const antigo = { ...BAIRRO, criado_em: "2026-12-01T15:00:00+00:00", novo: false }
    const api = apiFalsa({ detalhe: DETALHE, lugarEvitado: antigo })
    render(<Detalhe numero={NUMERO} api={api} duracaoToastMs={60_000} />)
    await userEvent.click((await bloco()).getByRole("button", { name: "nunca mais este bairro" }))
    const toast = await screen.findByRole("status")
    expect(toast).toHaveTextContent("Bairro CENTRO de Vila Aurora – SP já estava na lista desde 01/12/2026.")
    expect(within(toast).queryByRole("button", { name: "desfazer" })).toBeNull()
  })

  it("imóvel sem bairro: só o botão da cidade", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: { ...DETALHE, bairro: "" } })} />)
    const b = await bloco()
    expect(b.getByRole("button", { name: "nunca mais esta cidade" })).toBeInTheDocument()
    expect(b.queryByRole("button", { name: "nunca mais este bairro" })).toBeNull()
  })

  it("desfazer que falha mostra o erro no toast", async () => {
    const api = apiFalsa({
      detalhe: DETALHE,
      lugarEvitado: BAIRRO,
      erroRemover: new ErroApi("lugar não está na lista", 404),
    })
    render(<Detalhe numero={NUMERO} api={api} duracaoToastMs={60_000} />)
    await userEvent.click((await bloco()).getByRole("button", { name: "nunca mais este bairro" }))
    await userEvent.click(within(await screen.findByRole("status")).getByRole("button", { name: "desfazer" }))
    expect(await screen.findByRole("status")).toHaveTextContent("lugar não está na lista")
    expect(screen.getByRole("tabpanel", { name: "Localização" })).toBeInTheDocument()
  })

  it("o toast fecha sozinho", async () => {
    const api = apiFalsa({ detalhe: DETALHE, lugarEvitado: BAIRRO })
    render(<Detalhe numero={NUMERO} api={api} duracaoToastMs={20} />)
    await userEvent.click((await bloco()).getByRole("button", { name: "nunca mais este bairro" }))
    expect(await screen.findByRole("status")).toBeInTheDocument()
    await new Promise((r) => setTimeout(r, 60))
    expect(screen.queryByRole("status")).toBeNull()
  })

  it("nunca mais gravado com a releitura falhando ainda oferece desfazer", async () => {
    const api = apiFalsa({ detalhe: DETALHE, lugarEvitado: BAIRRO })
    render(<Detalhe numero={NUMERO} api={api} duracaoToastMs={60_000} />)
    const botao = (await bloco()).getByRole("button", { name: "nunca mais este bairro" })
    api.detalhar.mockRejectedValueOnce(new ErroApi("servidor do radar fora do ar"))
    await userEvent.click(botao)
    const toast = await screen.findByRole("status")
    expect(within(toast).getByRole("button", { name: "desfazer" })).toBeInTheDocument()
    expect(await screen.findByText("servidor do radar fora do ar")).toBeInTheDocument()
  })

  it("clique duplo no nunca mais grava uma vez só", async () => {
    const api = apiFalsa({ detalhe: DETALHE, lugarEvitado: BAIRRO })
    // A gravação fica pendente enquanto o segundo clique chega.
    let terminar: (l: LugarEvitado) => void = () => {}
    api.evitarLugar.mockImplementation(() => new Promise<LugarEvitado>((r) => (terminar = r)))
    render(<Detalhe numero={NUMERO} api={api} duracaoToastMs={60_000} />)
    const botao = (await bloco()).getByRole("button", { name: "nunca mais este bairro" })
    await userEvent.dblClick(botao)
    expect(botao).toBeDisabled()
    terminar(BAIRRO)
    await screen.findByRole("status")
    expect(api.evitarLugar).toHaveBeenCalledTimes(1)
    expect(botao).toBeEnabled()
  })
})
