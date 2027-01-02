import { abrirAba } from "../abas"
import { criarChamador } from "../api"

export type { ErroCampo } from "../api"

// Tipos que espelham o JSON da API (backend/src/radar/api/esquemas.py).
// Dinheiro e percentual chegam como texto com 2 casas ("150000.00"); a página só formata.

export type EstadoImovel =
  | "verificado"
  | "cabe_no_caixa"
  | "nao_verificado"
  | "red_flag"
  | "fora_do_funil"
  | "saiu_da_lista"

export type Regra =
  | "nao_aceita_financiamento"
  | "gravame"
  | "condominio_tributos"
  | "fracao_ideal"
  | "matricula_indisponivel"
  | "ocupado"
  | "lugar_evitado"
  | "localizacao_fraca"
  | "terreno"

export type Perfil = "conservador" | "equilibrado" | "agressivo"
export type ResultadoRegra = "passou" | "nao_verificado" | "achou"
export type Ocupacao = "ocupado" | "desocupado"

/** Regra ligada que achou problema (etapa 1, visita ou anotação), e de onde veio. */
export interface RedFlag {
  regra: Regra
  /** Texto para mostrar (ex.: "anotação sua"); nunca decida nada por ele. */
  fonte: string
  nota: string | null
}

export type TipoNovidade = "novo" | "voltou" | "caiu"

export interface ItemImovel {
  numero: string
  cidade: string
  /** Sigla do estado ("RS"); a cidade só existe dentro dele. */
  uf: string
  bairro: string
  modalidade: string
  preco: string
  rotulo_preco: string
  /** De onde veio o imóvel, e o nome do site para mostrar. */
  fonte: "caixa" | "mega"
  site: string
  /** Só nos lotes de leiloeiro: ISO com fuso; `null` na Caixa e quando a página não diz a data. */
  leilao_em: string | null
  /** Só nos lotes de leiloeiro: o preço deles é o valor alvo quando existe. */
  lance_inicial: string | null
  caixa_necessario: string
  sobra: string
  so_pela_folga: boolean
  desconto: string
  desconto_real: string | null
  estado: EstadoImovel
  /** Por que não passou no funil: "estado", "cidade", "preço", "desconto", "caixa" ou uma regra. */
  motivos: string[]
  /** Regras DESLIGADAS que acharam problema: avisam, mas não reprovam. */
  alertas: string[]
  /** Regras ligadas que acharam problema: por que o imóvel é red flag (ou não passou). */
  red_flags: RedFlag[]
  informativos: string[]
  acompanhado: boolean
  verificacao_antiga: boolean
  dados_mudaram: boolean
  link: string
  /** Nota de localização; `null` sem medição ou com o endereço não achado no mapa. */
  nota_localizacao: number | null
  /** A nota está no limite ou abaixo: o único caso em que a coluna fica vermelha. */
  localizacao_fraca: boolean
  /** A nota ainda não foi calibrada (spec da localização, 6.6). */
  nota_provisoria: boolean
  /** Novidade desde a abertura anterior; `null` se não há. */
  novidade: TipoNovidade | null
  /** Queda de preço em % (texto, "8.00"); só vem com `novidade` "caiu". */
  queda_percentual: string | null
  fotos: string[]
  /** Onde o endereço foi achado nos mapas; `null` sem ponto (nunca inventado). */
  ponto: { lat: number; lon: number } | null
  precisao_ponto: PrecisaoPonto | null
  /** Por que não há ponto; `null` quando há. */
  motivo_sem_ponto: MotivoSemPonto | null
  /** Passou na etapa 1: é o servidor que diz, a página não deduz. */
  passou_na_etapa1: boolean
  /** Como o endereço foi achado, em texto (o mesmo do detalhe); `null` sem medição. */
  texto_precisao: string | null
  /** Fora do funil com exatamente um motivo de reprovação da etapa 1 (ainda pode ter red flag das
   * anotações do usuário): o servidor diz, a página não deduz. */
  quase_passou: boolean
  /** Quanto falta de caixa (texto positivo, "2500.00"); só quando o único motivo é o caixa. */
  falta_caixa: string | null
  /** Entrou (ou voltou) na lista desde a última abertura do Radar. */
  novo_na_lista: boolean
}

export type PrecisaoPonto = "numero" | "numero_vizinho" | "rua"
export type MotivoSemPonto =
  | "nao_achado"
  | "nao_medido"
  | "sem_mapa_do_estado"
  | "longe_do_que_procura"

/** A abertura do Radar: os melhores e o que mudou desde a abertura anterior. */
export interface Inicio {
  desde: string
  melhores: ItemImovel[]
  novidades: ItemImovel[]
  /** Só quando há alerta: coleta que falhou, atrasou ou lista parada. */
  aviso_saude?: string | null
}

