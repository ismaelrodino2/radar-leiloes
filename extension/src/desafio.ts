const PREFIXO_CAIXA = "https://venda-imoveis.caixa.gov.br/"
const PALAVRAS = ["confirme que você é humano", "captcha", "radware"]

export function urlPermitida(url: string): boolean {
  return url.startsWith(PREFIXO_CAIXA)
}

/** Sinal de anti-robô: URL final fora da Caixa, domínio do Radware ou texto de confirmação humana. */
export function pareceDesafio(urlFinal: string, texto: string): boolean {
  if (!urlPermitida(urlFinal)) return true
  if (urlFinal.toLowerCase().includes("perfdrive")) return true
  const minusculo = texto.toLowerCase()
  return PALAVRAS.some((p) => minusculo.includes(p))
}
