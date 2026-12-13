// Dinheiro digitado na página, só do jeito brasileiro: "30000", "30.000", "30.000,50", "30000,5".
// Ponto só separa milhar (grupos de 3) e vírgula só separa os centavos (1 ou 2 dígitos). Assim
// "250.000" é duzentos e cinquenta mil, nunca 250. Para a API vai o valor canônico ("30000.50").

export const MENSAGEM_DINHEIRO = "use vírgula para os centavos, ex.: 30.000,00"
export const MENSAGEM_DINHEIRO_VAZIO = "informe um valor em reais, ex.: 30.000,00"

const FORMATO = /^(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?$/

export type LeituraDinheiro = { ok: true; valor: string } | { ok: false; erro: string }

export function lerDinheiro(texto: string): LeituraDinheiro {
  const limpo = texto.trim()
  if (!limpo) return { ok: false, erro: MENSAGEM_DINHEIRO_VAZIO }
  const partes = FORMATO.exec(limpo)
  if (!partes) return { ok: false, erro: MENSAGEM_DINHEIRO }
  const inteiro = (partes[1] ?? "").replaceAll(".", "")
  const centavos = partes[2]
  return { ok: true, valor: centavos === undefined ? inteiro : `${inteiro}.${centavos}` }
}

const EDITAR = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })

/** Valor da API ("30000.00") no formato que o campo aceita ("30.000,00"). */
export function dinheiroParaEditar(valor: string): string {
  return EDITAR.format(Number(valor))
}
