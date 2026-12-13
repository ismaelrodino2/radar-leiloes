import { mkdtempSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import path from "node:path"
import { chromium, expect, test as base, type BrowserContext } from "@playwright/test"

// O Chrome de marca não carrega extensão por linha de comando, e o Chromium do Playwright
// não abre neste Windows; o Edge (já instalado e assinado) carrega. Troque com RADAR_E2E_NAVEGADOR.
const NAVEGADOR = process.env.RADAR_E2E_NAVEGADOR || "msedge"
const DIST = path.resolve(import.meta.dirname, "..", "dist")
// Porta fechada: o teste nunca fala com o `radar api` de verdade.
const SERVIDOR_FORA = "http://127.0.0.1:9"

const test = base.extend<{ contexto: BrowserContext; idExtensao: string }>({
  // eslint-disable-next-line no-empty-pattern
  contexto: async ({}, usar) => {
    const perfil = mkdtempSync(path.join(tmpdir(), "radar-e2e-"))
    const contexto = await chromium.launchPersistentContext(perfil, {
      channel: NAVEGADOR,
      headless: true,
      args: [`--disable-extensions-except=${DIST}`, `--load-extension=${DIST}`],
    })
    await usar(contexto)
    await contexto.close()
    rmSync(perfil, { recursive: true, force: true })
  },
  idExtensao: async ({ contexto }, usar) => {
    const worker = contexto.serviceWorkers()[0] ?? (await contexto.waitForEvent("serviceworker"))
    await worker.evaluate(
      (url) => chrome.storage.local.set({ url, token: "token-de-teste" }),
      SERVIDOR_FORA,
    )
    await usar(new URL(worker.url()).host)
  },
})

for (const pagina of ["popup.html", "radar.html", "opcoes.html"]) {
  test(`${pagina} abre sem erro de JavaScript`, async ({ contexto, idExtensao }) => {
    const aba = await contexto.newPage()
    const erros: string[] = []
    aba.on("pageerror", (e) => erros.push(e.message))
    await aba.goto(`chrome-extension://${idExtensao}/${pagina}`)
    await expect(aba.getByText("Radar de Leilões").first()).toBeVisible()
    expect(erros).toEqual([])
  })
}

test("popup e Radar avisam que é estudo e triagem", async ({ contexto, idExtensao }) => {
  for (const pagina of ["popup.html", "radar.html"]) {
    const aba = await contexto.newPage()
    await aba.goto(`chrome-extension://${idExtensao}/${pagina}`)
    await expect(
      aba.getByText("Estudo e triagem, não assessoria jurídica nem financeira.").first(),
    ).toBeVisible()
  }
})

test("Radar sem servidor avisa que ele está fora do ar", async ({ contexto, idExtensao }) => {
  const aba = await contexto.newPage()
  await aba.goto(`chrome-extension://${idExtensao}/radar.html`)
  await expect(aba.getByText("servidor do radar fora do ar").first()).toBeVisible()
})
