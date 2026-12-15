import { describe, expect, it } from "vitest"
import { hashDe, lerRota } from "../../src/radar/rotas"

describe("rotas", () => {
  it("lê as rotas", () => {
    expect(lerRota("#/imovel/1000000000001")).toEqual({ tela: "imovel", numero: "1000000000001" })
    expect(lerRota("#/configuracoes")).toEqual({ tela: "configuracoes" })
    expect(lerRota("#/qualquer")).toEqual({ tela: "lista" })
  })

  it("lê a visão do mapa e ignora visão desconhecida", () => {
    expect(lerRota("#/?ver=mapa")).toEqual({ tela: "lista", ver: "mapa" })
    expect(lerRota("#/?ver=outra")).toEqual({ tela: "lista" })
    expect(lerRota("#/?ver=outra")).not.toHaveProperty("ver")
  })

  it("vazio e imóvel sem número vão para a lista", () => {
    expect(lerRota("")).toEqual({ tela: "lista" })
    expect(lerRota("#/")).toEqual({ tela: "lista" })
    expect(lerRota("#/imovel/")).toEqual({ tela: "lista" })
  })

  it("número com escape inválido volta para a lista em vez de quebrar", () => {
    expect(lerRota("#/imovel/%")).toEqual({ tela: "lista" })
    expect(lerRota("#/imovel/%E0%A4%A")).toEqual({ tela: "lista" })
  })

  it("monta o hash de cada rota", () => {
    expect(hashDe({ tela: "lista" })).toBe("#/")
    expect(hashDe({ tela: "imovel", numero: "1000000000001" })).toBe("#/imovel/1000000000001")
    expect(hashDe({ tela: "configuracoes" })).toBe("#/configuracoes")
    expect(hashDe({ tela: "lista", ver: "mapa" })).toBe("#/?ver=mapa")
  })
})
