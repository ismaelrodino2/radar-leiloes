import { describe, expect, it } from "vitest"
import { criarApiRadar, ErroApi } from "../src/api"
import type { VisitaEnviada } from "../src/tipos"

const VISITA: VisitaEnviada = {
  numero: "1",
  url_final: "https://venda-imoveis.caixa.gov.br/x",
  status: "ok",
  texto: "t",
  links: [],
  imagens: [],
  erro: null,
}

function falso(resposta: () => Response) {
  const chamadas: [string, RequestInit | undefined][] = []
  const buscar = (async (u: string, i?: RequestInit) => {
    chamadas.push([u, i])
    return resposta()
  }) as typeof fetch
  return { chamadas, buscar }
}

describe("criarApiRadar", () => {
  it("manda o token e lê a fila", async () => {
    const { chamadas, buscar } = falso(() => new Response("[]"))
    await criarApiRadar("http://127.0.0.1:8765", "abc", buscar).buscarFila()
    expect(chamadas[0]?.[0]).toBe("http://127.0.0.1:8765/fila?limite=10")
    expect(new Headers(chamadas[0]?.[1]?.headers).get("Authorization")).toBe("Bearer abc")
  })

  it("conta as oportunidades com GET /inicio/contagem e o token", async () => {
    const corpo = { oportunidades_novas: 2, melhor: { cidade: "Pelotas", uf: "RS", sobra: "1000.00" } }
    const { chamadas, buscar } = falso(() => new Response(JSON.stringify(corpo)))
    const r = await criarApiRadar("http://x", "abc", buscar).contarOportunidades()
    expect(r).toEqual(corpo)
    expect(chamadas[0]?.[0]).toBe("http://x/inicio/contagem")
    expect(chamadas[0]?.[1]?.method ?? "GET").toBe("GET")
    expect(new Headers(chamadas[0]?.[1]?.headers).get("Authorization")).toBe("Bearer abc")
  })

  it("ignora barra final na URL base", async () => {
    const { chamadas, buscar } = falso(() => new Response("[]"))
    await criarApiRadar("http://x:1/", "t", buscar).buscarFila()
    expect(chamadas[0]?.[0]).toBe("http://x:1/fila?limite=10")
  })

  it("devolve os itens da fila", async () => {
    const { buscar } = falso(() => new Response(JSON.stringify([{ numero: "1", link: "l" }])))
    expect(await criarApiRadar("http://x", "t", buscar).buscarFila()).toEqual([{ numero: "1", link: "l" }])
  })

  it("401 vira mensagem de token", async () => {
    const { buscar } = falso(() => new Response("", { status: 401 }))
    await expect(criarApiRadar("http://x", "t", buscar).buscarFila()).rejects.toThrow("token recusado: confira nas opções")
  })

  it("falha de rede vira servidor fora do ar", async () => {
    const buscar = (async () => {
      throw new TypeError("Failed to fetch")
    }) as typeof fetch
    await expect(criarApiRadar("http://x", "t", buscar).buscarFila()).rejects.toThrow("servidor do radar fora do ar")
    await expect(criarApiRadar("http://x", "t", buscar).buscarFila()).rejects.toBeInstanceOf(ErroApi)
  })

  it("outros erros usam o detail do servidor", async () => {
    const { buscar } = falso(() => new Response(JSON.stringify({ detail: "sem configuração" }), { status: 409 }))
    await expect(criarApiRadar("http://x", "t", buscar).buscarFila()).rejects.toThrow("sem configuração")
  })

  it("sem detail, mensagem genérica com o status", async () => {
    const { buscar } = falso(() => new Response("<html>", { status: 500 }))
    await expect(criarApiRadar("http://x", "t", buscar).buscarFila()).rejects.toThrow("500")
  })

  it("detail de validação (lista) vira mensagem com o status", async () => {
    const { buscar } = falso(() => new Response(JSON.stringify({ detail: [{ msg: "x" }] }), { status: 422 }))
    await expect(criarApiRadar("http://x", "t", buscar).enviarVisita(VISITA)).rejects.toThrow("422")
  })

  it("422 com lista de {campo, mensagem} vira erros de campo", async () => {
    const detail = [{ campo: "preferencias.percentual_financiado", mensagem: "Input should be less than or equal to 100" }]
    const { buscar } = falso(() => new Response(JSON.stringify({ detail }), { status: 422 }))
    const erro = await criarApiRadar("http://x", "t", buscar)
      .enviarVisita(VISITA)
      .catch((e: unknown) => e)
    expect(erro).toBeInstanceOf(ErroApi)
    expect((erro as ErroApi).status).toBe(422)
    expect((erro as ErroApi).campos).toEqual(detail)
  })

  it("erro de rede não tem status nem campos", async () => {
    const buscar = (async () => {
      throw new TypeError("Failed to fetch")
    }) as typeof fetch
    const erro = (await criarApiRadar("http://x", "t", buscar)
      .buscarFila()
      .catch((e: unknown) => e)) as ErroApi
    expect(erro.status).toBeUndefined()
    expect(erro.campos).toEqual([])
  })

  it("envia a visita como JSON por POST", async () => {
    const { chamadas, buscar } = falso(() => new Response(JSON.stringify({ id: 1 }), { status: 201 }))
    await criarApiRadar("http://x", "t", buscar).enviarVisita(VISITA)
    expect(chamadas[0]?.[0]).toBe("http://x/visitas")
    expect(chamadas[0]?.[1]?.method).toBe("POST")
    expect(JSON.parse(String(chamadas[0]?.[1]?.body))).toEqual(VISITA)
    expect(new Headers(chamadas[0]?.[1]?.headers).get("Content-Type")).toBe("application/json")
  })
})
