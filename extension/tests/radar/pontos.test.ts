import { describe, expect, it } from "vitest"
import type { ItemImovel } from "../../src/radar/api"
import { corDoItem, montarMapa, textoMotivoSemPonto } from "../../src/radar/mapa/pontos"
import { ITEM } from "./dados"

const RED_FLAG = { regra: "gravame" as const, fonte: "página da Caixa", nota: null }

function com(numero: string, muda: Partial<ItemImovel> = {}): ItemImovel {
  return { ...ITEM, numero, passou_na_etapa1: true, ...muda }
}

const PONTO = { lat: -30.0, lon: -51.2 }

describe("corDoItem", () => {
  it("red flag é vermelho, mesmo que tenha passado", () => {
    expect(corDoItem(com("1", { red_flags: [RED_FLAG] }))).toBe("vermelho")
  })

  it("passou na etapa 1 sem red flag é verde", () => {
    expect(corDoItem(com("1"))).toBe("verde")
  })

  it("quem não passou é cinza", () => {
    expect(corDoItem(com("1", { passou_na_etapa1: false }))).toBe("cinza")
  })
})

describe("montarMapa", () => {
  it("junta imóveis da mesma coordenada num grupo só", () => {
    const itens = [
      com("1", { ponto: PONTO, precisao_ponto: "numero" }),
      com("2", { ponto: { ...PONTO }, precisao_ponto: "numero" }),
      // Muda só a 5ª casa: é outro ponto.
      com("3", { ponto: { lat: -30.0, lon: -51.20001 }, precisao_ponto: "numero" }),
    ]
    const { grupos } = montarMapa(itens, false)
    expect(grupos.map((g) => g.itens.map((i) => i.numero))).toEqual([["1", "2"], ["3"]])
    expect(grupos[0]).toMatchObject({ lat: -30.0, lon: -51.2, chave: "-30.00000,-51.20000" })
  })

  it("a cor do grupo é a mais forte: vermelho, depois verde, depois cinza", () => {
    const grupo = (muda: Partial<ItemImovel>[]) =>
      montarMapa(
        muda.map((m, i) => com(String(i), { ponto: PONTO, precisao_ponto: "numero", ...m })),
        false,
      ).grupos[0]?.cor
    expect(grupo([{}, { red_flags: [RED_FLAG] }])).toBe("vermelho")
    expect(grupo([{ passou_na_etapa1: false }, {}])).toBe("verde")
    expect(grupo([{ passou_na_etapa1: false }, { passou_na_etapa1: false }])).toBe("cinza")
  })

  it("só fica vazado se todos do grupo foram achados só pela rua", () => {
    const grupo = (precisoes: ItemImovel["precisao_ponto"][]) =>
      montarMapa(
        precisoes.map((p, i) => com(String(i), { ponto: PONTO, precisao_ponto: p })),
        false,
      ).grupos[0]
    expect(grupo(["rua", "rua"])?.vazado).toBe(true)
    expect(grupo(["rua", "numero"])?.vazado).toBe(false)
    expect(grupo(["numero_vizinho"])?.vazado).toBe(false)
  })

  it("a chave 'só os que passaram' tira quem não passou do mapa e da lista dos sem ponto", () => {
    const itens = [
      com("1", { ponto: PONTO, precisao_ponto: "numero" }),
      com("2", { ponto: PONTO, precisao_ponto: "numero", passou_na_etapa1: false }),
      com("3", { ponto: null, motivo_sem_ponto: "nao_achado" }),
      com("4", { ponto: null, motivo_sem_ponto: "nao_achado", passou_na_etapa1: false }),
    ]
    const todos = montarMapa(itens, false)
    expect(todos.grupos.flatMap((g) => g.itens.map((i) => i.numero))).toEqual(["1", "2"])
    expect(todos.semPonto.map((i) => i.numero)).toEqual(["3", "4"])
    const soPassaram = montarMapa(itens, true)
    expect(soPassaram.grupos.flatMap((g) => g.itens.map((i) => i.numero))).toEqual(["1"])
    expect(soPassaram.semPonto.map((i) => i.numero)).toEqual(["3"])
  })

  it("com ninguém passando, grupos e sem ponto vêm vazios", () => {
    const itens = [com("1", { ponto: PONTO, precisao_ponto: "numero", passou_na_etapa1: false })]
    expect(montarMapa(itens, true)).toEqual({ grupos: [], semPonto: [] })
  })

  it("ponto nulo vai para os sem ponto; coordenada zero é um ponto válido", () => {
    const { grupos, semPonto } = montarMapa(
      [
        com("1", { ponto: null, motivo_sem_ponto: "nao_medido" }),
        com("2", { ponto: { lat: 0, lon: 0 }, precisao_ponto: "numero" }),
      ],
      false,
    )
    expect(semPonto.map((i) => i.numero)).toEqual(["1"])
    expect(grupos).toHaveLength(1)
  })
})

describe("textoMotivoSemPonto", () => {
  it("traduz os dois motivos que o servidor manda", () => {
    expect(textoMotivoSemPonto("nao_achado")).toBe("endereço não achado no mapa")
    expect(textoMotivoSemPonto("nao_medido")).toBe("ainda sem medição de localização")
    expect(textoMotivoSemPonto("sem_mapa_do_estado")).toBe("ainda sem mapa deste estado")
    expect(textoMotivoSemPonto("longe_do_que_procura")).toBe("longe do que você procura")
  })
})
