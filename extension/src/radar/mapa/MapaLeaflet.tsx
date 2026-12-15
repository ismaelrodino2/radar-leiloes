import type { ReactNode } from "react"
import type { GrupoMapa } from "./pontos"

export interface PropsMapaLeaflet {
  grupos: GrupoMapa[]
  /** A chave do grupo com o cartão aberto, se houver. */
  selecionado: string | null
  aoSelecionar: (chave: string | null) => void
}

/** Esqueleto: o desenho com Leaflet entra na Task 6. */
export function MapaLeaflet(props: PropsMapaLeaflet): ReactNode {
  void props
  return null
}
