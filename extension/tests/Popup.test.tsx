import { cleanup, render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"
import { Popup } from "../src/popup/Popup"

// Desmonta antes de tirar o `chrome` falso: o efeito do popup usa o `chrome` ao desmontar.
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe("Popup", () => {
  it("abre a página do Radar numa aba nova", async () => {
    const create = vi.fn(async () => ({}))
    vi.stubGlobal("chrome", {
      storage: {
        session: { get: async () => ({}) },
        onChanged: { addListener: vi.fn(), removeListener: vi.fn() },
      },
      runtime: { getURL: (c: string) => `chrome-extension://id/${c}` },
      tabs: { create },
    })
    render(<Popup />)
    await userEvent.click(screen.getByRole("button", { name: "abrir o Radar" }))
    expect(create).toHaveBeenCalledWith({ url: "chrome-extension://id/radar.html" })
  })
})
