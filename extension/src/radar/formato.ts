import type { EstadoImovel, Regra, ResultadoRegra } from "./api"

// Só formata o que a API devolve; nenhuma regra de negócio mora aqui.

const REAIS = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" })
// Compacto corta em vez de arredondar (nunca exagera a sobra) e deixa uma casa abaixo de 10:
// 1.500 → "R$ 1,5 mil", 9.999 → "R$ 9,9 mil", 38.400 → "R$ 38 mil", 999.999 → "R$ 999 mil".
const REAIS_CURTO = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "BRL",
  notation: "compact",
  roundingMode: "trunc",
})
// Falta (valor negativo): corta para longe do zero, para a falta nunca parecer menor.
const REAIS_CURTO_FALTA = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "BRL",
  notation: "compact",
  roundingMode: "expand",
})
const PERCENTUAL = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const DATA_HORA = new Intl.DateTimeFormat("pt-BR", {
  timeZone: "America/Sao_Paulo",
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
})

export const AVISO_DESCONTO = "desconto sobre a avaliação do banco; confira o valor de mercado"
export const AVISO_LANCE = "o lance final pode ser maior"
export const RODAPE = "Estudo e triagem, não assessoria jurídica nem financeira."
export const NAO_ENCONTRADO_NO_EDITAL = "não encontrado no edital"

/** "página da Caixa", "no site do Mega Leilões": a preposição muda com o nome. */
export function doSite(item: { fonte: "caixa" | "mega"; site: string }): string {
  return item.fonte === "caixa" ? `da ${item.site}` : `do ${item.site}`
}

/** "leilão em 12/01/2027 11:50 · lance inicial R$ ..."; `null` fora dos lotes de leiloeiro. */
export function textoDoLeilao(item: { leilao_em: string | null; lance_inicial: string | null }): string | null {
  if (item.lance_inicial === null) return null
  const quando = item.leilao_em === null ? "data do leilão não informada" : `leilão em ${formatarData(item.leilao_em)}`
  return `${quando} · lance inicial ${formatarReais(item.lance_inicial)}`
}

/** "Vila Aurora – SP": a mesma cidade pode existir em dois estados. */
export function formatarCidade(cidade: string, uf: string): string {
  return `${cidade} \u2013 ${uf}`
}

export function formatarReais(valor: string): string {
  return REAIS.format(Number(valor))
}

/** "R$ 38 mil": para cartões, sempre cortado (nunca arredondado para cima); abaixo de mil, igual a
 * `formatarReais`. Valor negativo é uma falta: corta para longe do zero ("-R$ 2 mil" para -1.999). */
export function formatarReaisCurto(valor: string): string {
  const n = Number(valor)
  if (Math.abs(n) < 1000) return formatarReais(valor)
  return (n < 0 ? REAIS_CURTO_FALTA : REAIS_CURTO).format(n)
}

export function rotuloDesconto(desconto: string, descontoReal: string | null): string {
  return descontoReal !== null
    ? `desconto real ${formatarPercentual(descontoReal)}`
    : `${formatarPercentual(desconto)} abaixo da avaliação`
}

export function formatarPercentual(valor: string): string {
  return `${PERCENTUAL.format(Number(valor))}%`
}

const PERCENTUAL_CURTO = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 0, maximumFractionDigits: 2 })

/** Percentual sem casas decimais inúteis: "80%", "72,5%". Para descontos use `formatarPercentual`. */
export function formatarPercentualCurto(valor: string): string {
  return `${PERCENTUAL_CURTO.format(Number(valor))}%`
}

/** Pontos da nota de localização com sinal: "+2", "0", "−3" (menos tipográfico, como no e-mail). */
export function formatarPontos(pontos: number): string {
  if (pontos > 0) return `+${pontos}`
  if (pontos < 0) return `\u2212${-pontos}`
  return "0"
}

/** Só o dia ("13/12/2026"), de uma data ou de uma data e hora ISO (no horário de Brasília). */
export function formatarDia(iso: string): string {
  return formatarData(iso).split(" ")[0] ?? iso
}

