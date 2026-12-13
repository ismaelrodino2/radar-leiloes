import { criarApiRadar } from "./api"
import { lerConfiguracao } from "./config"
import { limparRodadaObsoleta } from "./estadoRodada"
import { ligarLinkRadar } from "./linkRadar"
import { comWorkerAcordado, criarNavegadorChrome, fecharAbasEsquecidas } from "./navegador"
import { executarRodada } from "./rodada"
import type { FimRodada, Progresso } from "./tipos"

let emAndamento = false
// Worker novo nunca tem rodada em andamento: abas da Caixa no grupo "Radar" são restos de um
// worker encerrado. A rodada espera essa limpeza, para não fechar a própria aba.
const limpeza = fecharAbasEsquecidas().catch(() => 0)

const gravar = (dados: { progresso?: Progresso | null; fim?: FimRodada | null; rodando?: boolean }) =>
  chrome.storage.session.set({ rodada: dados })

async function iniciar(): Promise<void> {
  if (emAndamento) return
  emAndamento = true
  let ultimo: Progresso | null = null
  try {
    await chrome.action.setBadgeText({ text: "" })
    await gravar({ progresso: null, fim: null, rodando: true })
    await limpeza
    const { url, token } = await lerConfiguracao()
    const fim = await comWorkerAcordado(() =>
      executarRodada({
        api: criarApiRadar(url, token),
        navegador: criarNavegadorChrome(),
        esperar: (ms) => new Promise((r) => setTimeout(r, ms)),
        aoProgredir: (p) => {
          ultimo = p
          void gravar({ progresso: p, fim: null, rodando: true })
        },
      }),
    )
    if (fim.motivo === "desafio") await chrome.action.setBadgeText({ text: "!" })
    await gravar({ progresso: ultimo, fim, rodando: false })
  } catch (e) {
    const mensagem = e instanceof Error ? e.message : "erro inesperado"
    await gravar({
      progresso: ultimo,
      fim: { motivo: "api", feitos: 0, total: 0, mensagem },
      rodando: false,
    })
  } finally {
    emAndamento = false
  }
}

// Ouvintes no topo: o Chrome só acorda o worker para eventos que já tinham ouvinte.
ligarLinkRadar()

chrome.runtime.onMessage.addListener((mensagem: { tipo?: string }) => {
  if (mensagem.tipo === "iniciar") void iniciar()
})

// Ao acordar sem rodada em andamento, um "rodando" guardado é resto de um worker encerrado.
void limparRodadaObsoleta(chrome.storage.session, emAndamento)
