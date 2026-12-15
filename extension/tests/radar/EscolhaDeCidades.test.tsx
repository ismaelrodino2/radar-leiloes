import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { useState } from "react"
import { describe, expect, it, vi } from "vitest"
import type { Municipio } from "../../src/radar/api"
import { EscolhaDeCidades } from "../../src/radar/telas/EscolhaDeCidades"
import { apiFalsa } from "./apiFalsa"

const VILA_SP: Municipio = { codigo: "3599001", nome: "Vila Aurora" }

function Caixa({ inicial = [], aoMudar }: { inicial?: Municipio[]; aoMudar?: (m: Municipio[]) => void }) {
  const [escolhidas, setEscolhidas] = useState(inicial)
  return (
    <EscolhaDeCidades
      uf="SP"
      escolhidas={escolhidas}
      api={apiFalsa({})}
      onMudar={(m) => {
        setEscolhidas(m)
        aoMudar?.(m)
      }}
    />
  )
}

describe("EscolhaDeCidades", () => {
  it("sem nenhuma cidade mostra '(todas as cidades)'", () => {
    render(<Caixa />)
    expect(screen.getByText("(todas as cidades)")).toBeInTheDocument()
  })

  it("digitar 'vila' mostra Vila Aurora; clicar adiciona o badge", async () => {
    const aoMudar = vi.fn()
    render(<Caixa aoMudar={aoMudar} />)
    await userEvent.type(screen.getByLabelText("Cidades de SP"), "vila")
    await userEvent.click(await screen.findByRole("option", { name: "Vila Aurora" }))
    expect(aoMudar).toHaveBeenLastCalledWith([VILA_SP])
    expect(screen.getByText("Vila Aurora")).toBeInTheDocument()
    expect(screen.queryByText("(todas as cidades)")).toBeNull()
    expect(screen.getByLabelText("Cidades de SP")).toHaveValue("")
  })

  it("busca por prefixo e sem acento, só na lista da UF", async () => {
    render(<Caixa />)
    const campo = screen.getByLabelText("Cidades de SP")
    await userEvent.type(campo, "agua")
    expect(await screen.findByRole("option", { name: "Água Clara do Teste" })).toBeInTheDocument()
    expect(screen.queryByRole("option", { name: "Vila Aurora" })).toBeNull()
    await userEvent.clear(campo)
    await userEvent.type(campo, "clara")
    expect(screen.queryByRole("option")).toBeNull()
  })

  it("o × remove a cidade", async () => {
    const aoMudar = vi.fn()
    render(<Caixa inicial={[VILA_SP]} aoMudar={aoMudar} />)
    await userEvent.click(screen.getByRole("button", { name: "remover Vila Aurora" }))
    expect(aoMudar).toHaveBeenLastCalledWith([])
    expect(screen.getByText("(todas as cidades)")).toBeInTheDocument()
  })

  it("Enter com texto fora da lista não adiciona nada", async () => {
    const aoMudar = vi.fn()
    render(<Caixa aoMudar={aoMudar} />)
    await screen.findByLabelText("Cidades de SP")
    await userEvent.type(screen.getByLabelText("Cidades de SP"), "Cidade Que Nao Existe{Enter}")
    expect(aoMudar).not.toHaveBeenCalled()
    expect(screen.getByText("(todas as cidades)")).toBeInTheDocument()
  })

  it("Enter com texto que está na lista adiciona a cidade; as já escolhidas não voltam a ser sugeridas", async () => {
    const aoMudar = vi.fn()
    render(<Caixa aoMudar={aoMudar} />)
    await userEvent.type(screen.getByLabelText("Cidades de SP"), "serra")
    await screen.findByRole("option", { name: "Serra Inventada" })
    await userEvent.type(screen.getByLabelText("Cidades de SP"), "{Enter}")
    expect(aoMudar).toHaveBeenLastCalledWith([{ codigo: "3599002", nome: "Serra Inventada" }])
    await userEvent.type(screen.getByLabelText("Cidades de SP"), "serra")
    expect(screen.queryByRole("option")).toBeNull()
  })

  it("pede a lista da UF à API", async () => {
    const api = apiFalsa({})
    render(<EscolhaDeCidades uf="MG" escolhidas={[]} onMudar={() => {}} api={api} />)
    await screen.findByLabelText("Cidades de MG")
    expect(api.listarMunicipios).toHaveBeenCalledWith("MG")
  })
})
