import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"
import { Lista } from "../../src/radar/telas/Lista"
import { apiFalsa } from "./apiFalsa"
import { ITEM, ITEM_FOLGA } from "./dados"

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
    expect(api.listarImoveis).toHaveBeenLastCalledWith({})
    await userEvent.click(screen.getByRole("tab", { name: "Red flag" }))
    expect(api.listarImoveis).toHaveBeenLastCalledWith({ estado: "red_flag" })
    await userEvent.click(screen.getByLabelText("só acompanhados"))
    expect(api.listarImoveis).toHaveBeenLastCalledWith({ estado: "red_flag", acompanhados: true })
  })

  it("ao trocar de aba some a lista anterior e aparece o carregando", async () => {
    const api = apiFalsa({ imoveis: [ITEM] })
    render(<Lista api={api} />)
    await screen.findByText("Vila Aurora – SP")
    api.listarImoveis.mockImplementationOnce(() => new Promise(() => {}))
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
})
