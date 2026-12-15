import { criarApiRadar } from "./api"
import { lerConfiguracao } from "./config"
import { ALARME_CONTAGEM, atualizarContagem, badgeDoChrome, garantirAlarmeContagem, marcarDesafio } from "./contagem"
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

// Consulta a contagem e põe no ícone; sem configuração ou sem servidor, o ícone fica vazio.
async function contar(): Promise<void> {
  try {
    const { url, token } = await lerConfiguracao()
    await atualizarContagem(criarApiRadar(url, token), badgeDoChrome())
  } catch {
    // não deixa o badge com número velho nem derruba o worker
    const badge = badgeDoChrome()
    if ((await badge.lerTexto().catch(() => "")) !== "!") await badge.porTexto("").catch(() => undefined)
  }
}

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
    if (fim.motivo === "desafio") await marcarDesafio(badgeDoChrome())
    else await contar()
    await gravar({ progresso: ultimo, fim, rodando: false })
  } catch (e) {
    const mensagem = e instanceof Error ? e.message : "erro inesperado"
    await gravar({
      progresso: ultimo,
      fim: { motivo: "api", feitos: 0, total: 0, mensagem },
      rodando: false,
    })
    // Rodada que caiu também conta: o ícone não fica com número velho.
    await contar()
  } finally {
    emAndamento = false
  }
}

// Ouvintes no topo: o Chrome só acorda o worker para eventos que já tinham ouvinte.
ligarLinkRadar()

chrome.runtime.onMessage.addListener((mensagem: { tipo?: string }) => {
  if (mensagem.tipo === "iniciar") void iniciar()
  if (mensagem.tipo === "contagem") void contar()
})

// O alarme sobrevive ao worker: só é criado quando falta (recriar zeraria os 30 minutos).
void garantirAlarmeContagem(chrome.alarms).catch(() => undefined)
chrome.alarms.onAlarm.addListener((alarme) => {
  if (alarme.name === ALARME_CONTAGEM) void contar()
})
// A contagem "quando a extensão sobe" vem destes eventos, não do topo: o worker também acorda pelo
// alarme e pela mensagem da página, que já contam, e contar no topo contaria duas vezes.
chrome.runtime.onStartup.addListener(() => void contar())
chrome.runtime.onInstalled.addListener(() => void contar())

// Ao acordar sem rodada em andamento, um "rodando" guardado é resto de um worker encerrado.
void limparRodadaObsoleta(chrome.storage.session, emAndamento)
