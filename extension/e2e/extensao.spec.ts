import { mkdtempSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import path from "node:path"
import { chromium, expect, test as base, type BrowserContext } from "@playwright/test"
import { urlDoTile } from "../src/radar/mapa/fundo"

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
    await expect(aba.getByText("Radar de Leilões").or(aba.getByLabel("Radar de Leilões")).first()).toBeVisible()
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

// Um webmail de mentira: o link do e-mail é clicado a partir de outro site, como no Gmail ou no Hotmail.
const WEBMAIL = "https://webmail.exemplo"
const LINK_RADAR = "http://radar.localhost/"

for (const [caso, href] of [
  ["direto", LINK_RADAR],
  ["por um redirecionamento do webmail", `${WEBMAIL}/sair`],
] as const) {
  test(`link radar.localhost clicado num webmail abre o Radar (${caso})`, async ({ contexto, idExtensao }) => {
    await contexto.route(`${WEBMAIL}/**`, (rota) =>
      rota.request().url().endsWith("/sair")
        ? rota.fulfill({ status: 302, headers: { location: LINK_RADAR } })
        : rota.fulfill({
            contentType: "text/html",
            body: `<a href="${href}" target="_blank" rel="noopener">Abrir o Radar</a>`,
          }),
    )
    const email = await contexto.newPage()
    await email.goto(`${WEBMAIL}/caixa-de-entrada`)
    const [aba] = await Promise.all([contexto.waitForEvent("page"), email.getByText("Abrir o Radar").click()])
    await expect(aba).toHaveURL(`chrome-extension://${idExtensao}/radar.html`)
    await expect(aba.getByText("Radar de Leilões").or(aba.getByLabel("Radar de Leilões")).first()).toBeVisible()
  })
}

test("Radar sem servidor avisa que ele está fora do ar", async ({ contexto, idExtensao }) => {
  const aba = await contexto.newPage()
  await aba.goto(`chrome-extension://${idExtensao}/radar.html`)
  await expect(aba.getByText("servidor do radar fora do ar").first()).toBeVisible()
})

// A sonda do mapa de fundo precisa de internet: só roda com RADAR_E2E_REDE=1. Página de extensão não
// manda Referer e o OpenStreetMap, nesse caso, devolve uma imagem de "acesso bloqueado" com HTTP 200
// (que também carrega como <img>!). Por isso a sonda compara com o que o OSM devolve sem Referer: o
// pedido da página, com a regra do Referer, tem de trazer outro pedaço.
test("o mapa de fundo carrega numa página da extensão", async ({ contexto, idExtensao }) => {
  test.skip(process.env.RADAR_E2E_REDE !== "1", "precisa de internet; rode com RADAR_E2E_REDE=1")
  const aba = await contexto.newPage()
  await aba.goto(`chrome-extension://${idExtensao}/radar.html`)
  const url = urlDoTile(12, 1465, 2407)
  const daPagina = await aba.evaluate(async (u) => {
    const resposta = await fetch(u)
    return { status: resposta.status, bytes: Array.from(new Uint8Array(await (await resposta.blob()).arrayBuffer())) }
  }, url)
  // Sem Referer (a API do Playwright não passa pelas regras do navegador): é o pedido que o OSM bloqueia.
  const semReferer = await contexto.request.get(url)
  const bloqueado = [...(await semReferer.body())]
  expect(daPagina.status).toBe(200)
  expect(daPagina.bytes.length).toBeGreaterThan(0)
  expect(daPagina.bytes).not.toEqual(bloqueado)
})

// O mapa com a API e o fundo de mentira: nada de internet, nada de servidor de verdade.
const PNG_1X1 = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==",
  "base64",
)
const CORS = { "access-control-allow-origin": "*", "access-control-allow-headers": "*" }

function itemDoMapa(numero: string, muda: Record<string, unknown>) {
  return {
    numero,
    cidade: "PORTO ALEGRE",
    uf: "RS",
    bairro: "CENTRO",
    modalidade: "Venda Direta Online",
    preco: "150000.00",
    rotulo_preco: "preço",
    fonte: "caixa",
    site: "Caixa",
    leilao_em: null,
    lance_inicial: null,
    caixa_necessario: "60300.00",
    sobra: "700.00",
    so_pela_folga: false,
    desconto: "20.00",
    desconto_real: null,
    estado: "cabe_no_caixa",
    motivos: [],
    alertas: [],
    red_flags: [],
    informativos: [],
    acompanhado: false,
    verificacao_antiga: false,
    dados_mudaram: false,
    link: "https://venda-imoveis.caixa.gov.br/exemplo",
    nota_localizacao: null,
    localizacao_fraca: false,
    nota_provisoria: false,
    novidade: null,
    queda_percentual: null,
    fotos: [],
    ponto: null,
    precisao_ponto: null,
    motivo_sem_ponto: "nao_achado",
    passou_na_etapa1: true,
    texto_precisao: null,
    quase_passou: false,
    falta_caixa: null,
    novo_na_lista: false,
    ...muda,
  }
}

test("o mapa abre com os pontos e o fundo liso", async ({ contexto, idExtensao }) => {
  const itens = [
    itemDoMapa("1000000000001", {
      ponto: { lat: -30.03, lon: -51.2 },
      precisao_ponto: "numero",
      motivo_sem_ponto: null,
    }),
    itemDoMapa("1000000000002", {
      ponto: { lat: -30.05, lon: -51.18 },
      precisao_ponto: "rua",
      motivo_sem_ponto: null,
      red_flags: [{ regra: "gravame", fonte: "página da Caixa", nota: null }],
    }),
    itemDoMapa("1000000000003", {}),
  ]
  await contexto.route("http://127.0.0.1:9/**", (rota) => {
    const { pathname } = new URL(rota.request().url())
    if (rota.request().method() === "OPTIONS") return rota.fulfill({ status: 204, headers: CORS })
    if (pathname === "/imoveis") return rota.fulfill({ json: itens, headers: CORS })
    if (pathname === "/inicio")
      return rota.fulfill({ json: { desde: "2026-12-14T10:00:00Z", melhores: [], novidades: [] }, headers: CORS })
    return rota.fulfill({ status: 404, json: { detail: "fora do teste" }, headers: CORS })
  })
  await contexto.route("https://tile.openstreetmap.org/**", (rota) =>
    rota.fulfill({ contentType: "image/png", body: PNG_1X1 }),
  )
  const aba = await contexto.newPage()
  const erros: string[] = []
  aba.on("pageerror", (e) => erros.push(e.message))
  await aba.goto(`chrome-extension://${idExtensao}/radar.html#/?ver=mapa`)
  await expect(aba.getByText("Sem ponto no mapa (1)")).toBeVisible()
  await expect(aba.locator(".leaflet-container canvas")).toBeVisible()
  await expect(aba.locator(".leaflet-control-attribution")).toContainText("OpenStreetMap")
  await expect(aba.getByText("endereço não achado no mapa")).toBeVisible()
  expect(erros).toEqual([])
})
