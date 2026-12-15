export type CorPonto = "verde" | "vermelho" | "cinza"

/** As cores dos pontos no mapa (o Leaflet não lê as variáveis do CSS). Verde é a marca, vermelho é só risco. */
export const CORES: Record<CorPonto, string> = {
  verde: "#059669",
  vermelho: "#dc2626",
  cinza: "#6b7280",
}
