import { useEffect, useState } from "react"

export type Rota = { tela: "lista"; ver?: "mapa" } | { tela: "imovel"; numero: string } | { tela: "configuracoes" }

export function lerRota(hash: string): Rota {
  const [caminho = "", consulta = ""] = hash.replace(/^#/, "").split("?")
  const imovel = /^\/imovel\/([^/]+)$/.exec(caminho)
  if (imovel?.[1]) {
    try {
      return { tela: "imovel", numero: decodeURIComponent(imovel[1]) }
    } catch {
      return { tela: "lista" } // escape inválido ("%"): melhor a lista que uma página em branco
    }
  }
  if (caminho === "/configuracoes") return { tela: "configuracoes" }
  // A visão do mapa fica no hash para o botão voltar do detalhe voltar ao mapa; valor desconhecido é ignorado.
  if (new URLSearchParams(consulta).get("ver") === "mapa") return { tela: "lista", ver: "mapa" }
  return { tela: "lista" }
}

export function hashDe(rota: Rota): string {
  if (rota.tela === "imovel") return `#/imovel/${encodeURIComponent(rota.numero)}`
  if (rota.tela === "configuracoes") return "#/configuracoes"
  return rota.ver === "mapa" ? "#/?ver=mapa" : "#/"
}

export function irPara(rota: Rota): void {
  window.location.hash = hashDe(rota)
}

// A visão da lista que estava aberta, para "← Imóveis" voltar ao mapa e não à tabela.
let verDaLista: "mapa" | undefined

function lembrar(rota: Rota): Rota {
  if (rota.tela === "lista") verDaLista = rota.ver
  return rota
}

/** A rota da lista na visão em que a pessoa a deixou (tabela ou mapa). */
export function rotaDaLista(): Rota {
  return verDaLista === "mapa" ? { tela: "lista", ver: "mapa" } : { tela: "lista" }
}

export function useRota(): Rota {
  const [rota, setRota] = useState(() => lembrar(lerRota(window.location.hash)))
  useEffect(() => {
    const mudou = () => setRota(lembrar(lerRota(window.location.hash)))
    window.addEventListener("hashchange", mudou)
    return () => window.removeEventListener("hashchange", mudou)
  }, [])
  return rota
}
