import type { ApiRadar } from "./tipos"

export const COR_BADGE = "#059669"
// Cor fixa do "!" (vermelho): o "!" do desafio nunca herda o verde da contagem.
export const COR_DESAFIO = "#d90000"
export const ALARME_CONTAGEM = "contagem"
export const MINUTOS_CONTAGEM = 30

export interface Badge {
  lerTexto(): Promise<string>
  porTexto(t: string): Promise<void>
  porCor(c: string): Promise<void>
}

export interface Alarmes {
  get(nome: string): Promise<{ name: string } | undefined>
  create(nome: string, info: chrome.alarms.AlarmCreateInfo): Promise<void>
}

/** Cria o alarme da contagem só quando ele não existe: recriar a cada vez que o worker acorda
 * zeraria os 30 minutos, e o alarme nunca dispararia. */
export async function garantirAlarmeContagem(alarmes: Alarmes): Promise<void> {
  if ((await alarmes.get(ALARME_CONTAGEM)) !== undefined) return
  await alarmes.create(ALARME_CONTAGEM, { periodInMinutes: MINUTOS_CONTAGEM })
}

export function badgeDoChrome(): Badge {
  return {
    lerTexto: () => chrome.action.getBadgeText({}),
    porTexto: (text) => chrome.action.setBadgeText({ text }),
    porCor: (color) => chrome.action.setBadgeBackgroundColor({ color }),
  }
}

const temDesafio = async (badge: Badge) => (await badge.lerTexto()) === "!"

/** Põe no ícone quantas oportunidades novas há. O "!" do desafio vence: só some quando a próxima rodada começa.
 * O badge é lido de novo depois da consulta: o "!" pode ter chegado enquanto a API respondia. */
export async function atualizarContagem(api: Pick<ApiRadar, "contarOportunidades">, badge: Badge): Promise<void> {
  if (await temDesafio(badge)) return
  // Servidor fora do ar ou sem token: badge vazio, sem erro.
  const n = await api.contarOportunidades().then(
    (c) => c.oportunidades_novas,
    () => 0,
  )
  if (await temDesafio(badge)) return
  if (n > 0) {
    await badge.porCor(COR_BADGE)
    await badge.porTexto(String(n))
  } else {
    await badge.porTexto("")
  }
}

export async function marcarDesafio(badge: Badge): Promise<void> {
  await badge.porCor(COR_DESAFIO)
  await badge.porTexto("!")
}
