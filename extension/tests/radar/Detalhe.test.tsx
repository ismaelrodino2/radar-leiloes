import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"
import { ErroApi } from "../../src/api"
import { MENSAGEM_DINHEIRO } from "../../src/radar/dinheiro"
import { Detalhe } from "../../src/radar/telas/Detalhe"
import { apiFalsa } from "./apiFalsa"
import { DETALHE, DETALHE_COM_IA, DETALHE_COM_IA_CONFIANCA_BAIXA } from "./dados"

const NUMERO = "1000000000001"

describe("Detalhe", () => {
  it("mostra caixa decomposto, selos e pendências", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    expect(await screen.findByText("regra conservadora")).toBeInTheDocument()
    expect(screen.getAllByText("parâmetro seu").length).toBeGreaterThan(0)
    expect(screen.getByText("ocupação: confira")).toBeInTheDocument()
    expect(screen.queryByText(/perfeito/i)).toBeNull()
  })

  it("mostra a cidade com a UF no título", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Vila Aurora – SP · CENTRO")
  })

  it("mostra motivos de interesse, estado e desconto com o aviso", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    expect(await screen.findByText("cabe no seu caixa com sobra de R$ 700,00")).toBeInTheDocument()
    expect(screen.getByText("Verificado pelo radar")).toBeInTheDocument()
    expect(screen.getByText("desconto sobre a avaliação do banco; confira o valor de mercado")).toBeInTheDocument()
  })

  it("agrupa os achados por regra com fonte e nota, e marca a regra desligada", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    const linha = (await screen.findByText("nota de exemplo")).closest("tr") as HTMLElement
    const l = within(linha)
    expect(l.getByText("ocupado")).toBeInTheDocument()
    expect(l.getByText("não verificado")).toBeInTheDocument()
    expect(l.getByText("descrição do CSV")).toBeInTheDocument()
    expect(l.getByText("regra desligada")).toBeInTheDocument()
  })

  it("alertas aparecem em vermelho", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: { ...DETALHE, estado: "red_flag", alertas: ["gravame"] } })} />)
    expect(await screen.findByText("Red flag")).toHaveClass("text-destructive")
    expect(screen.getByText("alerta: gravame")).toHaveClass("text-destructive")
  })

  it("red flags aparecem em vermelho com a fonte, e a regra fica marcada na tabela", async () => {
    const ocupado = { regra: "ocupado" as const, fonte: "anotação sua", nota: "anotação de 12/12/2026" }
    const detalhe = {
      ...DETALHE,
      estado: "red_flag" as const,
      red_flags: [ocupado],
      achados_por_fonte: [
        DETALHE.achados_por_fonte[0]!,
        { ...ocupado, resultado: "achou" as const, ligada: true },
      ],
    }
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe })} />)
    expect(await screen.findByText("red flag: ocupado")).toHaveClass("text-destructive")
    expect(screen.getByText("anotação sua (anotação de 12/12/2026)")).toBeInTheDocument()
    const linha = within(screen.getByRole("region", { name: "Regras" }))
      .getByText("anotação de 12/12/2026")
      .closest("tr") as HTMLElement
    expect(within(linha).getByText("red flag")).toHaveClass("text-destructive")
  })

  it("mostra a fonte da IA e a data da certidão", async () => {
    render(<Detalhe numero="1" api={apiFalsa({ detalhe: DETALHE_COM_IA })} />)
    expect(await screen.findByText(/matrícula, lida por IA/)).toBeInTheDocument()
    expect(screen.getByText(/certidão de 28\/08\/2026 — confira no PDF/)).toBeInTheDocument()
    expect(screen.getByText(/ollama:qwen3:8b/)).toBeInTheDocument()
  })

  it("confiança baixa da IA manda conferir no PDF, com os motivos; confiança boa não avisa", async () => {
    const { unmount } = render(
      <Detalhe numero="1" api={apiFalsa({ detalhe: DETALHE_COM_IA_CONFIANCA_BAIXA })} />,
    )
    expect(
      await screen.findByText(/confiança baixa: confira no PDF \(trecho do R-9 não encontrado\)/),
    ).toBeInTheDocument()
    expect(screen.queryByText(/^verificado$/i)).not.toBeInTheDocument()
    unmount()
    render(<Detalhe numero="1" api={apiFalsa({ detalhe: DETALHE_COM_IA })} />)
    await screen.findByText(/matrícula, lida por IA/)
    expect(screen.queryByText(/confiança baixa/)).not.toBeInTheDocument()
  })

  it("sem data conferida no texto, a página não mostra data da certidão", async () => {
    const detalhe = { ...DETALHE_COM_IA, matricula: { ...DETALHE_COM_IA.matricula, data_certidao: null } }
    render(<Detalhe numero="1" api={apiFalsa({ detalhe })} />)
    expect(
      await screen.findByText(/data da certidão não encontrada no texto — confira no PDF/),
    ).toBeInTheDocument()
    expect(screen.queryByText(/certidão de/)).not.toBeInTheDocument()
  })

  it("página sem gravame e matrícula lida por IA com penhora aparecem lado a lado", async () => {
    const penhora = { regra: "gravame" as const, fonte: "matrícula, lida por IA", nota: "R-4: penhora" }
    const detalhe = {
      ...DETALHE_COM_IA,
      estado: "red_flag" as const,
      red_flags: [penhora],
      achados_por_fonte: [DETALHE.achados_por_fonte[0]!, { ...penhora, resultado: "achou" as const, ligada: true }],
    }
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe })} />)
    const regras = within(await screen.findByRole("region", { name: "Regras" }))
    const pagina = regras.getByText("página da Caixa").closest("tr") as HTMLElement
    expect(within(pagina).getByText("passou")).toBeInTheDocument()
    expect(within(pagina).queryByText("red flag")).toBeNull()
    const ia = regras.getByText("R-4: penhora").closest("tr") as HTMLElement
    expect(within(ia).getByText("matrícula, lida por IA")).toBeInTheDocument()
    expect(within(ia).getByText("confira no PDF")).toBeInTheDocument()
    expect(within(ia).getByText("achou")).toBeInTheDocument()
    expect(within(ia).getByText("red flag")).toHaveClass("text-destructive")
    // A red flag do topo também lembra de conferir no PDF.
    expect(screen.getByText("red flag: gravame").closest("li")).toHaveTextContent("confira no PDF")
    expect(screen.queryByText(/^verificado$/i)).toBeNull()
  })

  it("edital: campo vazio diz que não achou e o site ganha https", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    expect(await screen.findByText("01/02/2027 10:00")).toBeInTheDocument()
    expect(screen.getAllByText("não encontrado no edital")).toHaveLength(2)
    expect(screen.getByRole("link", { name: "www.leiloeiro-exemplo.test/leilao" })).toHaveAttribute(
      "href",
      "https://www.leiloeiro-exemplo.test/leilao",
    )
  })

  it("link do edital no site da Caixa", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    expect(await screen.findByRole("link", { name: "edital (PDF da Caixa)" })).toHaveAttribute(
      "href",
      "https://venda-imoveis.caixa.gov.br/editais/EL00000000CPAEX.PDF",
    )
  })

  it("endereço que não é http nem https vira texto, sem link", async () => {
    const detalhe = {
      ...DETALHE,
      link: "javascript:alert(1)",
      matricula: { ...DETALHE.matricula, url_caixa: "data:text/html,oi" },
      edital: { ...DETALHE.edital!, site: "javascript://%0aalert(1)", url_caixa: "vbscript:x" },
    }
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe })} />)
    expect(await screen.findByText("javascript://%0aalert(1)")).toBeInTheDocument()
    expect(screen.queryByRole("link", { name: "javascript://%0aalert(1)" })).toBeNull()
    const documentos = within(screen.getByRole("region", { name: "Leilão e documentos" }))
    expect(documentos.getByText("página da Caixa")).toBeInTheDocument()
    expect(screen.queryByRole("link", { name: "página da Caixa" })).toBeNull()
    expect(screen.queryByRole("link", { name: "matrícula no site da Caixa" })).toBeNull()
    expect(screen.queryByRole("link", { name: "edital (PDF da Caixa)" })).toBeNull()
    for (const a of screen.queryAllByRole("link")) {
      expect(a.getAttribute("href") ?? "").not.toMatch(/^(javascript|data|vbscript):/i)
    }
  })

  it("sem edital guardado diz isso", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: { ...DETALHE, edital: null } })} />)
    expect(await screen.findByText("Nenhum edital lido para este imóvel.")).toBeInTheDocument()
  })

  it("links para a página da Caixa e a matrícula; a guardada abre pela API", async () => {
    const api = apiFalsa({ detalhe: DETALHE })
    render(<Detalhe numero={NUMERO} api={api} />)
    expect(await screen.findByRole("link", { name: "página da Caixa" })).toHaveAttribute("href", DETALHE.link)
    expect(screen.getByRole("link", { name: "matrícula no site da Caixa" })).toHaveAttribute(
      "href",
      DETALHE.matricula.url_caixa,
    )
    await userEvent.click(screen.getByRole("button", { name: "abrir a matrícula guardada" }))
    expect(api.abrirMatricula).toHaveBeenCalledWith(NUMERO)
  })

  it("sem matrícula guardada não mostra o botão", async () => {
    const detalhe = { ...DETALHE, matricula: { ...DETALHE.matricula, status: null, disponivel_local: false } }
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe })} />)
    await screen.findByRole("link", { name: "matrícula no site da Caixa" })
    expect(screen.queryByRole("button", { name: "abrir a matrícula guardada" })).toBeNull()
  })

  it("leilão SFI rotula lance mínimo com o aviso", async () => {
    const detalhe = { ...DETALHE, modalidade: "Leilão SFI", rotulo_preco: "lance mínimo" }
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe })} />)
    expect(await screen.findByText(/lance mínimo/)).toBeInTheDocument()
    expect(screen.getByText(/o lance final pode ser maior/)).toBeInTheDocument()
  })

  it("mostra histórico, fotos e anotações", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    expect(await screen.findByText("entrou")).toBeInTheDocument()
    expect(screen.getByText(/160\.000,00/)).toBeInTheDocument()
    expect(screen.getByRole("img")).toHaveAttribute("src", DETALHE.fotos[0])
    expect(screen.getByText("passei na frente, parece vazio")).toBeInTheDocument()
    expect(screen.getByText("desocupado")).toBeInTheDocument()
  })

  it("imóvel que saiu da lista abre com histórico e anotações", async () => {
    const detalhe = { ...DETALHE, estado: "saiu_da_lista" as const, motivos_de_interesse: [] }
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe })} />)
    expect(await screen.findByText("Saiu da lista")).toBeInTheDocument()
    expect(screen.getByText("entrou")).toBeInTheDocument()
    expect(screen.getByText("passei na frente, parece vazio")).toBeInTheDocument()
  })

  it("anota com data, texto e ocupação", async () => {
    const api = apiFalsa({ detalhe: DETALHE })
    render(<Detalhe numero={NUMERO} api={api} hoje="2026-12-12" />)
    await userEvent.type(await screen.findByLabelText("Anotação"), "liguei para o condomínio")
    await userEvent.selectOptions(screen.getByLabelText("Ocupação"), "ocupado")
    await userEvent.click(screen.getByRole("button", { name: "Anotar" }))
    expect(api.anotar).toHaveBeenCalledWith(NUMERO, {
      data: "2026-12-12",
      texto: "liguei para o condomínio",
      ocupacao: "ocupado",
    })
  })

  it("erro de validação da anotação aparece ao lado do campo", async () => {
    const api = apiFalsa({ detalhe: DETALHE })
    api.anotar.mockRejectedValueOnce(
      new ErroApi("o servidor respondeu com erro 422", 422, [{ campo: "data", mensagem: "a data não pode ser futura" }]),
    )
    render(<Detalhe numero={NUMERO} api={api} hoje="2026-12-12" />)
    await userEvent.type(await screen.findByLabelText("Anotação"), "x")
    await userEvent.click(screen.getByRole("button", { name: "Anotar" }))
    expect(await screen.findByText("a data não pode ser futura")).toBeInTheDocument()
    expect(screen.getByLabelText("Data")).toHaveAccessibleDescription("a data não pode ser futura")
  })

  it("erro de validação sem campo no formulário aparece como mensagem geral", async () => {
    const api = apiFalsa({ detalhe: DETALHE })
    api.anotar.mockRejectedValueOnce(
      new ErroApi("o servidor respondeu com erro 422", 422, [{ campo: "corpo", mensagem: "corpo inválido" }]),
    )
    api.gravarValorMercado.mockRejectedValueOnce(
      new ErroApi("o servidor respondeu com erro 422", 422, [{ campo: "corpo", mensagem: "valor em formato estranho" }]),
    )
    render(<Detalhe numero={NUMERO} api={api} hoje="2026-12-12" />)
    await userEvent.type(await screen.findByLabelText("Anotação"), "x")
    await userEvent.click(screen.getByRole("button", { name: "Anotar" }))
    expect(await screen.findByText(/corpo inválido/)).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText("Valor de mercado"), "1")
    await userEvent.click(screen.getByRole("button", { name: "salvar valor" }))
    expect(await screen.findByText(/valor em formato estranho/)).toBeInTheDocument()
  })

  it("acompanhar, verificar de novo e valor de mercado chamam a API", async () => {
    const api = apiFalsa({ detalhe: DETALHE })
    render(<Detalhe numero={NUMERO} api={api} />)
    await userEvent.click(await screen.findByRole("button", { name: "acompanhar" }))
    expect(api.acompanhar).toHaveBeenCalledWith(NUMERO, true)
    await userEvent.click(screen.getByRole("button", { name: "verificar de novo" }))
    expect(api.reverificar).toHaveBeenCalledWith(NUMERO)
    await userEvent.type(screen.getByLabelText("Valor de mercado"), "200000")
    await userEvent.click(screen.getByRole("button", { name: "salvar valor" }))
    expect(api.gravarValorMercado).toHaveBeenCalledWith(NUMERO, "200000")
  })

  it("valor de mercado anotado aparece ao lado e pode ser apagado", async () => {
    const detalhe = { ...DETALHE, valor_mercado: "200000.00", desconto_real: "25.00", acompanhado: true }
    const api = apiFalsa({ detalhe })
    render(<Detalhe numero={NUMERO} api={api} />)
    const preco = within(await screen.findByRole("region", { name: "Preço e desconto" }))
    expect(preco.getByText(/desconto real: 25,00%/)).toBeInTheDocument()
    expect(preco.getByText("20,00%")).toBeInTheDocument()
    expect(preco.getByText(/valor de mercado anotado por você: R\$\s200\.000,00/)).toBeInTheDocument()
    expect(preco.getByLabelText("Valor de mercado")).toHaveValue("200.000,00")
    await userEvent.click(screen.getByRole("button", { name: "deixar de acompanhar" }))
    expect(api.acompanhar).toHaveBeenCalledWith(NUMERO, false)
    await userEvent.click(screen.getByRole("button", { name: "apagar valor" }))
    expect(api.gravarValorMercado).toHaveBeenCalledWith(NUMERO, null)
  })

  it("valor de mercado aceita o jeito brasileiro e mostra o valor ao lado", async () => {
    const api = apiFalsa({ detalhe: DETALHE })
    render(<Detalhe numero={NUMERO} api={api} />)
    await userEvent.type(await screen.findByLabelText("Valor de mercado"), "250.000")
    const preco = within(screen.getByRole("region", { name: "Preço e desconto" }))
    expect(preco.getByText(/R\$\s250\.000,00/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "salvar valor" }))
    expect(api.gravarValorMercado).toHaveBeenCalledWith(NUMERO, "250000")
  })

  it("valor de mercado com ponto nos centavos é recusado na própria página", async () => {
    const api = apiFalsa({ detalhe: DETALHE })
    render(<Detalhe numero={NUMERO} api={api} />)
    const campo = await screen.findByLabelText("Valor de mercado")
    await userEvent.type(campo, "2.5")
    await userEvent.click(screen.getByRole("button", { name: "salvar valor" }))
    expect(await screen.findByText(MENSAGEM_DINHEIRO)).toBeInTheDocument()
    expect(campo).toHaveAttribute("aria-invalid", "true")
    expect(campo).toHaveAccessibleDescription(MENSAGEM_DINHEIRO)
    expect(api.gravarValorMercado).not.toHaveBeenCalled()
  })

  it("imóvel desconhecido diz que não achou e leva de volta para a lista", async () => {
    render(<Detalhe numero="9" api={apiFalsa({ falha: new ErroApi("imóvel desconhecido", 404) })} />)
    expect(await screen.findByRole("region", { name: "Imóvel não encontrado" })).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "voltar para a lista" })).toHaveAttribute("href", "#/")
    expect(screen.queryByText(/Não deu para falar com o radar/)).toBeNull()
    expect(screen.queryByText(/confira a URL e o token/)).toBeNull()
  })

  it("sem como entrar na fila, não oferece verificar de novo", async () => {
    const detalhe = { ...DETALHE, estado: "fora_do_funil" as const, pode_verificar: false }
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe })} />)
    await screen.findByRole("button", { name: "acompanhar" })
    expect(screen.queryByRole("button", { name: "verificar de novo" })).toBeNull()
  })

  it("botão enviar por e-mail aparece na barra e mostra o erro", async () => {
    const api = apiFalsa({
      detalhe: DETALHE,
      email: { ok: false, assunto: null, erro: "nenhuma verificação para enviar" },
    })
    render(<Detalhe numero={NUMERO} api={api} />)
    await userEvent.click(await screen.findByRole("button", { name: "enviar por e-mail" }))
    expect(await screen.findByText("nenhuma verificação para enviar")).toBeInTheDocument()
  })
})
