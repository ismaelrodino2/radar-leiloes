import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import { describe, expect, it } from "vitest"

const ler = (nome: string) =>
  JSON.parse(readFileSync(resolve(import.meta.dirname, "..", "public", nome), "utf8"))

describe("contagem no ícone", () => {
  it("pede a permissão de alarmes", () => {
    expect(ler("manifest.json").permissions).toContain("alarms")
  })
})

describe("ícone da extensão", () => {
  const manifesto = ler("manifest.json")

  it("manifesto aponta os ícones e os arquivos existem", () => {
    expect(Object.keys(manifesto.icons ?? {}).sort()).toEqual(["128", "16", "32", "48"])
    expect(Object.keys(manifesto.action.default_icon ?? {}).sort()).toEqual(["16", "32"])
    const caminhos: string[] = [
      ...Object.values<string>(manifesto.icons ?? {}),
      ...Object.values<string>(manifesto.action.default_icon ?? {}),
    ]
    for (const caminho of caminhos) {
      const bytes = readFileSync(resolve(import.meta.dirname, "..", "public", caminho))
      expect([...bytes.subarray(0, 4)]).toEqual([0x89, 0x50, 0x4e, 0x47])
    }
  })
})

describe("link radar.localhost", () => {
  const manifesto = ler("manifest.json")
  const regras = ler("regras.json")

  it("pede as permissões e o host do link", () => {
    expect(manifesto.permissions).toContain("declarativeNetRequest")
    expect(manifesto.permissions).toContain("webNavigation")
    expect(manifesto.host_permissions).toContain("http://radar.localhost/*")
  })

  it("aponta o arquivo de regras", () => {
    expect(manifesto.declarative_net_request.rule_resources).toEqual([
      { id: "regras", enabled: true, path: "regras.json" },
    ])
  })

  // O Chrome barra o redirecionamento para a página da extensão quando o clique vem de outro
  // site (o webmail). Quem abre o Radar é o worker, e nenhum site pode carregar as páginas dela.
  it("não expõe nenhuma página da extensão a sites", () => {
    expect(manifesto.web_accessible_resources).toBeUndefined()
  })

  it("bloqueia o pedido a radar.localhost, que não tem servidor", () => {
    const bloqueio = regras.find((r: { id: number }) => r.id === 1)
    expect(bloqueio.action).toEqual({ type: "block" })
    expect(bloqueio.condition).toEqual({
      urlFilter: "|http://radar.localhost/",
      resourceTypes: ["main_frame"],
    })
  })

  // Página de extensão não manda Referer, e o OpenStreetMap devolve uma imagem de "acesso bloqueado"
  // (HTTP 200) a quem não se identifica. A regra põe o endereço do projeto como Referer, só nos
  // pedidos dos pedaços do mapa; é a identificação que a política de uso do OSM pede.
  it("identifica o projeto nos pedidos do mapa de fundo do OpenStreetMap", () => {
    expect(manifesto.host_permissions).toContain("https://tile.openstreetmap.org/*")
    const regra = regras.find((r: { id: number }) => r.id === 2)
    expect(regra.action).toEqual({
      type: "modifyHeaders",
      requestHeaders: [
        { header: "referer", operation: "set", value: "https://github.com/ismaelrodino2/radar-leiloes" },
      ],
    })
    expect(regra.condition).toEqual({
      urlFilter: "||tile.openstreetmap.org/",
      resourceTypes: ["image", "xmlhttprequest"],
    })
  })
})