export interface ParcelaLocalizacao {
  sinal: string
  /** `null` = sinal não verificado. */
  faixa: string | null
  pontos: number
  texto: string
}

/** A nota aberta, sinal por sinal; o link do Google Maps vale mesmo sem nota. */
export interface LocalizacaoDetalhe {
  nota: number | null
  fraca: boolean
  parcial: boolean
  /** `null` = ainda não medido. */
  precisao: string | null
  texto_precisao: string
  parcelas: ParcelaLocalizacao[]
  google_maps: string
  atribuicao: string
  aviso: string
  /** "Nota provisória, ainda não calibrada."; `null` sem nota ou depois da calibração. */
  aviso_calibracao: string | null
}

/** Cidade (bairro `null`) ou bairro que você marcou "nunca mais". */
export interface LugarEvitado {
  id: number
  uf: string
  cidade: string
  bairro: string | null
  criado_em: string
  /** Só no POST: falso quando o lugar já estava na lista (aí não há "desfazer"). */
  novo: boolean
}

export interface FaixaLocalizacao {
  faixa: string
  sinal: string
  rotulo_sinal: string
  rotulo: string
  padrao: number
}

export interface Parcela {
  parcela: string
  valor: string
  /** "CSV + preferência" | "parâmetro seu" | "regra conservadora" */
  origem: string
}

export interface RegistroHistorico {
  evento: string
  registrado_em: string
  preco: string
  desconto: string
}

export interface AchadoDetalhe {
  regra: Regra
  resultado: ResultadoRegra
  /** Texto para mostrar (ex.: "página da Caixa"); nunca decida nada por ele. */
  fonte: string
  nota: string | null
  ligada: boolean
}

export interface Edital {
  codigo: string | null
  data_1o_leilao: string | null
  data_2o_leilao: string | null
  /** Como está escrito no edital; pode vir sem esquema ("www..."). */
  site: string | null
  leiloeiro: string | null
  /** PDF do edital no site da Caixa; `null` sem código. */
  url_caixa: string | null
}

export interface Matricula {
  status: string | null
  /** No site de origem; `null` quando a página do lote não traz a matrícula. */
  url: string | null
  disponivel_local: boolean
  /** Data da certidão, da última leitura por IA (ISO, "2026-08-28"); `null` sem leitura, sem data
   * ou quando a data não aparece no texto lido. */
  data_certidao: string | null
  /** Modelo que leu a matrícula ("ollama:qwen3:8b"); `null` se ainda não foi lida por IA. */
  analisada_por: string | null
  /** Nota de 0 a 1 que o código deu à leitura (texto, "0.60"); `null` sem nota (leitura antiga). */
  confianca: string | null
  /** A nota ficou abaixo do limiar do backend (RADAR_IA_CONFIANCA_MINIMA). */
  confianca_baixa: boolean
  /** Por que a nota perdeu pontos (vazio se não perdeu). */
  motivos_confianca: string[]
}

export interface Anotacao {
  id: number
  data: string
  texto: string
  ocupacao: Ocupacao | null
  criada_em: string
}

export interface DetalheImovel extends ItemImovel {
  caixa: Parcela[]
  historico: RegistroHistorico[]
  /** Por regra, o achado mais grave (o que decide o estado). */
  achados: AchadoDetalhe[]
  /** Cada achado com a sua fonte, lado a lado (página, IA, anotações): é o que a tela mostra. */
  achados_por_fonte: AchadoDetalhe[]
  pendencias: string[]
  motivos_de_interesse: string[]
  edital: Edital | null
  matricula: Matricula
  anotacoes: Anotacao[]
  valor_mercado: string | null
  /** A fila visitaria o imóvel com "verificar de novo" (ativo, passa na etapa 1, página na Caixa). */
  pode_verificar: boolean
  localizacao: LocalizacaoDetalhe
  /** Endereço como veio da fonte. */
  endereco: string
  aceita_financiamento: boolean
  /** Percentual que a pessoa quer financiar (texto); nulo quando ela não quer financiar. */
  financiamento_preferido: string | null
  passou_na_etapa1: boolean
}

/** Município da lista oficial do IBGE (código de 7 dígitos). */
export interface Municipio {
  codigo: string
  nome: string
}

/** ITBI de um município: o percentual vem como texto. */
export interface ItbiMunicipio extends Municipio {
  uf: string
  percentual: string
}

