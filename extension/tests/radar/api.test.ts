import { describe, expect, it, vi } from "vitest"
import { ErroApi } from "../../src/api"
import { POR_PAGINA, criarApiPagina } from "../../src/radar/api"
import { CONFIG, DETALHE, ITEM } from "./dados"

function falso(resposta: () => Response) {
  const chamadas: [string, RequestInit | undefined][] = []
  const buscar = (async (u: string, i?: RequestInit) => {
    chamadas.push([u, i])
    return resposta()
  }) as typeof fetch
  return { chamadas, buscar }
}

const json = (v: unknown, status = 200) => () => new Response(JSON.stringify(v), { status })
const corpo = (i: RequestInit | undefined): unknown => JSON.parse(String(i?.body))

describe("criarApiPagina", () => {
  it("lista com filtro e token", async () => {
    const { chamadas, buscar } = falso(json([ITEM]))
    const api = criarApiPagina("http://x:1/", "abc", buscar)
    expect(await api.listarImoveis({ estado: "red_flag", acompanhados: true })).toEqual([ITEM])
    expect(chamadas[0]?.[0]).toBe("http://x:1/imoveis?estado=red_flag&acompanhados=true")
    expect(new Headers(chamadas[0]?.[1]?.headers).get("Authorization")).toBe("Bearer abc")
    await api.listarImoveis()
    expect(chamadas[1]?.[0]).toBe("http://x:1/imoveis")
  })

  it("manda ordem, quase_passou e novos só quando definidos", async () => {
    const { chamadas, buscar } = falso(json([ITEM]))
    const api = criarApiPagina("http://x:1/", "abc", buscar)
    await api.listarImoveis({ ordem: "menor_caixa", quase_passou: true, novos: true })
    expect(chamadas[0]?.[0]).toBe("http://x:1/imoveis?ordem=menor_caixa&quase_passou=true&novos=true")
    await api.listarImoveis({})
    expect(chamadas[1]?.[0]).toBe("http://x:1/imoveis")
  })

  it("lista uma página com o filtro e lê o total do cabeçalho", async () => {
    const { chamadas, buscar } = falso(
      () => new Response(JSON.stringify([ITEM]), { headers: { "X-Total-Count": "123" } }),
    )
    const api = criarApiPagina("http://x:1/", "abc", buscar)
    expect(await api.listarPagina({ estado: "red_flag", uf: "SP" }, 3)).toEqual({ itens: [ITEM], total: 123 })
    expect(chamadas[0]?.[0]).toBe(`http://x:1/imoveis?estado=red_flag&uf=SP&pagina=3&por_pagina=${POR_PAGINA}`)
  })

  it("sem o cabeçalho do total, a página conta os itens que vieram", async () => {
    const { buscar } = falso(json([ITEM]))
    expect(await criarApiPagina("http://x", "t", buscar).listarPagina({}, 1)).toEqual({ itens: [ITEM], total: 1 })
  })

  it("detalha com o número na rota", async () => {
    const { chamadas, buscar } = falso(json(DETALHE))
    expect(await criarApiPagina("http://x", "t", buscar).detalhar("1000000000001")).toEqual(DETALHE)
    expect(chamadas[0]?.[0]).toBe("http://x/imoveis/1000000000001")
  })

  it("lê, salva, simula e troca o perfil da configuração", async () => {
    const { chamadas, buscar } = falso(json(CONFIG))
    const api = criarApiPagina("http://x", "t", buscar)
    await api.lerConfiguracao()
    await api.salvarConfiguracao(CONFIG)
    await api.simular(CONFIG)
    await api.aplicarPerfil("agressivo")
    expect(chamadas.map(([u, i]) => [i?.method ?? "GET", u])).toEqual([
      ["GET", "http://x/configuracao"],
      ["PUT", "http://x/configuracao"],
      ["POST", "http://x/configuracao/simular"],
      ["POST", "http://x/configuracao/perfil"],
    ])
    expect(corpo(chamadas[1]?.[1])).toMatchObject({ regras: CONFIG.regras, localizacao: CONFIG.localizacao })
    expect(corpo(chamadas[3]?.[1])).toEqual({ perfil: "agressivo" })
    expect(new Headers(chamadas[1]?.[1]?.headers).get("Content-Type")).toBe("application/json")
  })

  it("escreve acompanhar, valor de mercado, anotação e reverificação", async () => {
    const { chamadas, buscar } = falso(json(DETALHE))
    const api = criarApiPagina("http://x", "t", buscar)
    await api.acompanhar("1", true)
    await api.gravarValorMercado("1", "200000")
    await api.gravarValorMercado("1", null)
    await api.anotar("1", { data: "2026-12-12", texto: "oi", ocupacao: null })
    await api.reverificar("1")
    expect(chamadas.map(([u, i]) => [i?.method, u, i?.body ? corpo(i) : null])).toEqual([
      ["POST", "http://x/imoveis/1/acompanhar", { acompanhado: true }],
      ["PUT", "http://x/imoveis/1/valor-mercado", { valor: "200000" }],
      ["PUT", "http://x/imoveis/1/valor-mercado", { valor: null }],
      ["POST", "http://x/imoveis/1/anotacoes", { data: "2026-12-12", texto: "oi", ocupacao: null }],
      ["POST", "http://x/imoveis/1/reverificar", null],
    ])
  })

  it("lista, evita e remove lugares", async () => {
    const lugar = { id: 7, uf: "SP", cidade: "Cidade X", bairro: null, criado_em: "2026-12-13T15:00:00+00:00", novo: true }
    const { chamadas, buscar } = falso(json(lugar))
    const api = criarApiPagina("http://x", "t", buscar)
    expect(await api.evitarLugar("SP", "Cidade X", null)).toEqual(lugar)
    await api.listarLugaresEvitados()
    expect(chamadas.map(([u, i]) => [i?.method ?? "GET", u, i?.body ? corpo(i) : null])).toEqual([
      ["POST", "http://x/lugares-evitados", { uf: "SP", cidade: "Cidade X", bairro: null }],
      ["GET", "http://x/lugares-evitados", null],
    ])
  })

  it("lê os municípios de uma UF", async () => {
    const lista = [{ codigo: "3599002", nome: "Serra Inventada" }]
    const { chamadas, buscar } = falso(json(lista))
    expect(await criarApiPagina("http://x", "t", buscar).listarMunicipios("SP")).toEqual(lista)
    expect(chamadas[0]?.[0]).toBe("http://x/municipios/SP")
  })

  it("salva e simula mandando códigos: estados por UF e ITBI por código", async () => {
    const { chamadas, buscar } = falso(json(CONFIG))
    const api = criarApiPagina("http://x", "t", buscar)
    await api.salvarConfiguracao(CONFIG)
    await api.simular(CONFIG)
    const esperado = {
      ...CONFIG,
      preferencias: { ...CONFIG.preferencias, estados: { RS: ["4399001"], SP: [] } },
      custos: { ...CONFIG.custos, itbi_por_municipio: { "4399001": "2.50" } },
    }
    expect(chamadas.map(([u, i]) => [i?.method, u, corpo(i)])).toEqual([
      ["PUT", "http://x/configuracao", esperado],
      ["POST", "http://x/configuracao/simular", esperado],
    ])
  })

  it("remove lugar com DELETE, sem ler corpo (204)", async () => {
    const { chamadas, buscar } = falso(() => new Response(null, { status: 204 }))
    await expect(criarApiPagina("http://x", "t", buscar).removerLugarEvitado(7)).resolves.toBeUndefined()
    expect(chamadas[0]?.[1]?.method).toBe("DELETE")
    expect(chamadas[0]?.[0]).toBe("http://x/lugares-evitados/7")
  })

  it("envia o e-mail da verificação por POST", async () => {
    const resposta = { ok: true, assunto: "Radar: nada mudou", erro: null }
    const { chamadas, buscar } = falso(json(resposta))
    const api = criarApiPagina("http://x", "t", buscar)
    expect(await api.enviarEmailDaVerificacao()).toEqual(resposta)
    expect(chamadas.map(([u, i]) => [i?.method, u])).toEqual([["POST", "http://x/email/verificacao"]])
  })

  it("422 da configuração traz os campos", async () => {
    const detail = [{ campo: "preferencias.percentual_financiado", mensagem: "Input should be less than or equal to 100" }]
    const { buscar } = falso(json({ detail }, 422))
    const erro = (await criarApiPagina("http://x", "t", buscar)
      .salvarConfiguracao(CONFIG)
      .catch((e: unknown) => e)) as ErroApi
    expect(erro).toBeInstanceOf(ErroApi)
    expect(erro.campos).toEqual(detail)
  })

  it("409 sem configuração usa a mensagem do servidor", async () => {
    const { buscar } = falso(json({ detail: "rode `radar configurar` primeiro" }, 409))
    await expect(criarApiPagina("http://x", "t", buscar).listarImoveis()).rejects.toThrow(
      "rode `radar configurar` primeiro",
    )
  })

  it("abre a matrícula guardada numa aba nova, com o token", async () => {
    const { chamadas, buscar } = falso(() => new Response("%PDF-1.4 exemplo", { headers: { "Content-Type": "application/pdf" } }))
    const abrirAba = vi.fn(async () => undefined)
    const criarUrl = vi.fn(() => "blob:exemplo")
    const api = criarApiPagina("http://x", "t", buscar, { abrirAba, criarUrl, revogarUrl: vi.fn() })
    await api.abrirMatricula("1000000000001")
    expect(chamadas[0]?.[0]).toBe("http://x/documentos/1000000000001/matricula")
    expect(new Headers(chamadas[0]?.[1]?.headers).get("Authorization")).toBe("Bearer t")
    expect(criarUrl).toHaveBeenCalledWith(expect.any(Blob))
    expect(abrirAba).toHaveBeenCalledWith("blob:exemplo")
  })

  it("libera a URL de objeto 60 s depois de abrir a aba", async () => {
    vi.useFakeTimers()
    try {
      const { buscar } = falso(() => new Response("%PDF-1.4 exemplo"))
      const revogarUrl = vi.fn()
      const api = criarApiPagina("http://x", "t", buscar, {
        abrirAba: async () => undefined,
        criarUrl: () => "blob:x",
        revogarUrl,
      })
      await api.abrirMatricula("1")
      expect(revogarUrl).not.toHaveBeenCalled()
      vi.advanceTimersByTime(60_000)
      expect(revogarUrl).toHaveBeenCalledWith("blob:x")
    } finally {
      vi.useRealTimers()
    }
  })

  it("libera a URL de objeto mesmo quando a aba não abre", async () => {
    const { buscar } = falso(() => new Response("%PDF-1.4 exemplo"))
    const revogarUrl = vi.fn()
    const api = criarApiPagina("http://x", "t", buscar, {
      abrirAba: async () => {
        throw new Error("aba recusada")
      },
      criarUrl: () => "blob:x",
      revogarUrl,
    })
    await expect(api.abrirMatricula("1")).rejects.toThrow("aba recusada")
    expect(revogarUrl).toHaveBeenCalledWith("blob:x")
  })

  it("matrícula que não está guardada vira erro e não abre aba", async () => {
    const { buscar } = falso(json({ detail: "matrícula não disponível" }, 404))
    const abrirAba = vi.fn(async () => undefined)
    const api = criarApiPagina("http://x", "t", buscar, { abrirAba, criarUrl: () => "blob:x", revogarUrl: vi.fn() })
    await expect(api.abrirMatricula("1")).rejects.toThrow("matrícula não disponível")
    expect(abrirAba).not.toHaveBeenCalled()
  })

  it("abre o início por POST com o token", async () => {
    const inicio = { desde: "2026-12-14T10:00:00Z", melhores: [ITEM], novidades: [] }
    const { chamadas, buscar } = falso(json(inicio))
    const api = criarApiPagina("http://x", "abc", buscar)
    expect(await api.abrirInicio()).toEqual(inicio)
    expect(chamadas.map(([u, i]) => [i?.method, u])).toEqual([["POST", "http://x/inicio"]])
    expect(new Headers(chamadas[0]?.[1]?.headers).get("Authorization")).toBe("Bearer abc")
  })
})
