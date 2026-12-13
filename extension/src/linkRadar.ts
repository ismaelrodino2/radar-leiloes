// O link "Abrir o Radar" do e-mail aponta para http://radar.localhost/. Um redirecionamento de rede
// para a página da extensão é barrado pelo Chrome quando o clique vem de outro site (o webmail).
// Por isso quem abre o Radar é o worker: ele troca a aba, o que não depende de quem clicou.
// A regra de rede (regras.json) só bloqueia o pedido, para ele não ir a nenhum servidor local.
const FILTRO = { url: [{ hostEquals: "radar.localhost" }] }

function abrirRadar(d: { tabId: number; frameId: number }): void {
  if (d.frameId !== 0 || d.tabId < 0) return
  chrome.tabs.update(d.tabId, { url: chrome.runtime.getURL("radar.html") }).catch(() => undefined)
}

/** Liga o link. Chame no topo do worker, para o Chrome acordá-lo quando o link for aberto. */
export function ligarLinkRadar(): void {
  // Antes de navegar: o caso comum, o link clicado direto.
  chrome.webNavigation.onBeforeNavigate.addListener(abrirRadar, FILTRO)
  // Link que chega por redirecionamento (o webmail passa o clique por um endereço dele): não há
  // onBeforeNavigate para radar.localhost, só o erro do pedido bloqueado pela regra de rede.
  chrome.webNavigation.onErrorOccurred.addListener(abrirRadar, FILTRO)
}
