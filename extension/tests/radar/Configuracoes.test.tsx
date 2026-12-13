import { act, fireEvent, render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"
import { ErroApi } from "../../src/api"
import { MENSAGEM_DINHEIRO } from "../../src/radar/dinheiro"
import { Configuracoes } from "../../src/radar/telas/Configuracoes"
import type { Simulacao } from "../../src/radar/api"
import { apiFalsa } from "./apiFalsa"
import { CONFIG } from "./dados"

afterEach(() => vi.useRealTimers())

/** Deixa o tempo falso andar e as promessas pendentes resolverem dentro do act. */
async function andar(ms: number) {
  await act(() => vi.advanceTimersByTimeAsync(ms))
}

describe("Configuracoes", () => {
  it("espera 300 ms sem mudança e simula uma vez só para mudanças seguidas", async () => {
    vi.useFakeTimers()
    const api = apiFalsa({ configuracao: CONFIG, simulacao: { passam: 3, total: 10 } })
    render(<Configuracoes api={api} />)
    await andar(0)
    await andar(300)
    expect(api.simular).toHaveBeenCalledTimes(1)
    const campo = screen.getByLabelText("Caixa disponível")
    fireEvent.change(campo, { target: { value: "30000" } })
    await andar(100)
    fireEvent.change(campo, { target: { value: "31000" } })
    await andar(299)
    expect(api.simular).toHaveBeenCalledTimes(1)
    await andar(1)
    expect(api.simular).toHaveBeenCalledTimes(2)
    expect(api.simular).toHaveBeenLastCalledWith({
      ...CONFIG,
      preferencias: { ...CONFIG.preferencias, caixa_disponivel: "31000" },
    })
  })

  it("resposta antiga que chega depois não apaga a nova", async () => {
    vi.useFakeTimers()
    const api = apiFalsa({ configuracao: CONFIG, simulacao: { passam: 3, total: 10 } })
    const pendentes: ((s: Simulacao) => void)[] = []
    api.simular.mockImplementation(() => new Promise<Simulacao>((r) => pendentes.push(r)))
    render(<Configuracoes api={api} />)
    await andar(0)
    await andar(300)
    fireEvent.change(screen.getByLabelText("Caixa disponível"), { target: { value: "30000" } })
    await andar(300)
    expect(pendentes).toHaveLength(2)
    await act(async () => pendentes[1]?.({ passam: 5, total: 10 }))
    expect(screen.getByText("5 de 10 imóveis passam")).toBeInTheDocument()
    await act(async () => pendentes[0]?.({ passam: 1, total: 10 }))
    expect(screen.getByText("5 de 10 imóveis passam")).toBeInTheDocument()
    expect(screen.queryByText("1 de 10 imóveis passam")).toBeNull()
  })

  it("contador ao vivo simula sem salvar", async () => {
    const api = apiFalsa({ configuracao: CONFIG, simulacao: { passam: 3, total: 10 } })
    render(<Configuracoes api={api} esperaMs={0} />)
    await userEvent.clear(await screen.findByLabelText("Caixa disponível"))
    await userEvent.type(screen.getByLabelText("Caixa disponível"), "30000")
    expect(await screen.findByText("3 de 10 imóveis passam")).toBeInTheDocument()
    expect(api.simular).toHaveBeenLastCalledWith({
      ...CONFIG,
      preferencias: { ...CONFIG.preferencias, caixa_disponivel: "30000" },
    })
    expect(api.salvarConfiguracao).not.toHaveBeenCalled()
  })

  it("mostra o erro ao lado do campo", async () => {
    const api = apiFalsa({
      configuracao: CONFIG,
      simulacao: { passam: 3, total: 10 },
      erroSalvar: { campo: "preferencias.percentual_financiado", mensagem: "deve ser no máximo 100" },
    })
    render(<Configuracoes api={api} esperaMs={0} />)
    await userEvent.click(await screen.findByRole("button", { name: "Salvar" }))
    expect(await screen.findByText(/no máximo 100/)).toBeInTheDocument()
    expect(screen.getByLabelText("Percentual financiado")).toHaveAccessibleDescription(
      "deve ser no máximo 100",
    )
  })

  it("erro sem campo próprio aparece junto do botão Salvar", async () => {
    const api = apiFalsa({
      configuracao: CONFIG,
      simulacao: { passam: 3, total: 10 },
      erroSalvar: { campo: "preferencias", mensagem: "preco_minimo não pode ser maior que preco_maximo" },
    })
    render(<Configuracoes api={api} esperaMs={0} />)
    await userEvent.click(await screen.findByRole("button", { name: "Salvar" }))
    expect(await screen.findByText(/preco_minimo não pode ser maior que preco_maximo/)).toBeInTheDocument()
  })

  it("salva o formulário inteiro com cidades, ITBI por cidade e switches", async () => {
    const api = apiFalsa({ configuracao: CONFIG, simulacao: { passam: 3, total: 10 } })
    render(<Configuracoes api={api} esperaMs={0} />)
    const cidades = await screen.findByLabelText("Cidades")
    expect(cidades).toHaveValue("CANOAS, PORTO ALEGRE")
    await userEvent.clear(cidades)
    await userEvent.type(cidades, "PORTO ALEGRE")
    const itbi = screen.getByLabelText("ITBI por cidade")
    await userEvent.clear(itbi)
    await userEvent.type(itbi, "PORTO ALEGRE = 3")
    await userEvent.click(screen.getByRole("switch", { name: "gravame" }))
    await userEvent.click(screen.getByRole("switch", { name: "fração ideal" }))
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    expect(api.salvarConfiguracao).toHaveBeenCalledWith({
      ...CONFIG,
      preferencias: { ...CONFIG.preferencias, cidades: ["PORTO ALEGRE"] },
      custos: { ...CONFIG.custos, itbi_por_cidade: { "PORTO ALEGRE": "3" } },
      regras: { ...CONFIG.regras, ligadas: ["ocupado", "fracao_ideal"] },
    })
    expect(await screen.findByText("Salvo.")).toBeInTheDocument()
  })

  it("perfil aplica pela API e atualiza os switches", async () => {
    const agressivo = { ...CONFIG, regras: { ...CONFIG.regras, perfil: "agressivo" as const, ligadas: [] } }
    const api = apiFalsa({ configuracao: CONFIG, simulacao: { passam: 3, total: 10 } })
    api.aplicarPerfil.mockResolvedValueOnce(agressivo)
    render(<Configuracoes api={api} esperaMs={0} />)
    expect(await screen.findByRole("switch", { name: "gravame" })).toBeChecked()
    await userEvent.click(screen.getByRole("button", { name: "agressivo" }))
    expect(api.aplicarPerfil).toHaveBeenCalledWith("agressivo")
    expect(await screen.findByRole("switch", { name: "gravame" })).not.toBeChecked()
  })

  it("simulação inválida mostra o erro no campo e não o contador", async () => {
    const api = apiFalsa({ configuracao: CONFIG, simulacao: { passam: 3, total: 10 } })
    render(<Configuracoes api={api} esperaMs={0} />)
    await screen.findByText("3 de 10 imóveis passam")
    api.simular.mockRejectedValue(
      new ErroApi("o servidor respondeu com erro 422", 422, [
        { campo: "custos.registro_percentual", mensagem: "deve ser no mínimo 0" },
      ]),
    )
    await userEvent.type(screen.getByLabelText("Registro (%)"), "-")
    expect(await screen.findByText("deve ser no mínimo 0")).toBeInTheDocument()
    expect(screen.queryByText("3 de 10 imóveis passam")).toBeNull()
  })

  it("mostra os valores em reais no formato brasileiro", async () => {
    const api = apiFalsa({ configuracao: CONFIG, simulacao: { passam: 3, total: 10 } })
    render(<Configuracoes api={api} esperaMs={0} />)
    expect(await screen.findByLabelText("Caixa disponível")).toHaveValue("61.000,00")
    expect(screen.getByLabelText("Preço mínimo")).toHaveValue("50.000,00")
    expect(screen.getByLabelText("Preço máximo")).toHaveValue("300.000,00")
    expect(screen.getByLabelText("Manutenção mensal")).toHaveValue("775,00")
    expect(screen.getByLabelText("Desconto mínimo (%)")).toHaveValue("10.00")
  })

  it("250.000 é duzentos e cinquenta mil: simula e salva o valor canônico e mostra R$ ao lado", async () => {
    const api = apiFalsa({ configuracao: CONFIG, simulacao: { passam: 3, total: 10 } })
    render(<Configuracoes api={api} esperaMs={0} />)
    const campo = await screen.findByLabelText("Caixa disponível")
    await userEvent.clear(campo)
    await userEvent.type(campo, "250.000")
    expect(await screen.findByText(/R\$\s250\.000,00/)).toBeInTheDocument()
    const esperado = { ...CONFIG, preferencias: { ...CONFIG.preferencias, caixa_disponivel: "250000" } }
    await vi.waitFor(() => expect(api.simular).toHaveBeenLastCalledWith(esperado))
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    expect(api.salvarConfiguracao).toHaveBeenCalledWith(esperado)
  })

  it("dinheiro com ponto nos centavos é recusado na página: não simula nem salva", async () => {
    const api = apiFalsa({ configuracao: CONFIG, simulacao: { passam: 3, total: 10 } })
    render(<Configuracoes api={api} esperaMs={0} />)
    await screen.findByText("3 de 10 imóveis passam")
    const chamadas = api.simular.mock.calls.length
    const campo = screen.getByLabelText("Manutenção mensal")
    await userEvent.clear(campo)
    await userEvent.type(campo, "2.5")
    expect(await screen.findByText(MENSAGEM_DINHEIRO)).toBeInTheDocument()
    expect(campo).toHaveAttribute("aria-invalid", "true")
    expect(campo).toHaveAccessibleDescription(MENSAGEM_DINHEIRO)
    expect(screen.getByText("corrija os campos marcados para ver quantos passam")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    expect(api.salvarConfiguracao).not.toHaveBeenCalled()
    expect(JSON.stringify(api.simular.mock.calls.slice(chamadas))).not.toContain('"manutencao_mensal":"2.5"')
  })

  it("a dica dos percentuais fala de percentual, não de centavos", async () => {
    const api = apiFalsa({ configuracao: CONFIG, simulacao: { passam: 3, total: 10 } })
    render(<Configuracoes api={api} esperaMs={0} />)
    await screen.findByLabelText("Caixa disponível")
    expect(screen.queryByText(/ponto para os centavos/)).toBeNull()
    expect(screen.getByText(/2\.5 para 2,5%/)).toBeInTheDocument()
  })

  it("o mesmo erro do salvar e da simulação aparece uma vez só", async () => {
    const erro = { campo: "preferencias.percentual_financiado", mensagem: "deve ser no máximo 100" }
    const api = apiFalsa({ configuracao: CONFIG, simulacao: { passam: 3, total: 10 }, erroSalvar: erro })
    api.simular.mockRejectedValue(new ErroApi("o servidor respondeu com erro 422", 422, [erro]))
    render(<Configuracoes api={api} esperaMs={0} />)
    expect(await screen.findByText("deve ser no máximo 100")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await vi.waitFor(() => expect(api.salvarConfiguracao).toHaveBeenCalled())
    expect(screen.getAllByText("deve ser no máximo 100")).toHaveLength(1)
    expect(screen.getByLabelText("Percentual financiado")).toHaveAccessibleDescription("deve ser no máximo 100")
  })

  it("avisa que aplicar um perfil grava na hora e troca a folga e a área pelas salvas", async () => {
    const api = apiFalsa({ configuracao: CONFIG, simulacao: { passam: 3, total: 10 } })
    render(<Configuracoes api={api} esperaMs={0} />)
    expect(
      await screen.findByText(
        "Aplicar um perfil grava na hora e troca regras, folga e área: o que você mudou nelas e não salvou se perde.",
      ),
    ).toBeInTheDocument()
  })
})
