import { urlPermitida } from "./desafio"
import { carregou, leituraSemScript } from "./leitura"
import { TempoEsgotado, type LeituraAba, type LinkPagina, type Navegador } from "./tipos"

const NOME_GRUPO = "Radar"
// MV3: sem nenhuma chamada de API, o Chrome encerra o worker em cerca de 30 s, o mesmo tempo
// da espera máxima por página. Uma chamada barata a cada 20 s o mantém acordado na rodada.
const INTERVALO_ACORDADO_MS = 20_000

/** Roda `f` com o worker acordado; o intervalo para no fim, com sucesso ou erro. */
export async function comWorkerAcordado<T>(f: () => Promise<T>, intervaloMs = INTERVALO_ACORDADO_MS): Promise<T> {
  const relogio = setInterval(() => {
    chrome.runtime.getPlatformInfo().catch(() => undefined)
  }, intervaloMs)
  try {
    return await f()
  } finally {
    clearInterval(relogio)
  }
}

/**
 * Fecha as abas da Caixa que ficaram no grupo "Radar" quando um worker foi encerrado no meio
 * da rodada (o `finally` que as fecharia não rodou). Devolve quantas fechou.
 */
export async function fecharAbasEsquecidas(): Promise<number> {
  const ids: number[] = []
  for (const grupo of await chrome.tabGroups.query({ title: NOME_GRUPO })) {
    for (const aba of await chrome.tabs.query({ groupId: grupo.id })) {
      const url = aba.url || aba.pendingUrl || ""
      if (aba.id !== undefined && urlPermitida(url)) ids.push(aba.id)
    }
  }
  if (ids.length > 0) await chrome.tabs.remove(ids)
  return ids.length
}

async function agruparAba(tabId: number): Promise<void> {
  const grupos = await chrome.tabGroups.query({ title: NOME_GRUPO })
  const existente = grupos[0]
  if (existente) {
    await chrome.tabs.group({ tabIds: tabId, groupId: existente.id })
    await chrome.tabGroups.update(existente.id, { collapsed: false })
    return
  }
  const groupId = await chrome.tabs.group({ tabIds: tabId })
  await chrome.tabGroups.update(groupId, { title: NOME_GRUPO, collapsed: false })
}

function esperarCarregar(tabId: number, timeoutMs: number): Promise<void> {
  return new Promise((resolve, reject) => {
    const fim = (acao: () => void) => {
      clearTimeout(relogio)
      chrome.tabs.onUpdated.removeListener(ouvinte)
      acao()
    }
    const verificar = () => {
      chrome.tabs.get(tabId).then(
        (aba) => {
          if (carregou(aba)) fim(resolve)
        },
        () => undefined,
      )
    }
    const ouvinte = (id: number, info: { status?: string }) => {
      if (id === tabId && info.status === "complete") verificar()
    }
    const relogio = setTimeout(
      () => fim(() => reject(new TempoEsgotado(`a página não carregou em ${Math.round(timeoutMs / 1000)} s`))),
      timeoutMs,
    )
    chrome.tabs.onUpdated.addListener(ouvinte)
    // A aba pode já ter terminado de carregar antes do ouvinte existir.
    verificar()
  })
}

/**
 * Só leitura: lê texto, links e imagens. Nunca clica, preenche nem envia nada.
 * Roda dentro da página (executeScript): não pode usar nada de fora da função.
 */
export function lerDocumento(): LeituraAba {
  return {
    urlFinal: location.href,
    texto: document.body?.innerText ?? "",
    links: [...document.links].map((a) => {
      const link: LinkPagina = { texto: (a.innerText || a.textContent || "").trim(), href: a.href }
      const onclick = a.getAttribute("onclick")
      if (onclick) link.onclick = onclick
      return link
    }),
    imagens: [...document.images].map((i) => i.src),
  }
}

export function criarNavegadorChrome(): Navegador {
  return {
    async lerPagina(url: string, timeoutMs: number): Promise<LeituraAba> {
      const aba = await chrome.tabs.create({ url, active: false })
      const tabId = aba.id
      if (tabId === undefined) throw new Error("o Chrome não devolveu o id da aba")
      try {
        await agruparAba(tabId)
        await esperarCarregar(tabId, timeoutMs)
        // Fora do site da Caixa (ex.: desafio anti-robô) o Chrome não deixa rodar script: só devolve a URL.
        const urlAtual = (await chrome.tabs.get(tabId)).url ?? ""
        if (!urlPermitida(urlAtual)) return leituraSemScript(urlAtual)
        const [resultado] = await chrome.scripting.executeScript({ target: { tabId }, func: lerDocumento })
        if (!resultado?.result) throw new Error("não foi possível ler a página")
        return resultado.result
      } finally {
        await chrome.tabs.remove(tabId).catch(() => undefined)
      }
    },
  }
}
