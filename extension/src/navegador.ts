import { TempoEsgotado, type LeituraAba, type Navegador } from "./tipos"

const NOME_GRUPO = "Radar"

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
    const ouvinte = (id: number, info: { status?: string }) => {
      if (id === tabId && info.status === "complete") fim(resolve)
    }
    const relogio = setTimeout(
      () => fim(() => reject(new TempoEsgotado(`a página não carregou em ${Math.round(timeoutMs / 1000)} s`))),
      timeoutMs,
    )
    chrome.tabs.onUpdated.addListener(ouvinte)
    // A aba pode já ter terminado de carregar antes do ouvinte existir.
    chrome.tabs.get(tabId).then(
      (aba) => {
        if (aba.status === "complete") fim(resolve)
      },
      () => undefined,
    )
  })
}

/** Só leitura: lê texto, links e imagens. Nunca clica, preenche nem envia nada. */
function lerDocumento() {
  return {
    urlFinal: location.href,
    texto: document.body?.innerText ?? "",
    links: [...document.links].map((a) => ({ texto: (a.innerText || a.textContent || "").trim(), href: a.href })),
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
        const [resultado] = await chrome.scripting.executeScript({ target: { tabId }, func: lerDocumento })
        if (!resultado?.result) throw new Error("não foi possível ler a página")
        return resultado.result
      } finally {
        await chrome.tabs.remove(tabId).catch(() => undefined)
      }
    },
  }
}
