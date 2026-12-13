import type { ApiRadar, ItemFila, VisitaEnviada } from "./tipos"

export class ErroApi extends Error {}

const LIMITE_FILA = 10

async function detalhe(resposta: Response): Promise<string | null> {
  try {
    const corpo: unknown = await resposta.json()
    if (typeof corpo === "object" && corpo !== null && "detail" in corpo) {
      const d = (corpo as { detail: unknown }).detail
      if (typeof d === "string" && d) return d
    }
  } catch {
    // corpo que não é JSON: cai na mensagem genérica
  }
  return null
}

export function criarApiRadar(baseUrl: string, token: string, buscar: typeof fetch = fetch): ApiRadar {
  const base = baseUrl.replace(/\/+$/, "")

  async function chamar(caminho: string, init: RequestInit = {}): Promise<Response> {
    const cabecalhos = new Headers(init.headers)
    cabecalhos.set("Authorization", `Bearer ${token}`)
    let resposta: Response
    try {
      resposta = await buscar(base + caminho, { ...init, headers: cabecalhos })
    } catch {
      throw new ErroApi("servidor do radar fora do ar")
    }
    if (resposta.status === 401) throw new ErroApi("token recusado: confira nas opções")
    if (!resposta.ok) {
      throw new ErroApi((await detalhe(resposta)) ?? `o servidor respondeu com erro ${resposta.status}`)
    }
    return resposta
  }

  return {
    async buscarFila(): Promise<ItemFila[]> {
      const resposta = await chamar(`/fila?limite=${LIMITE_FILA}`)
      return (await resposta.json()) as ItemFila[]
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
