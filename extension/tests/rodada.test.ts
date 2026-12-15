import { describe, expect, it } from "vitest"
import { ErroApi } from "../src/api"
import { classificarLeitura, executarRodada, limitarVisita } from "../src/rodada"
import {
  TempoEsgotado,
  type ApiRadar,
  type ItemFila,
  type LeituraAba,
  type Navegador,
  type VisitaEnviada,
} from "../src/tipos"

const BASE = "https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel="
const item = (n: string): ItemFila => ({ numero: n, link: BASE + n })
const ITEM1 = item("1")
const ITEM2 = item("2")
const ITEM3 = item("3")
const leituraOk = (link: string): LeituraAba => ({
  urlFinal: link,
  texto: "Imóvel residencial em PORTO ALEGRE",
  links: [],
  imagens: [],
})
const LEITURA_DESAFIO: LeituraAba = {
  urlFinal: "https://validate.perfdrive.com/abc",
  texto: "",
  links: [],
  imagens: [],
}

function montar(
  fila: ItemFila[],
  respostas: Record<string, LeituraAba | Error> = {},
  api: Partial<ApiRadar> = {},
) {
  const enviadas: VisitaEnviada[] = []
  const abertas: string[] = []
  const esperas: number[] = []
  const progressos: number[] = []
  const navegador: Navegador = {
    async lerPagina(url) {
      abertas.push(url)
      const r = respostas[url] ?? leituraOk(url)
      if (r instanceof Error) throw r
      return r
    },
  }
  const apiFalsa: ApiRadar = {
    buscarFila: async () => fila,
    contarOportunidades: async () => ({ oportunidades_novas: 0, melhor: null }),
    enviarVisita: async (v) => {
      enviadas.push(v)
    },
    ...api,
  }
  const deps = {
    api: apiFalsa,
    navegador,
    esperar: async (ms: number) => {
      esperas.push(ms)
    },
    aoProgredir: (p: { feitos: number }) => progressos.push(p.feitos),
  }
  return { deps, enviadas, abertas, esperas, progressos }
}

describe("executarRodada", () => {
  it("visita todos, em ordem, com pausa só entre páginas", async () => {
    const { deps, enviadas, esperas } = montar([ITEM1, ITEM2, ITEM3])
    const fim = await executarRodada(deps)
    expect(fim).toEqual({ motivo: "concluida", feitos: 3, total: 3, mensagem: "3 de 3 visitados." })
    expect(enviadas.map((v) => [v.numero, v.status])).toEqual([["1", "ok"], ["2", "ok"], ["3", "ok"]])
    expect(esperas).toEqual([5000, 5000])
  })

  it("fila vazia", async () => {
    const { deps } = montar([])
    expect(await executarRodada(deps)).toEqual({ motivo: "concluida", feitos: 0, total: 0, mensagem: "Nada para verificar." })
  })

  it("para no desafio, envia a visita como desafio e não abre o próximo", async () => {
    const { deps, enviadas, abertas } = montar([ITEM1, ITEM2, ITEM3], { [ITEM2.link]: LEITURA_DESAFIO })
    const fim = await executarRodada(deps)
    expect(fim.motivo).toBe("desafio")
    expect(fim.mensagem).toBe(
      "O site pediu confirmação humana. Rodada parada em 2 de 3; abra a página no Chrome se quiser conferir.",
    )
    expect(enviadas.map((v) => v.status)).toEqual(["ok", "desafio"])
    expect(abertas).toEqual([ITEM1.link, ITEM2.link])
  })

  it("tempo esgotado vira erro e a rodada segue", async () => {
    const { deps, enviadas } = montar([ITEM1, ITEM2], { [ITEM1.link]: new TempoEsgotado("30 s") })
    const fim = await executarRodada(deps)
    expect(fim.mensagem).toBe("2 de 2 visitados (1 com erro).")
    expect(enviadas.map((v) => v.status)).toEqual(["erro", "ok"])
    expect(enviadas[0]?.erro).toContain("30 s")
  })

  it("passa o timeout e a pausa configurados", async () => {
    const tempos: number[] = []
    const { deps, esperas } = montar([ITEM1, ITEM2])
    deps.navegador = { lerPagina: async (u, t) => (tempos.push(t), leituraOk(u)) }
    await executarRodada(deps, { pausaMs: 7, timeoutMs: 99 })
    expect(tempos).toEqual([99, 99])
    expect(esperas).toEqual([7])
  })

  it("link fora da Caixa não abre aba", async () => {
    const { deps, enviadas, abertas } = montar([{ numero: "9", link: "https://outro.site/x" }])
    expect((await executarRodada(deps)).mensagem).toBe("1 de 1 visitados (1 com erro).")
    expect(abertas).toEqual([])
    expect(enviadas[0]?.status).toBe("erro")
  })

  it("servidor fora do ar para a rodada", async () => {
    const { deps } = montar([], {}, { buscarFila: () => Promise.reject(new ErroApi("servidor do radar fora do ar")) })
    expect(await executarRodada(deps)).toMatchObject({ motivo: "api", mensagem: "servidor do radar fora do ar" })
  })

  it("falha ao enviar visita (token recusado) para a rodada", async () => {
    const { deps, abertas } = montar([ITEM1, ITEM2], {}, {
      enviarVisita: () => Promise.reject(new ErroApi("token recusado: confira nas opções")),
    })
    const fim = await executarRodada(deps)
    expect(fim).toMatchObject({ motivo: "api", feitos: 0, mensagem: "token recusado: confira nas opções" })
    expect(abertas).toEqual([ITEM1.link])
  })

  it("erro inesperado ao ler vira visita com erro e segue", async () => {
    const { deps, enviadas } = montar([ITEM1, ITEM2], { [ITEM1.link]: new Error("aba fechada") })
    await executarRodada(deps)
    expect(enviadas.map((v) => v.status)).toEqual(["erro", "ok"])
  })

  it("página sem texto vai como erro e a rodada segue", async () => {
    const vazia: LeituraAba = { ...leituraOk(ITEM1.link), texto: " " }
    const { deps, enviadas } = montar([ITEM1, ITEM2], { [ITEM1.link]: vazia })
    await executarRodada(deps)
    expect(enviadas.map((v) => [v.status, v.erro])).toEqual([
      ["erro", "a página carregou sem texto"],
      ["ok", null],
    ])
    expect(enviadas[0]?.url_final).toBe(ITEM1.link)
  })

  it("informa o progresso", async () => {
    const { deps, progressos } = montar([ITEM1, ITEM2])
    await executarRodada(deps)
    expect(progressos.at(-1)).toBe(2)
  })
})

