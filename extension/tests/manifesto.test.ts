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
    expect(regras).toHaveLength(1)
    expect(regras[0].action).toEqual({ type: "block" })
    expect(regras[0].condition).toEqual({
      urlFilter: "|http://radar.localhost/",
      resourceTypes: ["main_frame"],
    })
  })
})
