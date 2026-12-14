import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"
import { ErroApi } from "../../src/api"
import type { Configuracao, LugarEvitado } from "../../src/radar/api"
import { Configuracoes } from "../../src/radar/telas/Configuracoes"
import { apiFalsa } from "./apiFalsa"
import { CONFIG } from "./dados"

const LUGARES: LugarEvitado[] = [
  { id: 1, cidade: "Cidade Inventada", uf: "SP", bairro: null, criado_em: "2026-12-01T15:00:00+00:00", novo: false },
  { id: 2, cidade: "Cidade Inventada B", uf: "MG", bairro: "Vila Tal", criado_em: "2026-12-13T15:00:00+00:00", novo: false },
]

function ultimaSimulacao(api: ReturnType<typeof apiFalsa>): Configuracao {
  const chamadas = api.simular.mock.calls as unknown as [Configuracao][]
  return chamadas[chamadas.length - 1]![0]
}

describe("Configurações da localização", () => {
  it("os switches das regras de localização aparecem", async () => {
    render(<Configuracoes api={apiFalsa({ configuracao: CONFIG, simulacao: { passam: 1, total: 2 } })} esperaMs={0} />)
    expect(await screen.findByRole("switch", { name: "lugar que você evita" })).toBeInTheDocument()
    expect(screen.getByRole("switch", { name: "localização fraca" })).toBeInTheDocument()
  })

  it("lista os lugares evitados e remove um", async () => {
    const api = apiFalsa({ configuracao: CONFIG, simulacao: { passam: 1, total: 2 }, lugares: LUGARES })
    render(<Configuracoes api={api} esperaMs={0} />)
    const secao = within(await screen.findByRole("region", { name: "Lugares que você evita" }))
    expect(await secao.findByText("Cidade Inventada – SP (cidade inteira)")).toBeInTheDocument()
    expect(secao.getByText("Cidade Inventada B – MG, bairro Vila Tal")).toBeInTheDocument()
    expect(secao.getByText("desde 01/12/2026")).toBeInTheDocument()
    await userEvent.click(secao.getAllByRole("button", { name: "remover" })[0]!)
    expect(api.removerLugarEvitado).toHaveBeenCalledWith(1)
    expect(secao.queryByText("Cidade Inventada – SP (cidade inteira)")).toBeNull()
    expect(secao.getByText("Cidade Inventada B – MG, bairro Vila Tal")).toBeInTheDocument()
  })

  it("lista vazia explica como marcar", async () => {
    render(<Configuracoes api={apiFalsa({ configuracao: CONFIG, simulacao: { passam: 1, total: 2 } })} esperaMs={0} />)
    expect(await screen.findByText(/Nenhum lugar na lista/)).toBeInTheDocument()
  })

  it("trocar um ponto simula com o ponto novo", async () => {
    const api = apiFalsa({ configuracao: CONFIG, simulacao: { passam: 1, total: 2 } })
    render(<Configuracoes api={api} esperaMs={0} />)
    const campo = await screen.findByLabelText("Vila: dentro de vila")
    expect(screen.getByText("padrão: −3", { exact: false })).toBeInTheDocument()
    await userEvent.clear(campo)
    await userEvent.type(campo, "0")
    await screen.findByText("1 de 2 imóveis passam")
    expect(ultimaSimulacao(api).localizacao.pontos.vila_dentro).toBe(0)
    await userEvent.clear(screen.getByLabelText("Limite da nota"))
    await userEvent.type(screen.getByLabelText("Limite da nota"), "-4")
    await screen.findByText("1 de 2 imóveis passam")
    expect(ultimaSimulacao(api).localizacao.limite).toBe(-4)
  })

  it("ponto que não é inteiro vira erro no campo e para o contador", async () => {
    const api = apiFalsa({ configuracao: CONFIG, simulacao: { passam: 1, total: 2 } })
    render(<Configuracoes api={api} esperaMs={0} />)
    const campo = await screen.findByLabelText("Vila: dentro de vila")
    await userEvent.clear(campo)
    await userEvent.type(campo, "1,5")
    expect(screen.getByText("corrija os campos marcados para ver quantos passam")).toBeInTheDocument()
    expect(campo).toHaveAccessibleDescription("use um número inteiro (ex.: -2)")
  })

  it("erro do servidor num ponto aparece no campo da faixa", async () => {
    const api = apiFalsa({
      configuracao: CONFIG,
      simulacao: { passam: 1, total: 2 },
      erroSalvar: { campo: "localizacao.pontos.vila_dentro", mensagem: "deve ser no máximo 5" },
    })
    render(<Configuracoes api={api} esperaMs={0} />)
    await userEvent.click(await screen.findByRole("button", { name: "Salvar" }))
    expect(await screen.findByLabelText("Vila: dentro de vila")).toHaveAccessibleDescription("deve ser no máximo 5")
  })

  it("lugar que já tinha sido removido em outra aba sai da lista", async () => {
    const api = apiFalsa({
      configuracao: CONFIG,
      simulacao: { passam: 1, total: 2 },
      lugares: LUGARES,
      erroRemover: new ErroApi("lugar não está na lista", 404),
    })
    render(<Configuracoes api={api} esperaMs={0} />)
    const secao = within(await screen.findByRole("region", { name: "Lugares que você evita" }))
    await userEvent.click((await secao.findAllByRole("button", { name: "remover" }))[0]!)
    expect(secao.queryByText("Cidade Inventada – SP (cidade inteira)")).toBeNull()
  })

  it("erro da nota sem faixa (cidade procurada negativa) aparece na seção da nota", async () => {
    const api = apiFalsa({
      configuracao: CONFIG,
      simulacao: { passam: 1, total: 2 },
      erroSalvar: { campo: "localizacao", mensagem: "a cidade procurada nunca tira ponto (use 0 ou mais)" },
    })
    render(<Configuracoes api={api} esperaMs={0} />)
    await userEvent.click(await screen.findByRole("button", { name: "Salvar" }))
    const secao = within(screen.getByRole("region", { name: "Nota de localização" }))
    expect(await secao.findByText(/a cidade procurada nunca tira ponto/)).toBeInTheDocument()
    expect(screen.getAllByText(/a cidade procurada nunca tira ponto/)).toHaveLength(1)
  })
})
