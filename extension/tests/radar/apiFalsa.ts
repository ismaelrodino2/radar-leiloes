import { vi } from "vitest"
import { ErroApi } from "../../src/api"
import type {
  ApiPagina,
  Configuracao,
  DetalheImovel,
  EnvioEmail,
  ErroCampo,
  ItemImovel,
  LugarEvitado,
  Simulacao,
} from "../../src/radar/api"

interface Opcoes {
  imoveis?: ItemImovel[]
  detalhe?: DetalheImovel
  configuracao?: Configuracao
  simulacao?: Simulacao
  email?: EnvioEmail
  /** Todas as chamadas falham com este erro. */
  falha?: Error
  /** `salvarConfiguracao` responde 422 com este erro de campo. */
  erroSalvar?: ErroCampo
  lugares?: LugarEvitado[]
  /** O que o `evitarLugar` devolve. */
  lugarEvitado?: LugarEvitado
  /** `removerLugarEvitado` falha com este erro. */
  erroRemover?: Error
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
    detalhar: detalhe,
    lerConfiguracao: resposta(o.configuracao),
    salvarConfiguracao: vi.fn(async (c: Configuracao): Promise<Configuracao> => {
      if (o.falha) throw o.falha
      if (o.erroSalvar) throw new ErroApi("o servidor respondeu com erro 422", 422, [o.erroSalvar])
      return c
    }),
    aplicarPerfil: resposta(o.configuracao),
    simular: resposta(o.simulacao),
    acompanhar: resposta(o.detalhe),
    gravarValorMercado: resposta(o.detalhe),
    anotar: resposta(o.detalhe),
    reverificar: resposta(o.detalhe),
    enviarEmailDaVerificacao: resposta(o.email),
    abrirMatricula: vi.fn(async (): Promise<void> => {
      if (o.falha) throw o.falha
    }),
    listarLugaresEvitados: resposta(o.lugares ?? []),
    evitarLugar: vi.fn<(cidade: string, bairro: string | null) => Promise<LugarEvitado>>(async () => {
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
