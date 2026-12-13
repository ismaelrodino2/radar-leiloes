import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import { describe, expect, it } from "vitest"

const ler = (nome: string) =>
  JSON.parse(readFileSync(resolve(import.meta.dirname, "..", "public", nome), "utf8"))

describe("link radar.localhost", () => {
  const manifesto = ler("manifest.json")
  const regras = ler("regras.json")

  it("pede a permissão e o host do link", () => {
    expect(manifesto.permissions).toContain("declarativeNetRequest")
    expect(manifesto.host_permissions).toContain("http://radar.localhost/*")
  })

  it("aponta o arquivo de regras", () => {
    expect(manifesto.declarative_net_request.rule_resources).toEqual([
      { id: "regras", enabled: true, path: "regras.json" },
    ])
  })

  it("libera a página do Radar e seus arquivos só para radar.localhost", () => {
    const recurso = manifesto.web_accessible_resources[0]
    expect(recurso.matches).toEqual(["http://radar.localhost/*"])
    expect(recurso.resources).toEqual(expect.arrayContaining(["radar.html", "assets/*"]))
  })

  it("redireciona radar.localhost para a página do Radar", () => {
    expect(regras).toHaveLength(1)
    expect(regras[0].action).toEqual({ type: "redirect", redirect: { extensionPath: "/radar.html" } })
    expect(regras[0].condition).toEqual({
      urlFilter: "|http://radar.localhost/",
      resourceTypes: ["main_frame"],
    })
  })
})
