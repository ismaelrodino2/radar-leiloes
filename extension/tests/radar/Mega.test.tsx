import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"
import { CartaoDestaque, CartaoNovidade } from "../../src/radar/inicio"
import { Detalhe } from "../../src/radar/telas/Detalhe"
import { Lista } from "../../src/radar/telas/Lista"
import { apiFalsa } from "./apiFalsa"
import { DETALHE, DETALHE_MEGA, ITEM } from "./dados"

const LEILAO = "leilão em 12/01/2027 11:50 · lance inicial R$ 117.800,00"
const SEM_ESPACO_FIXO = (texto: string) => texto.replaceAll("\u00a0", " ")

function abrir(detalhe = DETALHE_MEGA) {
  render(<Detalhe numero={detalhe.numero} api={apiFalsa({ detalhe })} hoje="2027-01-02" />)
}

describe("lote do Mega Leilões", () => {
  it("o detalhe diz de onde veio, quando é o leilão e quanto é o lance inicial", async () => {
    abrir()
    expect(await screen.findByRole("link", { name: "página do Mega Leilões ↗" })).toHaveAttribute("href", DETALHE_MEGA.link)
    expect(screen.getByText(LEILAO, { normalizer: SEM_ESPACO_FIXO })).toBeInTheDocument()
    expect(screen.getAllByText("o lance final pode ser maior").length).toBeGreaterThan(0)
    expect(screen.queryByRole("link", { name: /da Caixa/ })).toBeNull()
    expect(screen.queryByRole("button", { name: "verificar de novo" })).toBeNull()
  })

  it("os documentos levam ao site do Mega", async () => {
    abrir()
    await userEvent.click(await screen.findByRole("tab", { name: "Leilão e documentos" }))
    expect(screen.getByRole("link", { name: "matrícula no site do Mega Leilões" })).toHaveAttribute(
      "href",
      DETALHE_MEGA.matricula.url,
    )
    expect(screen.getByText("(indisponível no site)")).toBeInTheDocument()
  })

  it("sem matrícula na página, diz isso em vez de um link", async () => {
    abrir({ ...DETALHE_MEGA, matricula: { ...DETALHE_MEGA.matricula, url: null, status: null } })
    await userEvent.click(await screen.findByRole("tab", { name: "Leilão e documentos" }))
    expect(screen.getByText("A página do lote não traz a matrícula.")).toBeInTheDocument()
    expect(screen.queryByRole("link", { name: /matrícula/ })).toBeNull()
  })

  it("sem data, o leilão fica como não informado", async () => {
    abrir({ ...DETALHE_MEGA, leilao_em: null })
    expect(await screen.findByText(/data do leilão não informada/)).toBeInTheDocument()
  })

  it("imóvel da Caixa não ganha linha de leilão", async () => {
    abrir(DETALHE)
    expect(await screen.findByRole("link", { name: "página da Caixa ↗" })).toBeInTheDocument()
    expect(screen.queryByText(/lance inicial/)).toBeNull()
  })

  it("a lista e os cartões do início trazem a data do leilão", async () => {
    const lote = { ...ITEM, numero: "MEGA-1", fonte: "mega" as const, site: "Mega Leilões" }
    const item = { ...lote, leilao_em: DETALHE_MEGA.leilao_em, lance_inicial: "117800.00" }
    const { unmount } = render(<Lista api={apiFalsa({ imoveis: [item, ITEM] })} />)
    const linha = (await screen.findByRole("link", { name: "MEGA-1" })).closest("tr") as HTMLElement
    expect(within(linha).getByText(/Mega Leilões/)).toBeInTheDocument()
    expect(within(linha).getByText(LEILAO, { normalizer: SEM_ESPACO_FIXO })).toBeInTheDocument()
    unmount()
    render(
      <>
        <CartaoDestaque item={item} posicao={1} grande />
        <CartaoNovidade item={item} />
      </>,
    )
    expect(screen.getAllByText(LEILAO, { normalizer: SEM_ESPACO_FIXO })).toHaveLength(2)
  })
})
