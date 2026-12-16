import { vi } from "vitest"
import { ErroApi } from "../../src/api"
import type {
  ApiPagina,
  Configuracao,
  DetalheImovel,
  EnvioEmail,
  ErroCampo,
  Inicio,
  FiltroImoveis,
  ItemImovel,
  LugarEvitado,
  Municipio,
  PaginaImoveis,
  Simulacao,
} from "../../src/radar/api"

interface Opcoes {
  imoveis?: ItemImovel[]
  /** Total que `listarPagina` devolve; sem ele, o número de `imoveis`. */
  total?: number
  detalhe?: DetalheImovel
  configuracao?: Configuracao
  simulacao?: Simulacao
  email?: EnvioEmail
  inicio?: Inicio
  /** Todas as chamadas falham com este erro. */
  falha?: Error
  /** `salvarConfiguracao` responde 422 com este erro de campo. */
  erroSalvar?: ErroCampo
  lugares?: LugarEvitado[]
  /** Municípios de cada UF, como o `GET /municipios/{uf}` devolve. */
  municipios?: Record<string, Municipio[]>
  /** O que o `evitarLugar` devolve. */
  lugarEvitado?: LugarEvitado
  /** `removerLugarEvitado` falha com este erro. */
  erroRemover?: Error
}

/** A lista inventada: Vila Aurora existe em dois estados. */
export const MUNICIPIOS: Record<string, Municipio[]> = {
  RS: [{ codigo: "4399001", nome: "Vila Aurora" }],
  SP: [
    { codigo: "3599001", nome: "Vila Aurora" },
    { codigo: "3599002", nome: "Serra Inventada" },
    { codigo: "3599003", nome: "Água Clara do Teste" },
  ],
  MG: [{ codigo: "3199001", nome: "São Teste" }],
}

/** API falsa: cada função é um `vi.fn` que devolve o que o teste pediu. */
export function apiFalsa(o: Opcoes) {
  function resposta<T>(valor: T | undefined) {
    return vi.fn(async (): Promise<T> => {
      if (o.falha) throw o.falha
      if (valor === undefined) throw new ErroApi("sem resposta no teste")
      return valor
    })
  }
  const detalhe = resposta(o.detalhe)
  const api = {
    listarImoveis: resposta(o.imoveis),
    listarPagina: vi.fn<(filtro: FiltroImoveis, pagina: number) => Promise<PaginaImoveis>>(async () => {
      if (o.falha) throw o.falha
      if (o.imoveis === undefined) throw new ErroApi("sem resposta no teste")
      return { itens: o.imoveis, total: o.total ?? o.imoveis.length }
    }),
    abrirInicio: resposta(o.inicio ?? { desde: "2026-12-14T10:00:00Z", melhores: [], novidades: [] }),
    detalhar: detalhe,
    lerConfiguracao: resposta(o.configuracao),
    salvarConfiguracao: vi.fn(async (c: Configuracao): Promise<Configuracao> => {
      if (o.falha) throw o.falha
      if (o.erroSalvar) throw new ErroApi("o servidor respondeu com erro 422", 422, [o.erroSalvar])
      return c
    }),
    aplicarPerfil: resposta(o.configuracao),
    simular: vi.fn<(c: Configuracao) => Promise<Simulacao>>(async () => {
      if (o.falha) throw o.falha
      if (o.simulacao === undefined) throw new ErroApi("sem resposta no teste")
      return o.simulacao
    }),
    acompanhar: resposta(o.detalhe),
    gravarValorMercado: resposta(o.detalhe),
    anotar: resposta(o.detalhe),
    reverificar: resposta(o.detalhe),
    enviarEmailDaVerificacao: resposta(o.email),
    abrirMatricula: vi.fn(async (): Promise<void> => {
      if (o.falha) throw o.falha
    }),
    listarLugaresEvitados: resposta(o.lugares ?? []),
    listarMunicipios: vi.fn(async (uf: string): Promise<Municipio[]> => {
      if (o.falha) throw o.falha
      return o.municipios?.[uf] ?? MUNICIPIOS[uf] ?? []
    }),
    evitarLugar: vi.fn<(uf: string, cidade: string, bairro: string | null) => Promise<LugarEvitado>>(async () => {
      if (o.falha) throw o.falha
      if (o.lugarEvitado === undefined) throw new ErroApi("sem resposta no teste")
      return o.lugarEvitado
    }),
    removerLugarEvitado: vi.fn<(id: number) => Promise<void>>(async () => {
      if (o.falha) throw o.falha
      if (o.erroRemover) throw o.erroRemover
    }),
  } satisfies ApiPagina
  return api
}
