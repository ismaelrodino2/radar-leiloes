import type { ApiRadar, Contagem, ItemFila, VisitaEnviada } from "./tipos"

export type { Contagem }

/** Erro de validação de um campo, como a API devolve no 422 (`campo` com pontos). */
export interface ErroCampo {
  campo: string
  mensagem: string
}

/** `status` fica indefinido quando o servidor nem respondeu; `campos` só vem num 422. */
export class ErroApi extends Error {
  constructor(
    mensagem: string,
    readonly status?: number,
    readonly campos: ErroCampo[] = [],
  ) {
    super(mensagem)
  }
}

const LIMITE_FILA = 10

function ehErroCampo(v: unknown): v is ErroCampo {
  if (typeof v !== "object" || v === null) return false
  const { campo, mensagem } = v as Record<string, unknown>
  return typeof campo === "string" && typeof mensagem === "string"
}

async function lerErro(resposta: Response): Promise<{ texto: string | null; campos: ErroCampo[] }> {
  try {
    const corpo: unknown = await resposta.json()
    if (typeof corpo === "object" && corpo !== null && "detail" in corpo) {
      const d = (corpo as { detail: unknown }).detail
      if (typeof d === "string" && d) return { texto: d, campos: [] }
      if (Array.isArray(d)) return { texto: null, campos: d.filter(ehErroCampo) }
    }
  } catch {
    // corpo que não é JSON: cai na mensagem genérica
  }
  return { texto: null, campos: [] }
}

export type Chamar = (caminho: string, init?: RequestInit) => Promise<Response>

/** Chama a API local com o token e transforma qualquer falha em `ErroApi`. */
export function criarChamador(baseUrl: string, token: string, buscar: typeof fetch = fetch): Chamar {
  const base = baseUrl.replace(/\/+$/, "")
  return async (caminho, init = {}) => {
    const cabecalhos = new Headers(init.headers)
    cabecalhos.set("Authorization", `Bearer ${token}`)
    let resposta: Response
    try {
      resposta = await buscar(base + caminho, { ...init, headers: cabecalhos })
    } catch {
      throw new ErroApi("servidor do radar fora do ar")
    }
    if (resposta.status === 401) throw new ErroApi("token recusado: confira nas opções", 401)
    if (!resposta.ok) {
      const { texto, campos } = await lerErro(resposta)
      throw new ErroApi(texto ?? `o servidor respondeu com erro ${resposta.status}`, resposta.status, campos)
    }
    return resposta
  }
}

export function criarApiRadar(baseUrl: string, token: string, buscar: typeof fetch = fetch): ApiRadar {
  const chamar = criarChamador(baseUrl, token, buscar)

  return {
    async buscarFila(): Promise<ItemFila[]> {
      const resposta = await chamar(`/fila?limite=${LIMITE_FILA}`)
      return (await resposta.json()) as ItemFila[]
    },
    async contarOportunidades(): Promise<Contagem> {
      const resposta = await chamar("/inicio/contagem")
      return (await resposta.json()) as Contagem
    },
    async enviarVisita(v: VisitaEnviada): Promise<void> {
      await chamar("/visitas", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(v),
      })
    },
  }
}
