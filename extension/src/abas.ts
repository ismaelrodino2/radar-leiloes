// Embrulha as APIs do Chrome usadas para abrir abas, para que os testes possam trocá-las.

export async function abrirAba(url: string): Promise<void> {
  await chrome.tabs.create({ url })
}

export async function abrirPaginaDoRadar(): Promise<void> {
  await abrirAba(chrome.runtime.getURL("radar.html"))
}

export async function abrirOpcoes(): Promise<void> {
  await chrome.runtime.openOptionsPage()
}
