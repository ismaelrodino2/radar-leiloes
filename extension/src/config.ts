export const URL_PADRAO = "http://127.0.0.1:8765"

export interface Configuracao {
  url: string
  token: string
}

export async function lerConfiguracao(): Promise<Configuracao> {
  const g = await chrome.storage.local.get({ url: URL_PADRAO, token: "" })
  return { url: String(g.url || URL_PADRAO), token: String(g.token ?? "") }
}