export interface Configuracao {
  preferencias: {
    caixa_disponivel: string
    /** Por UF, as cidades escolhidas; lista vazia = todas as cidades do estado. */
    estados: Record<string, Municipio[]>
    /** As 27 UFs; derivado: o servidor ignora quando a página manda de volta. */
    ufs_disponiveis: string[]
    preco_minimo: string
    preco_maximo: string
    desconto_minimo: string
    financiar: boolean
    percentual_financiado: string
  }
  custos: {
    itbi_percentual_padrao: string
    itbi_por_municipio: ItbiMunicipio[]
    registro_percentual: string
    comissao_leiloeiro_percentual: string
    manutencao_mensal: string
  }
  regras: {
    perfil: Perfil
    /** Derivado pelo servidor; ele ignora este campo quando a página o manda de volta. */
    alterado: boolean
    ligadas: Regra[]
    folga_caixa_percentual: string
    area_minima_m2: string
  }
  /** Limite e pontos da nota de localização (faixa → pontos). */
  localizacao: {
    limite: number
    pontos: Record<string, number>
    /** Rótulos e pontos padrão, na ordem; derivado: o servidor ignora quando a página manda de volta. */
    faixas: FaixaLocalizacao[]
  }
}

export interface Simulacao {
  passam: number
  total: number
}

/** Resultado do e-mail sob demanda; `erro` vem pronto para mostrar. */
export interface EnvioEmail {
  ok: boolean
  assunto: string | null
  erro: string | null
}

/** Itens por página na tabela da lista (o mapa pede a lista inteira). */
export const POR_PAGINA = 50

export interface PaginaImoveis {
  itens: ItemImovel[]
  /** Quantos imóveis o filtro acha, somando todas as páginas. */
  total: number
}

export type OrdemImoveis = "relevancia" | "novos" | "menor_caixa" | "maior_desconto"

export interface FiltroImoveis {
  estado?: EstadoImovel
  cidade?: string
  acompanhados?: boolean
  ordem?: OrdemImoveis
  /** Só quem quase passou (um motivo só); não se combina com `estado`. */
  quase_passou?: boolean
  /** Só o que entrou na lista desde a última abertura. */
  novos?: boolean
  /** Sigla do estado ("RS"): só os imóveis dele. */
  uf?: string
}

export interface NovaAnotacao {
  data: string
  texto: string
  ocupacao: Ocupacao | null
}

/** A configuração como a API recebe: municípios por código, sem os campos derivados da leitura. */
function paraEnviar(c: Configuracao) {
  return {
    ...c,
    preferencias: {
      ...c.preferencias,
      estados: Object.fromEntries(
        Object.entries(c.preferencias.estados).map(([uf, cidades]) => [uf, cidades.map((m) => m.codigo)]),
      ),
    },
    custos: {
      ...c.custos,
      itbi_por_municipio: Object.fromEntries(c.custos.itbi_por_municipio.map((m) => [m.codigo, m.percentual])),
    },
  }
}

export interface ApiPagina {
  listarImoveis(filtro?: FiltroImoveis): Promise<ItemImovel[]>
  /** Uma página da lista (a partir de 1), com o total do filtro. */
  listarPagina(filtro: FiltroImoveis, pagina: number): Promise<PaginaImoveis>
  /** Registra a abertura do Radar e devolve os melhores e as novidades. */
  abrirInicio(): Promise<Inicio>
  detalhar(numero: string): Promise<DetalheImovel>
  lerConfiguracao(): Promise<Configuracao>
  salvarConfiguracao(c: Configuracao): Promise<Configuracao>
  aplicarPerfil(p: Perfil): Promise<Configuracao>
  simular(c: Configuracao): Promise<Simulacao>
  acompanhar(numero: string, acompanhado: boolean): Promise<DetalheImovel>
  gravarValorMercado(numero: string, valor: string | null): Promise<DetalheImovel>
  anotar(numero: string, anotacao: NovaAnotacao): Promise<DetalheImovel>
  reverificar(numero: string): Promise<DetalheImovel>
  /** Manda por e-mail o resultado da última verificação (o play da extensão). */
  enviarEmailDaVerificacao(): Promise<EnvioEmail>
  /** Busca o PDF guardado com o token e abre numa aba nova por uma URL de objeto. */
  abrirMatricula(numero: string): Promise<void>
  listarLugaresEvitados(): Promise<LugarEvitado[]>
  /** Os municípios do IBGE de uma UF, por nome. */
  listarMunicipios(uf: string): Promise<Municipio[]>
  /** "nunca mais": `bairro` nulo é a cidade inteira. O mesmo lugar devolve o que já existe. */
  evitarLugar(uf: string, cidade: string, bairro: string | null): Promise<LugarEvitado>
  removerLugarEvitado(id: number): Promise<void>
}

/** O que `abrirMatricula` usa do navegador; os testes trocam por falsos. */
export interface AmbienteAbas {
  abrirAba(url: string): Promise<unknown>
  criarUrl(blob: Blob): string
  revogarUrl(url: string): void
}

