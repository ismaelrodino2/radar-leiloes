export interface ItemFila {
  numero: string
  link: string
}
export interface LinkPagina {
  texto: string
  href: string
  /** Atributo onclick, só quando existe: o botão do edital da Caixa abre o PDF por JavaScript. */
  onclick?: string
}
export interface LeituraAba {
  urlFinal: string
  texto: string
  links: LinkPagina[]
  imagens: string[]
}
export type StatusVisita = "ok" | "desafio" | "erro"
export interface VisitaEnviada {
  numero: string
  url_final: string
  status: StatusVisita
  texto: string
  links: LinkPagina[]
  imagens: string[]
  erro: string | null
}
export interface Progresso {
  total: number
  feitos: number
  atual: string | null
}
export interface FimRodada {
  motivo: "concluida" | "desafio" | "api"
  feitos: number
  total: number
  mensagem: string
}
/** Abre a página, espera, lê e fecha. Lança TempoEsgotado se passar de timeoutMs. */
export interface Navegador {
  lerPagina(url: string, timeoutMs: number): Promise<LeituraAba>
}
export interface Contagem {
  oportunidades_novas: number
  melhor: { cidade: string; uf: string; sobra: string } | null
}
export interface ApiRadar {
  buscarFila(): Promise<ItemFila[]>
  contarOportunidades(): Promise<Contagem>
  enviarVisita(v: VisitaEnviada): Promise<void>
}
export class TempoEsgotado extends Error {}
