import type { ApiRadar } from "./tipos"

export const COR_BADGE = "#059669"
// Vermelho padrão do Chrome: o "!" do desafio nunca herda o verde da contagem.
export const COR_DESAFIO = "#d90000"
export const ALARME_CONTAGEM = "contagem"
export const MINUTOS_CONTAGEM = 30

export interface Badge {
  lerTexto(): Promise<string>
  porTexto(t: string): Promise<void>
  porCor(c: string): Promise<void>
}

export function badgeDoChrome(): Badge {
  return {
    lerTexto: () => chrome.action.getBadgeText({}),
    porTexto: (text) => chrome.action.setBadgeText({ text }),
    porCor: (color) => chrome.action.setBadgeBackgroundColor({ color }),
  }
}

/** Põe no ícone quantas oportunidades novas há. O "!" do desafio vence: só some quando a próxima rodada começa. */
export async function atualizarContagem(api: Pick<ApiRadar, "contarOportunidades">, badge: Badge): Promise<void> {
  if ((await badge.lerTexto()) === "!") return
  try {
    const { oportunidades_novas: n } = await api.contarOportunidades()
    if (n > 0) {
      await badge.porCor(COR_BADGE)
      await badge.porTexto(String(n))
    } else {
      await badge.porTexto("")
    }
  } catch {
    await badge.porTexto("")
  }
}

export async function marcarDesafio(badge: Badge): Promise<void> {
  await badge.porCor(COR_DESAFIO)
  await badge.porTexto("!")
}
