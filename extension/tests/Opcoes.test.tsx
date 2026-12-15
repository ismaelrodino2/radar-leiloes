import { cleanup, render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"
import { Opcoes } from "../src/opcoes/Opcoes"

function stubChrome() {
  const set = vi.fn(async () => undefined)
  vi.stubGlobal("chrome", {
    storage: { local: { get: async (d: object) => d, set } },
  })
  return set
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe("Opcoes", () => {
  it("opções usam rótulos e salvam url e token", async () => {
    const set = stubChrome()
    render(<Opcoes />)
    const url = screen.getByLabelText("URL do servidor")
    await waitFor(() => expect((url as HTMLInputElement).value).toBe("http://127.0.0.1:8765"))
    const token = screen.getByLabelText("Token")
    await userEvent.clear(url)
    await userEvent.type(url, "http://localhost:9000")
    await userEvent.clear(token)
    await userEvent.type(token, "segredo")
    await userEvent.click(screen.getByRole("button", { name: "Salvar" }))
    await waitFor(() => expect(set).toHaveBeenCalledWith({ url: "http://localhost:9000", token: "segredo" }))
    expect(await screen.findByText("Salvo.")).toBeTruthy()
  })

  it("token fica escondido", () => {
    stubChrome()
    render(<Opcoes />)
    expect(screen.getByLabelText("Token").getAttribute("type")).toBe("password")
  })
})
