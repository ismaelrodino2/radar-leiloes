import { useEffect, useState } from "react"
import { abrirPaginaDoRadar } from "../abas"
import { criarApiRadar } from "../api"
import { lerConfiguracao } from "../config"
import { Button } from "../components/ui/button"
import { formatarCidade, formatarReaisCurto, RODAPE } from "../radar/formato"
import type { Contagem, FimRodada, Progresso } from "../tipos"
import { textoProgresso } from "./textos"

interface EstadoRodada {
  progresso?: Progresso | null
  fim?: FimRodada | null
  rodando?: boolean
}

async function contarPadrao(): Promise<Contagem> {
  const { url, token } = await lerConfiguracao()
  return criarApiRadar(url, token).contarOportunidades()
}

export function Popup({ contar = contarPadrao }: { contar?: () => Promise<Contagem> }) {
  const [estado, setEstado] = useState<EstadoRodada>({})
  const [contagem, setContagem] = useState<Contagem | null>(null)

  // Falha na contagem (sem configuração, servidor fora) só esconde o bloco: sem texto de erro.
  useEffect(() => {
    let vivo = true
    contar().then(
      (c) => vivo && setContagem(c),
      () => undefined,
    )
    return () => {
      vivo = false
    }
  }, [contar])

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

  const novas = contagem?.oportunidades_novas ?? 0
  const progresso = estado.progresso

  return (
    <div className="flex w-80 flex-col gap-3 p-4">
      <span className="text-lg font-semibold" aria-label="Radar de Leilões" role="img">
        Radar<span className="text-marca" aria-hidden="true">.</span>
      </span>
      {contagem && novas > 0 && (
        <div className="rounded-lg bg-gradient-to-br from-marca-forte to-marca p-3 text-white">
          <p className="flex items-baseline gap-2">
            <span className="text-3xl font-extrabold tabular-nums">{novas}</span>
            <span className="text-sm font-semibold">{novas === 1 ? "oportunidade nova" : "oportunidades novas"}</span>
          </p>
          {contagem.melhor && (
            <p className="text-sm">
              a melhor: {formatarCidade(contagem.melhor.cidade, contagem.melhor.uf)}, sobra{" "}
              {formatarReaisCurto(contagem.melhor.sobra)}
            </p>
          )}
        </div>
      )}
      <Button onClick={() => void abrirPaginaDoRadar()}>abrir o Radar</Button>
      <Button variant="outline" disabled={rodando} onClick={() => void chrome.runtime.sendMessage({ tipo: "iniciar" })}>
        ▶ verificar fila
      </Button>
      {progresso && rodando && (
        <div className="flex flex-col gap-1">
          <div
            role="progressbar"
            aria-valuemin={0}
            aria-valuenow={progresso.feitos}
            aria-valuemax={progresso.total}
            className="h-2 overflow-hidden rounded-full bg-muted"
          >
            <div
              className="h-full bg-foreground"
              style={{ width: `${progresso.total > 0 ? (progresso.feitos / progresso.total) * 100 : 0}%` }}
            />
          </div>
          <p className="text-sm text-muted-foreground">{textoProgresso(progresso)}</p>
        </div>
      )}
      {estado.fim && !rodando && <p className="text-sm">{estado.fim.mensagem}</p>}
      <footer className="flex flex-col gap-1 border-t pt-3 text-xs text-muted-foreground">
        <p>{RODAPE}</p>
        <a href="#" className="underline" onClick={() => void chrome.runtime.openOptionsPage()}>
          Opções
        </a>
      </footer>
    </div>
  )
}
