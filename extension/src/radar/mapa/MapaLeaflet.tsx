import { useEffect, useRef } from "react"
import * as L from "leaflet"
import "leaflet/dist/leaflet.css"
import { CORES } from "./cores"
import { FUNDO } from "./fundo"
import type { GrupoMapa } from "./pontos"

export interface PropsMapaLeaflet {
  grupos: GrupoMapa[]
  /** A chave do grupo com o cartão aberto, se houver. */
  selecionado: string | null
  aoSelecionar: (chave: string | null) => void
}

// Onde o mapa começa antes de haver ponto para enquadrar (o Rio Grande do Sul).
const CENTRO_INICIAL: L.LatLngTuple = [-30.0, -51.2]
const ZOOM_INICIAL = 7

function estilo(grupo: GrupoMapa, selecionado: boolean): L.CircleMarkerOptions {
  const cor = CORES[grupo.cor]
  return {
    color: cor,
    fillColor: cor,
    fill: !grupo.vazado,
    fillOpacity: 0.8,
    weight: selecionado ? 4 : grupo.vazado ? 3 : 1.5,
    radius: (grupo.itens.length > 1 ? 9 : 6) + (selecionado ? 2 : 0),
  }
}

/** O mapa de verdade: só desenha o que `VisaoMapa` manda. Um círculo por grupo de imóveis, cheio ou
 * vazado, e o crédito do OpenStreetMap no canto. Não roda em jsdom; o teste ponta a ponta cobre. */
export function MapaLeaflet({ grupos, selecionado, aoSelecionar }: PropsMapaLeaflet) {
  const div = useRef<HTMLDivElement>(null)
  const mapa = useRef<L.Map | null>(null)
  const camada = useRef<L.LayerGroup | null>(null)
  const circulos = useRef(new Map<string, L.CircleMarker>())
  const avisar = useRef(aoSelecionar)
  avisar.current = aoSelecionar

  useEffect(() => {
    if (div.current === null) return
    const novo = L.map(div.current, { preferCanvas: true }).setView(CENTRO_INICIAL, ZOOM_INICIAL)
    L.tileLayer(FUNDO.url, { attribution: FUNDO.atribuicao, maxZoom: FUNDO.maxZoom }).addTo(novo)
    novo.on("click", () => avisar.current(null))
    mapa.current = novo
    camada.current = L.layerGroup().addTo(novo)
    const guardados = circulos.current
    return () => {
      novo.remove()
      mapa.current = null
      camada.current = null
      guardados.clear()
    }
  }, [])

  // Desenha os grupos e enquadra; com lista vazia não enquadra (limites vazios dão erro no Leaflet).
  useEffect(() => {
    const m = mapa.current
    const c = camada.current
    if (m === null || c === null) return
    c.clearLayers()
    circulos.current.clear()
    for (const grupo of grupos) {
      const circulo = L.circleMarker([grupo.lat, grupo.lon], { ...estilo(grupo, false), bubblingMouseEvents: false })
      if (grupo.itens.length > 1) {
        circulo.bindTooltip(String(grupo.itens.length), { permanent: true, direction: "center" })
      }
      circulo.on("click", () => avisar.current(grupo.chave))
      circulo.addTo(c)
      circulos.current.set(grupo.chave, circulo)
    }
    const [primeiro, ...resto] = grupos
    if (primeiro === undefined) return
    if (resto.length === 0) {
      m.setView([primeiro.lat, primeiro.lon], 15)
      return
    }
    m.fitBounds(L.latLngBounds(grupos.map((g) => [g.lat, g.lon] as L.LatLngTuple)), { padding: [30, 30], maxZoom: 16 })
  }, [grupos])

  // O grupo aberto ganha contorno e raio maiores, sem mexer na vista.
  useEffect(() => {
    for (const grupo of grupos) {
      const circulo = circulos.current.get(grupo.chave)
      if (circulo === undefined) continue
      circulo.setStyle(estilo(grupo, grupo.chave === selecionado))
      circulo.setRadius(estilo(grupo, grupo.chave === selecionado).radius ?? 6)
    }
  }, [grupos, selecionado])

  return <div ref={div} className="h-[70vh] w-full rounded-xl border" />
}