// Tempo para a aba nova carregar o PDF antes de liberar a URL de objeto.
const VIDA_URL_MS = 60_000

const AMBIENTE_CHROME: AmbienteAbas = {
  abrirAba,
  criarUrl: (blob) => URL.createObjectURL(blob),
  revogarUrl: (url) => URL.revokeObjectURL(url),
}

function paramsDaLista(filtro: FiltroImoveis): URLSearchParams {
  const params = new URLSearchParams()
  if (filtro.estado) params.set("estado", filtro.estado)
  if (filtro.cidade) params.set("cidade", filtro.cidade)
  if (filtro.acompanhados !== undefined) params.set("acompanhados", String(filtro.acompanhados))
  if (filtro.ordem !== undefined) params.set("ordem", filtro.ordem)
  if (filtro.quase_passou !== undefined) params.set("quase_passou", String(filtro.quase_passou))
  if (filtro.novos !== undefined) params.set("novos", String(filtro.novos))
  if (filtro.uf) params.set("uf", filtro.uf)
  return params
}

export function criarApiPagina(
  baseUrl: string,
  token: string,
  buscar: typeof fetch = fetch,
  ambiente: AmbienteAbas = AMBIENTE_CHROME,
): ApiPagina {
  const chamar = criarChamador(baseUrl, token, buscar)

  async function ler<T>(caminho: string): Promise<T> {
    return (await (await chamar(caminho)).json()) as T
  }

  async function enviar<T>(metodo: "POST" | "PUT", caminho: string, corpo?: unknown): Promise<T> {
    const init: RequestInit = { method: metodo }
    if (corpo !== undefined) {
      init.headers = { "Content-Type": "application/json" }
      init.body = JSON.stringify(corpo)
    }
    return (await (await chamar(caminho, init)).json()) as T
  }

  const imovel = (numero: string) => `/imoveis/${encodeURIComponent(numero)}`

  return {
    listarImoveis(filtro = {}) {
      const consulta = paramsDaLista(filtro).toString()
      return ler(consulta ? `/imoveis?${consulta}` : "/imoveis")
    },
    async listarPagina(filtro, pagina) {
      const params = paramsDaLista(filtro)
      params.set("pagina", String(pagina))
      params.set("por_pagina", String(POR_PAGINA))
      const resposta = await chamar(`/imoveis?${params.toString()}`)
      const itens = (await resposta.json()) as ItemImovel[]
      const total = Number(resposta.headers.get("X-Total-Count") ?? Number.NaN)
      return { itens, total: Number.isFinite(total) ? total : itens.length }
    },
    abrirInicio: () => enviar("POST", "/inicio"),
    detalhar: (numero) => ler(imovel(numero)),
    lerConfiguracao: () => ler("/configuracao"),
    salvarConfiguracao: (c) => enviar("PUT", "/configuracao", paraEnviar(c)),
    aplicarPerfil: (perfil) => enviar("POST", "/configuracao/perfil", { perfil }),
    simular: (c) => enviar("POST", "/configuracao/simular", paraEnviar(c)),
    acompanhar: (numero, acompanhado) => enviar("POST", `${imovel(numero)}/acompanhar`, { acompanhado }),
    gravarValorMercado: (numero, valor) => enviar("PUT", `${imovel(numero)}/valor-mercado`, { valor }),
    anotar: (numero, anotacao) => enviar("POST", `${imovel(numero)}/anotacoes`, anotacao),
    reverificar: (numero) => enviar("POST", `${imovel(numero)}/reverificar`),
    enviarEmailDaVerificacao: () => enviar("POST", "/email/verificacao"),
    listarLugaresEvitados: () => ler("/lugares-evitados"),
    listarMunicipios: (uf) => ler(`/municipios/${encodeURIComponent(uf)}`),
    evitarLugar: (uf, cidade, bairro) => enviar("POST", "/lugares-evitados", { uf, cidade, bairro }),
    async removerLugarEvitado(id) {
      // 204, sem corpo.
      await chamar(`/lugares-evitados/${id}`, { method: "DELETE" })
    },
    async abrirMatricula(numero) {
      const resposta = await chamar(`/documentos/${encodeURIComponent(numero)}/matricula`)
      const url = ambiente.criarUrl(await resposta.blob())
      let abriu = false
      try {
        await ambiente.abrirAba(url)
        abriu = true
      } finally {
        // Sem aba aberta, libera já; com aba, dá tempo de ela carregar o PDF.
        if (abriu) setTimeout(() => ambiente.revogarUrl(url), VIDA_URL_MS)
        else ambiente.revogarUrl(url)
      }
    },
  }
}
