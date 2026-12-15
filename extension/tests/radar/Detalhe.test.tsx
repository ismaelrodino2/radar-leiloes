import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"
import { ErroApi } from "../../src/api"
import { MENSAGEM_DINHEIRO } from "../../src/radar/dinheiro"
import { Detalhe } from "../../src/radar/telas/Detalhe"
import { apiFalsa } from "./apiFalsa"
import { DETALHE, DETALHE_COM_IA, DETALHE_COM_IA_CONFIANCA_BAIXA } from "./dados"

const NUMERO = "1000000000001"

/** Abre uma aba do detalhe (o conteúdo das outras abas não fica na página). */
async function aba(nome: string) {
  await userEvent.click(await screen.findByRole("tab", { name: nome }))
}

/** O cabeçalho do detalhe (os painéis fechados também estão na página, escondidos). */
async function cabecalho() {
  return within((await screen.findByRole("heading", { level: 1 })).closest("header") as HTMLElement)
}

/** O painel da aba aberta, com o nome da aba. */
function painel(nome: string) {
  return within(screen.getByRole("tabpanel", { name: nome }))
}

describe("Detalhe", () => {
  it("mostra caixa decomposto, selos e pendências", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    expect(await screen.findByText("ocupação: confira")).toBeInTheDocument()
    expect(screen.queryByText(/perfeito/i)).toBeNull()
    await aba("Preço e caixa")
    expect(screen.getByText("regra conservadora")).toBeInTheDocument()
    expect(screen.getAllByText("parâmetro seu").length).toBeGreaterThan(0)
    expect(screen.queryByText(/perfeito/i)).toBeNull()
  })

  it("mostra a cidade com a UF no título e o bairro logo abaixo", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent(/^Vila Aurora – SP$/)
    expect(screen.getByText("CENTRO · RUA EXEMPLO, N. 10")).toBeInTheDocument()
    expect(screen.getByText("Venda Direta Online · imóvel 1000000000001")).toBeInTheDocument()
  })

  it("mostra motivos de interesse, estado e desconto com o aviso", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    expect(await screen.findByText("cabe no seu caixa com sobra de R$ 700,00")).toBeInTheDocument()
    expect(screen.getByText("Verificado pelo radar")).toBeInTheDocument()
    await aba("Preço e caixa")
    expect(screen.getByText("desconto sobre a avaliação do banco; confira o valor de mercado")).toBeInTheDocument()
  })

  it("agrupa os achados por regra com fonte e nota, e marca a regra desligada", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    await aba("Regras")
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
    await aba("Regras")
    const linha = painel("Regras")
      .getByText("anotação de 12/12/2026")
      .closest("tr") as HTMLElement
    expect(within(linha).getByText("red flag")).toHaveClass("text-destructive")
  })

  it("mostra a fonte da IA e a data da certidão", async () => {
    render(<Detalhe numero="1" api={apiFalsa({ detalhe: DETALHE_COM_IA })} />)
    await aba("Regras")
    expect(await screen.findByText(/matrícula, lida por IA/)).toBeInTheDocument()
    await aba("Leilão e documentos")
    expect(screen.getByText(/certidão de 28\/08\/2026 — confira no PDF/)).toBeInTheDocument()
    expect(screen.getByText(/ollama:qwen3:8b/)).toBeInTheDocument()
  })

  it("confiança baixa da IA manda conferir no PDF, com os motivos; confiança boa não avisa", async () => {
    const { unmount } = render(
      <Detalhe numero="1" api={apiFalsa({ detalhe: DETALHE_COM_IA_CONFIANCA_BAIXA })} />,
    )
    await aba("Leilão e documentos")
    expect(
      await screen.findByText(/confiança baixa: confira no PDF \(trecho do R-9 não encontrado\)/),
    ).toBeInTheDocument()
    expect(screen.queryByText(/^verificado$/i)).not.toBeInTheDocument()
    unmount()
    render(<Detalhe numero="1" api={apiFalsa({ detalhe: DETALHE_COM_IA })} />)
    await aba("Regras")
    await screen.findByText(/matrícula, lida por IA/)
    await aba("Leilão e documentos")
    expect(screen.getByText(/ollama:qwen3:8b/)).toBeInTheDocument()
    expect(screen.queryByText(/confiança baixa/)).not.toBeInTheDocument()
  })

  it("sem data conferida no texto, a página não mostra data da certidão", async () => {
    const detalhe = { ...DETALHE_COM_IA, matricula: { ...DETALHE_COM_IA.matricula, data_certidao: null } }
    render(<Detalhe numero="1" api={apiFalsa({ detalhe })} />)
    await aba("Leilão e documentos")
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
    await aba("Regras")
    const regras = painel("Regras")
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
    await aba("Leilão e documentos")
    expect(await screen.findByText("01/02/2027 10:00")).toBeInTheDocument()
    expect(screen.getAllByText("não encontrado no edital")).toHaveLength(2)
    expect(screen.getByRole("link", { name: "www.leiloeiro-exemplo.test/leilao" })).toHaveAttribute(
      "href",
      "https://www.leiloeiro-exemplo.test/leilao",
    )
  })

  it("link do edital no site da Caixa", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    await aba("Leilão e documentos")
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
    // O botão do cabeçalho também vira texto.
    expect(await screen.findByText("página da Caixa ↗")).toBeInTheDocument()
    expect(screen.queryByRole("link", { name: "página da Caixa ↗" })).toBeNull()
    for (const a of screen.queryAllByRole("link")) {
      expect(a.getAttribute("href") ?? "").not.toMatch(/^(javascript|data|vbscript):/i)
    }
    await aba("Leilão e documentos")
    expect(await screen.findByText("javascript://%0aalert(1)")).toBeInTheDocument()
    expect(screen.queryByRole("link", { name: "javascript://%0aalert(1)" })).toBeNull()
    const documentos = painel("Leilão e documentos")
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
    await aba("Leilão e documentos")
    expect(await screen.findByText("Nenhum edital lido para este imóvel.")).toBeInTheDocument()
  })

  it("links para a página da Caixa e a matrícula; a guardada abre pela API", async () => {
    const api = apiFalsa({ detalhe: DETALHE })
    render(<Detalhe numero={NUMERO} api={api} />)
    await aba("Leilão e documentos")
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
    await aba("Leilão e documentos")
    await screen.findByRole("link", { name: "matrícula no site da Caixa" })
    expect(screen.queryByRole("button", { name: "abrir a matrícula guardada" })).toBeNull()
  })

  it("leilão SFI rotula lance mínimo com o aviso", async () => {
    const detalhe = { ...DETALHE, modalidade: "Leilão SFI", rotulo_preco: "lance mínimo" }
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe })} />)
    const topo = await cabecalho()
    expect(topo.getByText(/lance mínimo/)).toBeInTheDocument()
    expect(topo.getByText(/o lance final pode ser maior/)).toBeInTheDocument()
    await aba("Preço e caixa")
    expect(painel("Preço e caixa").getByText(/lance mínimo/)).toBeVisible()
    expect(painel("Preço e caixa").getByText(/o lance final pode ser maior/)).toBeVisible()
  })

  it("mostra histórico, fotos e anotações", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    await aba("Histórico de preço")
    expect(await screen.findByText("entrou")).toBeInTheDocument()
    expect(screen.getByText(/160\.000,00/)).toBeInTheDocument()
    await aba("Fotos")
    expect(screen.getByRole("img")).toHaveAttribute("src", DETALHE.fotos[0])
    await aba("Anotações")
    expect(screen.getByText("passei na frente, parece vazio")).toBeInTheDocument()
    expect(screen.getByText("desocupado")).toBeInTheDocument()
  })

  it("imóvel que saiu da lista abre com histórico e anotações", async () => {
    const detalhe = { ...DETALHE, estado: "saiu_da_lista" as const, motivos_de_interesse: [] }
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe })} />)
    expect(await screen.findByText("Saiu da lista")).toBeInTheDocument()
    await aba("Histórico de preço")
    expect(screen.getByText("entrou")).toBeInTheDocument()
    await aba("Anotações")
    expect(screen.getByText("passei na frente, parece vazio")).toBeInTheDocument()
  })

  it("anota com data, texto e ocupação", async () => {
    const api = apiFalsa({ detalhe: DETALHE })
    render(<Detalhe numero={NUMERO} api={api} hoje="2026-12-12" />)
    await aba("Anotações")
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
    await aba("Anotações")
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
    await aba("Anotações")
    await userEvent.type(await screen.findByLabelText("Anotação"), "x")
    await userEvent.click(screen.getByRole("button", { name: "Anotar" }))
    expect(await screen.findByText(/corpo inválido/)).toBeInTheDocument()
    await aba("Preço e caixa")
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
    await aba("Preço e caixa")
    await userEvent.type(screen.getByLabelText("Valor de mercado"), "200000")
    await userEvent.click(screen.getByRole("button", { name: "salvar valor" }))
    expect(api.gravarValorMercado).toHaveBeenCalledWith(NUMERO, "200000")
  })

  it("valor de mercado anotado aparece ao lado e pode ser apagado", async () => {
    const detalhe = { ...DETALHE, valor_mercado: "200000.00", desconto_real: "25.00", acompanhado: true }
    const api = apiFalsa({ detalhe })
    render(<Detalhe numero={NUMERO} api={api} />)
    await aba("Preço e caixa")
    const preco = painel("Preço e caixa")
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
    await aba("Preço e caixa")
    await userEvent.type(await screen.findByLabelText("Valor de mercado"), "250.000")
    const preco = painel("Preço e caixa")
    expect(preco.getByText(/R\$\s250\.000,00/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "salvar valor" }))
    expect(api.gravarValorMercado).toHaveBeenCalledWith(NUMERO, "250000")
  })

  it("valor de mercado com ponto nos centavos é recusado na própria página", async () => {
    const api = apiFalsa({ detalhe: DETALHE })
    render(<Detalhe numero={NUMERO} api={api} />)
    await aba("Preço e caixa")
    const campo = await screen.findByLabelText("Valor de mercado")
    expect(campo).toHaveAttribute("id", "valor-mercado")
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

  it("mostra a faixa de red flag com a origem e os alertas abaixo", async () => {
    const financiamento = {
      regra: "nao_aceita_financiamento" as const,
      fonte: "página da Caixa",
      nota: "não aceita financiamento habitacional",
    }
    const detalhe = { ...DETALHE, estado: "red_flag" as const, red_flags: [financiamento], alertas: ["gravame"] }
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe })} />)
    const faixa = await screen.findByRole("alert")
    expect(faixa).toHaveTextContent("red flag: não aceita financiamento")
    expect(within(faixa).getByText("página da Caixa (não aceita financiamento habitacional)")).toBeInTheDocument()
    const alerta = screen.getByText("alerta: gravame")
    expect(alerta).toHaveClass("text-destructive")
    // Logo abaixo da faixa.
    expect(faixa.compareDocumentPosition(alerta) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.getAllByRole("alert")).toHaveLength(1)
  })

  it("alerta sem red flag aparece em vermelho sem a faixa", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: { ...DETALHE, alertas: ["gravame"] } })} />)
    expect(await screen.findByText("alerta: gravame")).toHaveClass("text-destructive")
    expect(screen.queryByRole("alert")).toBeNull()
    expect(screen.queryByText(/^red flag:/)).toBeNull()
  })

  it("cabeçalho mostra cidade, endereço, preço grande e os links", async () => {
    const detalhe = { ...DETALHE, cidade: "Porto Alegre", uf: "RS", rotulo_preco: "lance mínimo" }
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe })} />)
    expect(await screen.findByRole("heading", { level: 1, name: "Porto Alegre – RS" })).toBeInTheDocument()
    const topo = await cabecalho()
    expect(topo.getByText(/RUA EXEMPLO, N\. 10/)).toBeInTheDocument()
    const preco = topo.getByText(/150\.000,00/)
    expect(preco).toHaveClass("text-3xl", "font-extrabold", "tabular-nums")
    expect(preco).toBeVisible()
    expect(topo.getByText("lance mínimo")).toBeVisible()
    expect(topo.getByText("o lance final pode ser maior")).toBeVisible()
    expect(screen.getByRole("link", { name: "página da Caixa ↗" })).toHaveAttribute("href", DETALHE.link)
    expect(screen.getByRole("link", { name: "Google Maps ↗" })).toHaveAttribute(
      "href",
      DETALHE.localizacao.google_maps,
    )
    expect(screen.getByRole("link", { name: "← Imóveis" })).toHaveAttribute("href", "#/")
    expect(screen.getByRole("button", { name: "acompanhar" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "verificar de novo" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "enviar por e-mail" })).toBeInTheDocument()
  })

  it("selo bate com o que você pediu só quando passou na etapa 1", async () => {
    const { unmount } = render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    expect(await screen.findByText("✓ bate com o que você pediu")).toHaveClass("bg-marca-suave")
    unmount()
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: { ...DETALHE, passou_na_etapa1: false } })} />)
    await screen.findByRole("heading", { level: 1 })
    expect(screen.queryByText("✓ bate com o que você pediu")).toBeNull()
  })

  it("selo bate com o que você pediu fica neutro com red flag ou saiu da lista", async () => {
    const flag = { regra: "nao_aceita_financiamento" as const, fonte: "página da Caixa", nota: "não aceita" }
    for (const d of [
      { ...DETALHE, estado: "red_flag" as const, red_flags: [flag] },
      { ...DETALHE, estado: "saiu_da_lista" as const },
    ]) {
      const { unmount } = render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: d })} />)
      const selo = await screen.findByText("✓ bate com o que você pediu")
      expect(selo).toHaveClass("bg-muted", "text-muted-foreground")
      expect(selo.className).not.toMatch(/marca/)
      unmount()
    }
  })

  it("selo de novidade aparece no cabeçalho", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: { ...DETALHE, novidade: "novo" } })} />)
    expect(await screen.findByText("NOVO")).toBeInTheDocument()
  })

  it("abas guardam tudo o que o detalhe mostrava", async () => {
    const detalhe = {
      ...DETALHE,
      motivos: ["preço"],
      informativos: ["informativo de exemplo"],
    }
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe })} />)
    // A aba inicial é "Por que".
    expect(await screen.findByRole("tab", { name: "Por que" })).toHaveAttribute("aria-selected", "true")
    const porQue = painel("Por que")
    expect(porQue.getByText("Por que interessa")).toBeInTheDocument()
    expect(porQue.getByText("cabe no seu caixa com sobra de R$ 700,00")).toBeInTheDocument()
    expect(porQue.getByText("Por que não passou no funil")).toBeInTheDocument()
    expect(porQue.getByText("O que continua com você")).toBeInTheDocument()
    expect(porQue.getByText("informativo de exemplo")).toBeInTheDocument()
    await aba("Preço e caixa")
    expect(painel("Preço e caixa").getByText("Reserva para dívidas")).toBeInTheDocument()
    expect(painel("Preço e caixa").getByText("Sobra")).toBeInTheDocument()
    expect(painel("Preço e caixa").getByLabelText("Valor de mercado")).toHaveAttribute("id", "valor-mercado")
    await aba("Localização")
    expect(painel("Localização").getByRole("button", { name: "nunca mais esta cidade" })).toBeInTheDocument()
    await aba("Regras")
    expect(painel("Regras").getByText("nota de exemplo")).toBeInTheDocument()
    await aba("Leilão e documentos")
    expect(painel("Leilão e documentos").getByText("EL00000000CPAEX")).toBeInTheDocument()
    await aba("Histórico de preço")
    expect(painel("Histórico de preço").getByText("entrou")).toBeInTheDocument()
    await aba("Anotações")
    expect(painel("Anotações").getByText("passei na frente, parece vazio")).toBeInTheDocument()
    await aba("Fotos")
    expect(painel("Fotos").getByRole("img", { name: "foto 1 do imóvel em Vila Aurora – SP" })).toHaveAttribute(
      "src",
      DETALHE.fotos[0],
    )
  })

  it("as fotos carregam sob demanda", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    await aba("Fotos")
    expect(painel("Fotos").getByRole("img")).toHaveAttribute("loading", "lazy")
  })

  it("as 4 respostas ficam entre o cabeçalho e as abas", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    const titulo = await screen.findByRole("heading", { level: 1 })
    const respostas = screen.getAllByRole("region")
    expect(respostas.map((r) => r.getAttribute("aria-label"))).toEqual([
      "Localização",
      "Vale mesmo?",
      "Entrada",
      "Financiamento",
    ])
    const abas = screen.getByRole("tablist")
    for (const r of respostas) {
      expect(titulo.compareDocumentPosition(r) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
      expect(r.compareDocumentPosition(abas) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    }
  })

  it("anotar o valor de mercado abre a aba Preço e caixa com o foco no campo", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    await aba("Regras")
    expect(screen.getByRole("tab", { name: "Regras" })).toHaveAttribute("aria-selected", "true")
    await userEvent.click(screen.getByRole("button", { name: "anotar o valor de mercado" }))
    expect(screen.getByRole("tab", { name: "Preço e caixa" })).toHaveAttribute("aria-selected", "true")
    expect(painel("Preço e caixa").getByLabelText("Valor de mercado")).toBeVisible()
    await waitFor(() => expect(document.activeElement?.id).toBe("valor-mercado"))
    // Com a aba Preço já aberta, o link põe o foco de novo.
    await userEvent.click(screen.getByRole("tab", { name: "Preço e caixa" }))
    expect(document.activeElement?.id).not.toBe("valor-mercado")
    await userEvent.click(screen.getByRole("button", { name: "anotar o valor de mercado" }))
    await waitFor(() => expect(document.activeElement?.id).toBe("valor-mercado"))
  })

  it("o que você digitou e não gravou continua lá depois de trocar de aba", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} hoje="2026-12-12" />)
    await aba("Anotações")
    await userEvent.type(screen.getByLabelText("Anotação"), "falar com o síndico")
    await aba("Preço e caixa")
    await userEvent.type(screen.getByLabelText("Valor de mercado"), "250.000")
    await aba("Regras")
    expect(screen.getByLabelText("Anotação")).not.toBeVisible()
    await aba("Anotações")
    expect(painel("Anotações").getByLabelText("Anotação")).toHaveValue("falar com o síndico")
    await aba("Preço e caixa")
    expect(painel("Preço e caixa").getByLabelText("Valor de mercado")).toHaveValue("250.000")
  })

  it("só o painel da aba aberta aparece", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: DETALHE })} />)
    await screen.findByRole("tab", { name: "Por que" })
    expect(screen.getAllByRole("tabpanel")).toHaveLength(1)
    expect(screen.getByText("Por que interessa")).toBeVisible()
    expect(screen.getByText("Reserva para dívidas")).not.toBeVisible()
    await aba("Preço e caixa")
    expect(screen.getAllByRole("tabpanel")).toHaveLength(1)
    expect(screen.getByText("Reserva para dívidas")).toBeVisible()
    expect(screen.getByText("Por que interessa")).not.toBeVisible()
  })

  it("aba Fotos só existe com foto", async () => {
    render(<Detalhe numero={NUMERO} api={apiFalsa({ detalhe: { ...DETALHE, fotos: ["javascript:alert(1)"] } })} />)
    await screen.findByRole("tab", { name: "Por que" })
    expect(screen.queryByRole("tab", { name: "Fotos" })).toBeNull()
    expect(screen.queryByRole("img")).toBeNull()
  })
})
