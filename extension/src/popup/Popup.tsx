import { useEffect, useState } from "react"
import { abrirPaginaDoRadar } from "../abas"
import type { FimRodada, Progresso } from "../tipos"
import { textoProgresso } from "./textos"

interface EstadoRodada {
  progresso?: Progresso | null
  fim?: FimRodada | null
  rodando?: boolean
}

export function Popup() {
  const [estado, setEstado] = useState<EstadoRodada>({})

  useEffect(() => {
    void chrome.storage.session.get("rodada").then((g) => setEstado((g.rodada as EstadoRodada) ?? {}))
    const ouvinte = (mudancas: Record<string, chrome.storage.StorageChange>, area: string) => {
      const m = mudancas.rodada
      if (area === "session" && m) setEstado((m.newValue as EstadoRodada) ?? {})
    }
    chrome.storage.onChanged.addListener(ouvinte)
    return () => chrome.storage.onChanged.removeListener(ouvinte)
  }, [])

  const rodando = estado.rodando === true

  return (
    <div style={{ width: 280, padding: 12, fontFamily: "sans-serif" }}>
      <h1 style={{ fontSize: 16, margin: "0 0 8px" }}>Radar de Leilões</h1>
      <button disabled={rodando} onClick={() => void chrome.runtime.sendMessage({ tipo: "iniciar" })}>
        ▶ Verificar fila
      </button>
      <button onClick={() => void abrirPaginaDoRadar()}>abrir o Radar</button>
      {estado.progresso && rodando && <p>{textoProgresso(estado.progresso)}</p>}
      {estado.fim && !rodando && <p>{estado.fim.mensagem}</p>}
      <p>
        <a href="#" onClick={() => void chrome.runtime.openOptionsPage()}>
          Opções
        </a>
      </p>
      <p style={{ fontSize: 11, color: "#555" }}>
        Estudo e triagem, não assessoria jurídica nem financeira.
      </p>
    </div>
  )
}