describe("classificarLeitura", () => {
  it("página com texto é ok", () => {
    expect(classificarLeitura(leituraOk(ITEM1.link))).toEqual({ status: "ok", erro: null })
  })
  it("página sem texto (vazia ou só espaços) é erro: o conteúdo pode não ter sido desenhado", () => {
    for (const texto of ["", "  \n\t "]) {
      expect(classificarLeitura({ ...leituraOk(ITEM1.link), texto })).toEqual({
        status: "erro",
        erro: "a página carregou sem texto",
      })
    }
  })
  it("desafio vence o texto vazio", () => {
    expect(classificarLeitura(LEITURA_DESAFIO)).toEqual({ status: "desafio", erro: null })
  })
})

describe("limitarVisita", () => {
  it("corta texto, links e imagens nos limites do servidor", () => {
    const v: VisitaEnviada = {
      numero: "1",
      url_final: "u".repeat(2500),
      status: "ok",
      texto: "a".repeat(200_005),
      links: Array.from({ length: 2005 }, () => ({
        texto: "t".repeat(600),
        href: "h".repeat(2100),
        onclick: "o".repeat(2100),
      })),
      imagens: Array.from({ length: 205 }, () => "i".repeat(2100)),
      erro: "e".repeat(2100),
    }
    const r = limitarVisita(v)
    expect(r.texto).toHaveLength(200_000)
    expect(r.links).toHaveLength(2000)
    expect(r.links[0]?.texto).toHaveLength(500)
    expect(r.links[0]?.href).toHaveLength(2000)
    expect(r.links[0]?.onclick).toHaveLength(2000)
    expect(r.imagens).toHaveLength(200)
    expect(r.imagens[0]).toHaveLength(2000)
    expect(r.url_final).toHaveLength(2000)
    expect(r.erro).toHaveLength(2000)
  })

  it("não mexe no que já cabe", () => {
    const v: VisitaEnviada = {
      numero: "1", url_final: "u", status: "ok", texto: "t",
      links: [{ texto: "a", href: "b" }], imagens: ["i"], erro: null,
    }
    expect(limitarVisita(v)).toEqual(v)
  })
})
