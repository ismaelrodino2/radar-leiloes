import { act, screen } from "@testing-library/react"
import { afterEach, describe, expect, it } from "vitest"
import type { Root } from "react-dom/client"
import { iniciar } from "../../src/radar/iniciar"
import { apiFalsa } from "./apiFalsa"
import { ITEM } from "./dados"

const RODAPE = "Estudo e triagem, não assessoria jurídica nem financeira."

let raiz: Root | undefined
afterEach(() => {
  act(() => raiz?.unmount())
  raiz = undefined
  document.body.innerHTML = ""
})

function elemento(): HTMLElement {
  const div = document.createElement("div")
  document.body.append(div)
  return div
}

describe("iniciar", () => {
  it("lê a conexão e mostra a página", async () => {
    const api = apiFalsa({ imoveis: [ITEM] })
    await act(async () => {
      raiz = await iniciar(elemento(), async () => ({ url: "http://x", token: "t" }), () => api)
    })
    expect(await screen.findByText("Vila Aurora – SP")).toBeInTheDocument()
  })

  it("falha ao ler a conexão mostra a tela de erro, não uma página em branco", async () => {
    await act(async () => {
      raiz = await iniciar(elemento(), async () => {
        throw new Error("armazenamento indisponível")
      })
    })
    expect(await screen.findByText(/armazenamento indisponível/)).toBeInTheDocument()
    expect(screen.getByText(RODAPE)).toBeInTheDocument()
  })
})
