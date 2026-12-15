/** O mapa de fundo: pedaços (tiles) do OpenStreetMap, grátis para uso pessoal leve, sem chave.
 * O crédito tem de ficar visível no canto do mapa. Nenhum dado de imóvel vai nesses pedidos. */
export const FUNDO = {
  url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
  atribuicao: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  maxZoom: 19,
}

/** O endereço de um pedaço do mapa, no mesmo formato que o Leaflet pede. */
export function urlDoTile(z: number, x: number, y: number): string {
  return FUNDO.url.replace("{z}", String(z)).replace("{x}", String(x)).replace("{y}", String(y))
}
