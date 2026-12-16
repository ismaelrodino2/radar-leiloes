import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"
import { ErroApi } from "../../src/api"
import type { Inicio } from "../../src/radar/api"
import type { PropsMapaLeaflet } from "../../src/radar/mapa/MapaLeaflet"
import { rotuloEstado } from "../../src/radar/formato"
import { Lista } from "../../src/radar/telas/Lista"
import { apiFalsa } from "./apiFalsa"
import { CONFIG, ITEM, ITEM_FOLGA } from "./dados"

// O Leaflet não roda em jsdom: o dublê mostra um botão por grupo.
vi.mock("../../src/radar/mapa/MapaLeaflet", () => ({
  MapaLeaflet: ({ grupos }: PropsMapaLeaflet) => (
    <div data-testid="mapa">
      {grupos.map((g) => (
        <button key={g.chave}>{`grupo de ${g.itens.length}`}</button>
      ))}
    </div>
  ),
}))

const NO_MAPA = { ponto: { lat: -30.0, lon: -51.2 }, precisao_ponto: "numero" as const, motivo_sem_ponto: null }

afterEach(() => {
  window.location.hash = ""
})

describe("Lista", () => {
  it("mostra a sobra em vermelho quando cabe só pela folga", async () => {
    render(<Lista api={apiFalsa({ imoveis: [ITEM_FOLGA] })} />)
    expect(await screen.findByText("cabe só pela folga")).toHaveClass("text-destructive")
  })

  it("mostra preço, caixa, sobra, desconto com o aviso e o estado", async () => {
    render(<Lista api={apiFalsa({ imoveis: [ITEM] })} />)
    const linha = (await screen.findByText("Vila Aurora – SP")).closest("tr") as HTMLElement
    const l = within(linha)
    expect(l.getByText(/150\.000,00/)).toBeInTheDocument()
    expect(l.getByText(/60\.300,00/)).toBeInTheDocument()
    expect(l.getByText(/700,00/)).not.toHaveClass("text-destructive")
    expect(l.getByText("20,00%")).toBeInTheDocument()
    expect(l.getByText("desconto sobre a avaliação do banco; confira o valor de mercado")).toBeInTheDocument()
    expect(l.getByText("Cabe no caixa")).toBeInTheDocument()
    expect(screen.queryByText("cabe só pela folga")).toBeNull()
  })

  it("coluna Localização: nota fraca em vermelho, com provisória", async () => {
    const fraco = { ...ITEM, nota_localizacao: -3, localizacao_fraca: true, nota_provisoria: true }
    render(<Lista api={apiFalsa({ imoveis: [fraco] })} />)
    expect(await screen.findByRole("columnheader", { name: "Localização" })).toBeInTheDocument()
    const linha = within(screen.getByText("Vila Aurora – SP").closest("tr") as HTMLElement)
    expect(linha.getByText("\u22123")).toHaveClass("text-destructive")
    expect(linha.getByText("provisória")).toBeInTheDocument()
  })

  it("coluna Localização: nota boa sem vermelho, e sem nota diz sem nota", async () => {
    const bom = { ...ITEM, nota_localizacao: 1 }
    render(<Lista api={apiFalsa({ imoveis: [bom, ITEM_FOLGA] })} />)
    expect(await screen.findByText("+1")).not.toHaveClass("text-destructive")
    expect(screen.queryByText("provisória")).toBeNull()
    expect(screen.getByText("sem nota")).toBeInTheDocument()
  })

  it("leilão SFI mostra lance mínimo com o aviso", async () => {
    render(<Lista api={apiFalsa({ imoveis: [{ ...ITEM, modalidade: "Leilão SFI", rotulo_preco: "lance mínimo" }] })} />)
    expect(await screen.findByText(/lance mínimo/)).toBeInTheDocument()
    expect(screen.getByText(/o lance final pode ser maior/)).toBeInTheDocument()
  })

  it("mostra motivos, alertas em vermelho, informativos e avisos de verificação", async () => {
    const item = {
      ...ITEM,
      estado: "red_flag" as const,
      motivos: ["caixa"],
      alertas: ["gravame"],
      informativos: ["leilão encerrado, aguardando atualização da Caixa"],
      verificacao_antiga: true,
      dados_mudaram: true,
      desconto_real: "25.00",
    }
    render(<Lista api={apiFalsa({ imoveis: [item] })} />)
    const linha = (await screen.findByText("Vila Aurora – SP")).closest("tr") as HTMLElement
    const l = within(linha)
    expect(l.getByText("Red flag")).toHaveClass("text-destructive")
    expect(l.getByText("caixa")).toBeInTheDocument()
    expect(l.getByText("gravame")).toHaveClass("text-destructive")
    expect(l.getByText("leilão encerrado, aguardando atualização da Caixa")).toBeInTheDocument()
    expect(l.getByText("verificação antiga")).toBeInTheDocument()
    expect(l.getByText("os dados mudaram desde a verificação")).toBeInTheDocument()
    expect(l.getByText(/desconto real: 25,00%/)).toBeInTheDocument()
  })

  it("red flag mostra a regra em vermelho na coluna Motivo", async () => {
    const item = {
      ...ITEM,
      estado: "red_flag" as const,
      red_flags: [{ regra: "ocupado" as const, fonte: "anotação sua", nota: "anotação de 12/12/2026" }],
    }
    render(<Lista api={apiFalsa({ imoveis: [item] })} />)
    const linha = (await screen.findByText("Vila Aurora – SP")).closest("tr") as HTMLElement
    const motivo = within(linha).getByText("red flag: ocupado")
    expect(motivo).toHaveClass("text-destructive")
    expect(motivo).toHaveAttribute("title", "anotação sua (anotação de 12/12/2026)")
  })

  it("regra que reprovou na etapa 1 aparece só como red flag, sem repetir no 'não passou'", async () => {
    const item = {
      ...ITEM,
      estado: "fora_do_funil" as const,
      motivos: ["cidade", "nao_aceita_financiamento"],
      red_flags: [{ regra: "nao_aceita_financiamento" as const, fonte: "descrição do CSV", nota: null }],
    }
    render(<Lista api={apiFalsa({ imoveis: [item] })} />)
    const linha = (await screen.findByText("Vila Aurora – SP")).closest("tr") as HTMLElement
    const l = within(linha)
    expect(l.getByText("cidade")).not.toHaveClass("text-destructive")
    expect(l.getByText("red flag: não aceita financiamento")).toHaveClass("text-destructive")
    expect(l.queryByText("não aceita financiamento")).toBeNull()
  })

  it("abas por estado e filtro de acompanhados pedem a lista ao servidor", async () => {
    const api = apiFalsa({ imoveis: [ITEM] })
    render(<Lista api={api} />)
    await screen.findByText("Vila Aurora – SP")
    expect(api.listarPagina).toHaveBeenLastCalledWith({}, 1)
    await userEvent.click(screen.getByRole("tab", { name: "Red flag" }))
    expect(api.listarPagina).toHaveBeenLastCalledWith({ estado: "red_flag" }, 1)
    await userEvent.click(screen.getByLabelText("só acompanhados"))
    expect(api.listarPagina).toHaveBeenLastCalledWith({ estado: "red_flag", acompanhados: true }, 1)
  })

  it('a aba "Quase passou" pede quase_passou=true, fica entre "Cabe no caixa" e "Não verificado" e "Todos" não manda o parâmetro', async () => {
    const api = apiFalsa({ imoveis: [ITEM] })
    render(<Lista api={api} />)
    await screen.findByText("Vila Aurora – SP")
    const nomes = screen.getAllByRole("tab").map((t) => t.textContent)
    const quase = nomes.indexOf("Quase passou")
    expect(quase).toBe(nomes.indexOf("Cabe no caixa") + 1)
    expect(nomes[quase + 1]).toBe("Não verificado")
    await userEvent.click(screen.getByRole("tab", { name: "Quase passou" }))
    expect(api.listarPagina).toHaveBeenLastCalledWith({ quase_passou: true }, 1)
    await userEvent.click(screen.getByRole("tab", { name: "Todos" }))
    expect(api.listarPagina).toHaveBeenLastCalledWith({}, 1)
  })

  it('o seletor "Estado" lista os estados escolhidos na configuração e pede só o estado escolhido', async () => {
    const api = apiFalsa({ imoveis: [ITEM], configuracao: CONFIG })
    render(<Lista api={api} />)
    await screen.findByText("Vila Aurora – SP")
    const seletor = await screen.findByLabelText("Estado")
    expect(within(seletor).getAllByRole("option").map((o) => o.textContent)).toEqual(["Todos", "RS", "SP"])
    expect(seletor).toHaveValue("")
    await userEvent.selectOptions(seletor, "SP")
    expect(api.listarPagina).toHaveBeenLastCalledWith({ uf: "SP" }, 1)
    await userEvent.click(screen.getByRole("tab", { name: "Quase passou" }))
    expect(api.listarPagina).toHaveBeenLastCalledWith({ quase_passou: true, uf: "SP" }, 1)
    await userEvent.selectOptions(seletor, "")
    expect(api.listarPagina).toHaveBeenLastCalledWith({ quase_passou: true }, 1)
  })

  it('sem configuração, o seletor "Estado" não aparece e a lista segue normal', async () => {
    const api = apiFalsa({ imoveis: [ITEM] })
    render(<Lista api={api} />)
    await screen.findByText("Vila Aurora – SP")
    await waitFor(() => expect(api.lerConfiguracao).toHaveBeenCalled())
    expect(screen.queryByLabelText("Estado")).not.toBeInTheDocument()
  })

  it("a tabela vem em páginas: mostra a página e o total, e Anterior/Próxima pedem a outra página", async () => {
    const api = apiFalsa({ imoveis: [ITEM], total: 120 })
    render(<Lista api={api} />)
    await screen.findByText("Vila Aurora – SP")
    expect(screen.getByText("Página 1 de 3 · 120 imóveis")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Anterior" })).toBeDisabled()
    await userEvent.click(screen.getByRole("button", { name: "Próxima" }))
    expect(api.listarPagina).toHaveBeenLastCalledWith({}, 2)
    expect(await screen.findByText("Página 2 de 3 · 120 imóveis")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Próxima" }))
    expect(await screen.findByText("Página 3 de 3 · 120 imóveis")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Próxima" })).toBeDisabled()
    await userEvent.click(screen.getByRole("button", { name: "Anterior" }))
    expect(api.listarPagina).toHaveBeenLastCalledWith({}, 2)
  })

  it("trocar o filtro volta para a primeira página", async () => {
    const api = apiFalsa({ imoveis: [ITEM], total: 120 })
    render(<Lista api={api} />)
    await screen.findByText("Vila Aurora – SP")
    await userEvent.click(screen.getByRole("button", { name: "Próxima" }))
    await screen.findByText("Página 2 de 3 · 120 imóveis")
    await userEvent.click(screen.getByRole("tab", { name: rotuloEstado("red_flag") }))
    expect(api.listarPagina).toHaveBeenLastCalledWith({ estado: "red_flag" }, 1)
  })

  it("com uma página só, mostra o total sem os botões de página", async () => {
    const api = apiFalsa({ imoveis: [ITEM] })
    render(<Lista api={api} />)
    await screen.findByText("Vila Aurora – SP")
    expect(screen.getByText("1 imóvel")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Próxima" })).not.toBeInTheDocument()
  })

  it('o seletor "Ordenar por" tem as quatro opções com Relevância marcada e, ao trocar, pede a ordem escolhida', async () => {
    const api = apiFalsa({ imoveis: [ITEM] })
    render(<Lista api={api} />)
    await screen.findByText("Vila Aurora – SP")
    const seletor = screen.getByLabelText("Ordenar por")
    expect(within(seletor).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "Relevância",
      "Novos primeiro",
      "Menor caixa necessário",
      "Maior desconto",
    ])
    expect(seletor).toHaveValue("relevancia")
    await userEvent.selectOptions(seletor, "menor_caixa")
    expect(api.listarPagina).toHaveBeenLastCalledWith({ ordem: "menor_caixa" }, 1)
    await userEvent.selectOptions(seletor, "novos")
    expect(api.listarPagina).toHaveBeenLastCalledWith({ ordem: "novos" }, 1)
    await userEvent.selectOptions(seletor, "relevancia")
    expect(api.listarPagina).toHaveBeenLastCalledWith({}, 1)
  })

  it('trocar a ordem volta ao "Carregando..."', async () => {
    const api = apiFalsa({ imoveis: [ITEM] })
    render(<Lista api={api} />)
    await screen.findByText("Vila Aurora – SP")
    api.listarPagina.mockImplementationOnce(() => new Promise(() => {}))
    await userEvent.selectOptions(screen.getByLabelText("Ordenar por"), "maior_desconto")
    expect(screen.getByText("Carregando...")).toBeInTheDocument()
    expect(screen.queryByText("Vila Aurora – SP")).toBeNull()
  })

  it('a chave "só novos" pede novos=true e some ao desligar', async () => {
    const api = apiFalsa({ imoveis: [ITEM] })
    render(<Lista api={api} />)
    await screen.findByText("Vila Aurora – SP")
    await userEvent.click(screen.getByLabelText("só novos"))
    expect(api.listarPagina).toHaveBeenLastCalledWith({ novos: true }, 1)
    await userEvent.click(screen.getByLabelText("só novos"))
    expect(api.listarPagina).toHaveBeenLastCalledWith({}, 1)
  })

  it('o selo "novo" aparece no imóvel com novo_na_lista e não nos outros', async () => {
    const novo = { ...ITEM, novo_na_lista: true }
    const velho = { ...ITEM, numero: "1000000000002", cidade: "Serra Inventada", novo_na_lista: false }
    render(<Lista api={apiFalsa({ imoveis: [novo, velho] })} />)
    const linhaNovo = (await screen.findByText("Vila Aurora – SP")).closest("tr") as HTMLElement
    const linhaVelho = screen.getByText("Serra Inventada – SP").closest("tr") as HTMLElement
    const selo = within(linhaNovo).getByText("novo")
    expect(selo).not.toHaveClass("text-destructive")
    expect(within(linhaVelho).queryByText("novo")).toBeNull()
  })

  it('o motivo caixa mostra "falta R$ 2.500,00 no caixa" quando o servidor manda falta_caixa', async () => {
    const quase = {
      ...ITEM,
      estado: "fora_do_funil" as const,
      motivos: ["caixa"],
      quase_passou: true,
      falta_caixa: "2500.00",
    }
    const outro = { ...ITEM, numero: "1000000000002", cidade: "Serra Inventada", motivos: ["cidade"], quase_passou: true }
    render(<Lista api={apiFalsa({ imoveis: [quase, outro] })} />)
    const linha = (await screen.findByText("Vila Aurora – SP")).closest("tr") as HTMLElement
    const falta = within(linha).getByText("falta R$ 2.500,00 no caixa")
    expect(falta).not.toHaveClass("text-destructive")
    const linhaOutro = screen.getByText("Serra Inventada – SP").closest("tr") as HTMLElement
    expect(within(linhaOutro).queryByText(/falta R\$/)).toBeNull()
  })

  it('lista vazia na aba "Quase passou" diz que nenhum passou em tudo menos um critério', async () => {
    render(<Lista api={apiFalsa({ imoveis: [] })} />)
    await userEvent.click(await screen.findByRole("tab", { name: "Quase passou" }))
    expect(await screen.findByText("Nenhum imóvel passou em tudo menos um critério")).toBeInTheDocument()
  })

  it('lista vazia com "só novos" diz que nada é novo desde a última abertura', async () => {
    render(<Lista api={apiFalsa({ imoveis: [] })} />)
    await userEvent.click(await screen.findByLabelText("só novos"))
    expect(await screen.findByText("Nada novo desde a última abertura")).toBeInTheDocument()
  })

  it("ao trocar de aba some a lista anterior e aparece o carregando", async () => {
    const api = apiFalsa({ imoveis: [ITEM] })
    render(<Lista api={api} />)
    await screen.findByText("Vila Aurora – SP")
    api.listarPagina.mockImplementationOnce(() => new Promise(() => {}))
    await userEvent.click(screen.getByRole("tab", { name: "Red flag" }))
    expect(screen.getByText("Carregando...")).toBeInTheDocument()
    expect(screen.queryByText("Vila Aurora – SP")).toBeNull()
  })

  it("clicar na linha abre o detalhe", async () => {
    const abrir = vi.fn()
    render(<Lista api={apiFalsa({ imoveis: [ITEM] })} abrir={abrir} />)
    await userEvent.click(await screen.findByText("Vila Aurora – SP"))
    expect(abrir).toHaveBeenCalledWith("1000000000001")
  })

  it("lista vazia avisa", async () => {
    render(<Lista api={apiFalsa({ imoveis: [] })} />)
    expect(await screen.findByText("Nenhum imóvel aqui.")).toBeInTheDocument()
  })

  it("botão enviar por e-mail mostra o resultado", async () => {
    const api = apiFalsa({
      imoveis: [],
      email: { ok: true, assunto: "Radar: resultado da verificação (5 imóveis)", erro: null },
    })
    render(<Lista api={api} />)
    await userEvent.click(await screen.findByRole("button", { name: "enviar por e-mail" }))
    expect(await screen.findByText("e-mail enviado")).toBeInTheDocument()
    expect(api.enviarEmailDaVerificacao).toHaveBeenCalledTimes(1)
  })

  it("botão enviar por e-mail mostra o erro e fica desligado enquanto envia", async () => {
    let terminar: (v: { ok: boolean; assunto: string | null; erro: string | null }) => void = () => {}
    const api = apiFalsa({ imoveis: [] })
    api.enviarEmailDaVerificacao.mockImplementation(() => new Promise((r) => (terminar = r)))
    render(<Lista api={api} />)
    const botao = await screen.findByRole("button", { name: "enviar por e-mail" })
    await userEvent.click(botao)
    expect(botao).toBeDisabled()
    terminar({ ok: false, assunto: null, erro: "nenhuma verificação para enviar" })
    expect(await screen.findByText("nenhuma verificação para enviar")).toBeInTheDocument()
    expect(botao).toBeEnabled()
  })

  it("abre o início uma vez e avisa o worker", async () => {
    const api = apiFalsa({ imoveis: [ITEM] })
    const aoAbrir = vi.fn()
    render(<Lista api={api} aoAbrir={aoAbrir} />)
    await waitFor(() => expect(aoAbrir).toHaveBeenCalledTimes(1))
    expect(api.abrirInicio).toHaveBeenCalledTimes(1)
    expect(api.abrirInicio.mock.invocationCallOrder[0]).toBeLessThan(aoAbrir.mock.invocationCallOrder[0] as number)
    await userEvent.click(screen.getByRole("tab", { name: "Red flag" }))
    await userEvent.click(screen.getByRole("tab", { name: "Todos" }))
    await screen.findByText("Vila Aurora – SP")
    expect(api.abrirInicio).toHaveBeenCalledTimes(1)
    expect(aoAbrir).toHaveBeenCalledTimes(1)
  })

  it("destaques somem nas outras abas e no só acompanhados", async () => {
    const melhor = { ...ITEM, numero: "1000000000011", cidade: "Serra Inventada", sobra: "38000.00" }
    const api = apiFalsa({ imoveis: [ITEM], inicio: { desde: "2026-12-14T10:00:00Z", melhores: [melhor], novidades: [] } })
    render(<Lista api={api} aoAbrir={() => {}} />)
    expect(await screen.findByRole("region", { name: "Os melhores agora" })).toBeInTheDocument()
    expect(screen.getByRole("region", { name: "Novidades" })).toBeInTheDocument()
    expect(screen.getByRole("region", { name: "Todos os imóveis" })).toBeInTheDocument()
    await userEvent.click(screen.getByRole("tab", { name: "Red flag" }))
    expect(screen.queryByRole("region", { name: "Os melhores agora" })).toBeNull()
    expect(screen.queryByRole("region", { name: "Novidades" })).toBeNull()
    await userEvent.click(screen.getByRole("tab", { name: "Todos" }))
    expect(await screen.findByRole("region", { name: "Os melhores agora" })).toBeInTheDocument()
    await userEvent.click(screen.getByLabelText("só acompanhados"))
    expect(screen.queryByRole("region", { name: "Os melhores agora" })).toBeNull()
    expect(screen.queryByRole("region", { name: "Novidades" })).toBeNull()
  })

  it("a lista de baixo continua quando o início falha", async () => {
    const api = apiFalsa({ imoveis: [ITEM] })
    api.abrirInicio.mockRejectedValueOnce(new ErroApi("servidor do radar fora do ar"))
    const aoAbrir = vi.fn()
    render(<Lista api={api} aoAbrir={aoAbrir} />)
    expect(await screen.findByText("Vila Aurora – SP")).toBeInTheDocument()
    const aviso = await screen.findByText(/não deu para carregar os destaques/i)
    expect(aviso).toHaveTextContent("servidor do radar fora do ar")
    expect(aviso).not.toHaveClass("text-destructive")
    expect(screen.queryByRole("region", { name: "Os melhores agora" })).toBeNull()
    expect(aoAbrir).not.toHaveBeenCalled()
  })
  it("só pede a lista depois que a abertura foi registrada", async () => {
    const api = apiFalsa({ imoveis: [ITEM] })
    let terminar: (v: Inicio) => void = () => {}
    api.abrirInicio.mockImplementationOnce(() => new Promise<Inicio>((r) => (terminar = r)))
    render(<Lista api={api} aoAbrir={() => {}} />)
    expect(screen.getByText("Carregando...")).toBeInTheDocument()
    // Dá tempo de qualquer chamada acontecer: nenhuma pode ter saído antes da abertura.
    await new Promise((r) => setTimeout(r, 20))
    expect(api.abrirInicio).toHaveBeenCalledTimes(1)
    expect(api.listarPagina).not.toHaveBeenCalled()
    terminar({ desde: "2026-12-14T10:00:00Z", melhores: [], novidades: [] })
    expect(await screen.findByText("Vila Aurora – SP")).toBeInTheDocument()
    expect(api.listarPagina).toHaveBeenCalledTimes(1)
    expect(api.abrirInicio.mock.invocationCallOrder[0]).toBeLessThan(api.listarPagina.mock.invocationCallOrder[0] as number)
  })

  it("carrega a lista mesmo quando a abertura falha", async () => {
    const api = apiFalsa({ imoveis: [ITEM] })
    api.abrirInicio.mockRejectedValueOnce(new ErroApi("servidor do radar fora do ar"))
    render(<Lista api={api} aoAbrir={() => {}} />)
    expect(await screen.findByText("Vila Aurora – SP")).toBeInTheDocument()
    expect(api.listarPagina).toHaveBeenCalledTimes(1)
  })

  it("alterna para o mapa, o hash guarda a visão e a tabela volta", async () => {
    render(<Lista api={apiFalsa({ imoveis: [{ ...ITEM, ...NO_MAPA }] })} />)
    await screen.findByText("Vila Aurora – SP")
    await userEvent.click(screen.getByRole("tab", { name: "Mapa" }))
    expect(await screen.findByTestId("mapa")).toBeInTheDocument()
    expect(window.location.hash).toBe("#/?ver=mapa")
    expect(screen.queryByRole("table")).toBeNull()
    await userEvent.click(screen.getByRole("tab", { name: "Tabela" }))
    expect(await screen.findByRole("table")).toBeInTheDocument()
    expect(screen.queryByTestId("mapa")).toBeNull()
    expect(window.location.hash).toBe("#/")
  })

  it("abre a página já no mapa quando o hash pede", async () => {
    window.location.hash = "#/?ver=mapa"
    render(<Lista api={apiFalsa({ imoveis: [{ ...ITEM, ...NO_MAPA }] })} />)
    expect(await screen.findByTestId("mapa")).toBeInTheDocument()
    expect(screen.getByRole("tab", { name: "Mapa" })).toHaveAttribute("aria-selected", "true")
  })

  it("os filtros da lista valem no mapa", async () => {
    window.location.hash = "#/?ver=mapa"
    const api = apiFalsa({ imoveis: [{ ...ITEM, ...NO_MAPA }] })
    render(<Lista api={api} />)
    await screen.findByTestId("mapa")
    await userEvent.click(screen.getByRole("tab", { name: "Red flag" }))
    expect(api.listarImoveis).toHaveBeenLastCalledWith({ estado: "red_flag" })
    await userEvent.click(screen.getByLabelText("só acompanhados"))
    expect(api.listarImoveis).toHaveBeenLastCalledWith({ estado: "red_flag", acompanhados: true })
    expect(await screen.findByTestId("mapa")).toBeInTheDocument()
  })

  it("trocar de visão não zera os filtros", async () => {
    render(<Lista api={apiFalsa({ imoveis: [{ ...ITEM, ...NO_MAPA }] })} />)
    await screen.findByText("Vila Aurora – SP")
    await userEvent.click(screen.getByRole("tab", { name: "Red flag" }))
    await userEvent.click(screen.getByRole("tab", { name: "Mapa" }))
    await screen.findByTestId("mapa")
    await userEvent.click(screen.getByRole("tab", { name: "Tabela" }))
    await screen.findByRole("table")
    expect(screen.getByRole("tab", { name: "Red flag" })).toHaveAttribute("aria-selected", "true")
  })

  it("no mapa os destaques do topo ficam escondidos", async () => {
    const melhor = { ...ITEM, ...NO_MAPA, novidade: "novo" as const }
    const api = apiFalsa({ imoveis: [melhor], inicio: { desde: "2026-12-14T10:00:00Z", melhores: [melhor], novidades: [] } })
    render(<Lista api={api} />)
    expect(await screen.findByRole("region", { name: "Os melhores agora" })).toBeInTheDocument()
    await userEvent.click(screen.getByRole("tab", { name: "Mapa" }))
    await screen.findByTestId("mapa")
    expect(screen.queryByRole("region", { name: "Os melhores agora" })).toBeNull()
  })
})
