import { pareceDesafio, urlPermitida } from "./desafio"
import type {
  ApiRadar,
  FimRodada,
  ItemFila,
  LeituraAba,
  Navegador,
  Progresso,
  StatusVisita,
  VisitaEnviada,
} from "./tipos"

export interface DependenciasRodada {
  api: ApiRadar
  navegador: Navegador
  esperar: (ms: number) => Promise<void>
  aoProgredir: (p: Progresso) => void
}

const PAUSA_PADRAO_MS = 5000
const TIMEOUT_PADRAO_MS = 30000

// Limites do servidor (esquemas.py): passar deles faria a visita inteira falhar com 422.
const MAX_TEXTO = 200_000
const MAX_LINKS = 2_000
const MAX_LINK_TEXTO = 500
const MAX_HREF = 2_000
const MAX_IMAGENS = 200
const MAX_URL = 2_000
const MAX_ERRO = 2_000

export function limitarVisita(v: VisitaEnviada): VisitaEnviada {
  return {
    ...v,
    url_final: v.url_final.slice(0, MAX_URL),
    texto: v.texto.slice(0, MAX_TEXTO),
    links: v.links.slice(0, MAX_LINKS).map((l) => ({
      texto: l.texto.slice(0, MAX_LINK_TEXTO),
      href: l.href.slice(0, MAX_HREF),
      ...(l.onclick === undefined ? {} : { onclick: l.onclick.slice(0, MAX_HREF) }),
    })),
    imagens: v.imagens.slice(0, MAX_IMAGENS).map((i) => i.slice(0, MAX_HREF)),
    erro: v.erro === null ? null : v.erro.slice(0, MAX_ERRO),
  }
}

/**
 * Só rótulo, sem regra de negócio: desafio, página sem texto (conteúdo ainda não desenhado)
 * ou ok. Se a página é mesmo a de detalhe, quem decide é o servidor.
 */
export function classificarLeitura(leitura: LeituraAba): { status: StatusVisita; erro: string | null } {
  if (pareceDesafio(leitura.urlFinal, leitura.texto)) return { status: "desafio", erro: null }
  if (leitura.texto.trim() === "") return { status: "erro", erro: "a página carregou sem texto" }
  return { status: "ok", erro: null }
}

function visitaComErro(item: ItemFila, mensagem: string): VisitaEnviada {
  return { numero: item.numero, url_final: item.link, status: "erro", texto: "", links: [], imagens: [], erro: mensagem }
}

function mensagemDe(e: unknown): string {
  return e instanceof Error && e.message ? e.message : "erro desconhecido"
}

async function visitar(item: ItemFila, navegador: Navegador, timeoutMs: number): Promise<VisitaEnviada> {
  if (!urlPermitida(item.link)) return visitaComErro(item, "link fora do site da Caixa: não aberto")
  try {
    const leitura = await navegador.lerPagina(item.link, timeoutMs)
    return {
      numero: item.numero,
      url_final: leitura.urlFinal,
      ...classificarLeitura(leitura),
      texto: leitura.texto,
      links: leitura.links,
      imagens: leitura.imagens,
    }
  } catch (e) {
    return visitaComErro(item, mensagemDe(e))
  }
}

export async function executarRodada(
  deps: DependenciasRodada,
  opcoes: { pausaMs?: number; timeoutMs?: number } = {},
): Promise<FimRodada> {
  const pausaMs = opcoes.pausaMs ?? PAUSA_PADRAO_MS
  const timeoutMs = opcoes.timeoutMs ?? TIMEOUT_PADRAO_MS

  let fila: ItemFila[]
  try {
    fila = await deps.api.buscarFila()
  } catch (e) {
    return { motivo: "api", feitos: 0, total: 0, mensagem: mensagemDe(e) }
  }
  const total = fila.length
  if (total === 0) return { motivo: "concluida", feitos: 0, total: 0, mensagem: "Nada para verificar." }

  let feitos = 0
  let comErro = 0
  for (const [i, item] of fila.entries()) {
    if (i > 0) await deps.esperar(pausaMs)
    deps.aoProgredir({ total, feitos, atual: item.numero })
    const visita = await visitar(item, deps.navegador, timeoutMs)
    try {
      await deps.api.enviarVisita(limitarVisita(visita))
    } catch (e) {
      const mensagem = mensagemDe(e)
      return { motivo: "api", feitos, total, mensagem }
    }
    feitos += 1
    if (visita.status === "erro") comErro += 1
    deps.aoProgredir({ total, feitos, atual: null })
    if (visita.status === "desafio") {
      return {
        motivo: "desafio",
        feitos,
        total,
        mensagem: `O site pediu confirmação humana. Rodada parada em ${feitos} de ${total}; abra a página no Chrome se quiser conferir.`,
      }
    }
  }
  // "Visitados", não "verificados": quem diz se a página foi entendida é o servidor.
  const erros = comErro > 0 ? ` (${comErro} com erro)` : ""
  return { motivo: "concluida", feitos, total, mensagem: `${feitos} de ${total} visitados${erros}.` }
}
