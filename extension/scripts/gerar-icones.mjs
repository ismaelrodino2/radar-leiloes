// Gera os PNGs do ícone a partir de icones/icone.svg, com o Edge headless do Playwright.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs"
import { resolve } from "node:path"
import { chromium } from "@playwright/test"

const raiz = resolve(import.meta.dirname, "..")
const svg = readFileSync(resolve(raiz, "icones", "icone.svg"), "utf8")
const saida = resolve(raiz, "public", "icons")
mkdirSync(saida, { recursive: true })

const navegador = await chromium.launch({ channel: "msedge", headless: true })
try {
  for (const tamanho of [16, 32, 48, 128]) {
    const pagina = await navegador.newPage({ viewport: { width: tamanho, height: tamanho } })
    const html = `<html><body style="margin:0;background:transparent">${svg.replace(
      /width="128" height="128"/,
      `width="${tamanho}" height="${tamanho}"`,
    )}</body></html>`
    await pagina.setContent(html)
    const png = await pagina.screenshot({ omitBackground: true, type: "png" })
    writeFileSync(resolve(saida, `icone-${tamanho}.png`), png)
    await pagina.close()
  }
} finally {
  await navegador.close()
}
