import type { LeituraAba } from "./tipos"

/** Só vale como carregada a aba "complete" cuja URL já saiu do about:blank inicial. */
export function carregou(aba: { status?: string; url?: string }): boolean {
  return aba.status === "complete" && !!aba.url && aba.url !== "about:blank"
}

/** Leitura vazia para uma URL final que a extensão não pode (nem deve) ler. */
export function leituraSemScript(urlFinal: string): LeituraAba {
  return { urlFinal, texto: "", links: [], imagens: [] }
}