/** "2026-12-12" → "12/12/2026"; data e hora ISO → "01/02/2027 10:00", no horário de Brasília. */
export function formatarData(iso: string): string {
  const soData = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso)
  if (soData) return `${soData[3]}/${soData[2]}/${soData[1]}`
  const data = new Date(iso)
  if (Number.isNaN(data.getTime())) return iso
  const p = Object.fromEntries(DATA_HORA.formatToParts(data).map((x) => [x.type, x.value]))
  return `${p.day}/${p.month}/${p.year} ${p.hour}:${p.minute}`
}

const ESTADOS: Record<EstadoImovel, string> = {
  verificado: "Verificado pelo radar",
  cabe_no_caixa: "Cabe no caixa",
  nao_verificado: "Não verificado",
  red_flag: "Red flag",
  fora_do_funil: "Fora do funil",
  saiu_da_lista: "Saiu da lista",
}

/** As abas da lista, na mesma ordem em que o servidor ordena os estados. */
export const ESTADOS_EM_ORDEM = Object.keys(ESTADOS) as EstadoImovel[]

export function rotuloEstado(estado: EstadoImovel): string {
  return ESTADOS[estado]
}

const REGRAS: Record<Regra, string> = {
  nao_aceita_financiamento: "não aceita financiamento",
  gravame: "gravame",
  condominio_tributos: "condomínio e tributos",
  fracao_ideal: "fração ideal",
  matricula_indisponivel: "matrícula indisponível",
  ocupado: "ocupado",
  lugar_evitado: "lugar que você evita",
  localizacao_fraca: "localização fraca",
  terreno: "terreno ou gleba",
}

export const REGRAS_EM_ORDEM = Object.keys(REGRAS) as Regra[]

export function rotuloRegra(regra: Regra): string {
  return REGRAS[regra]
}

/** Motivo de reprovação: uma regra ganha o nome legível; os outros ("preço", "caixa"...) já vêm legíveis. */
export function rotuloMotivo(motivo: string): string {
  if (motivo === "estado") return "estado fora da lista"
  return motivo in REGRAS ? REGRAS[motivo as Regra] : motivo
}

/** Fonte lida por IA vem sempre com o lembrete de conferir o documento: o modelo pode errar. */
const AVISOS_DA_FONTE: Record<string, string> = {
  "matrícula, lida por IA": "confira no PDF",
  "edital, lido por IA": "confira no edital",
}

export function avisoDaFonte(fonte: string): string | null {
  return AVISOS_DA_FONTE[fonte] ?? null
}

/** "anotação sua (anotação de 12/12/2026)": de onde veio um achado, com a nota se houver. */
export function origemDoAchado(fonte: string, nota: string | null): string {
  return nota ? `${fonte} (${nota})` : fonte
}

const RESULTADOS: Record<ResultadoRegra, string> = {
  passou: "passou",
  nao_verificado: "não verificado",
  achou: "achou",
}

export function rotuloResultado(resultado: ResultadoRegra): string {
  return RESULTADOS[resultado]
}

// Esquema no começo do texto ("javascript:", "https:"). Com ponto antes dos dois-pontos é um
// endereço sem esquema com porta ("www.x.com.br:8080"), não um esquema.
const ESQUEMA = /^[a-z][a-z0-9+-]*:/i

/**
 * Endereço vindo da API (ou do texto do edital) pronto para `href`, ou `null` se não for seguro.
 * Sem esquema ganha "https://"; só passa `http:` ou `https:` que o `URL` consegue ler.
 */
export function linkSeguro(texto: string): string | null {
  const limpo = texto.trim()
  if (!limpo) return null
  let url: URL
  try {
    url = new URL(ESQUEMA.test(limpo) ? limpo : `https://${limpo}`)
  } catch {
    return null
  }
  return url.protocol === "http:" || url.protocol === "https:" ? url.href : null
}
