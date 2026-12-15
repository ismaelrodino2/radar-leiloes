import type { ReactNode } from "react"
import type { ApiPagina } from "./api"
import { RODAPE } from "./formato"
import { hashDe, useRota, type Rota } from "./rotas"
import { Configuracoes } from "./telas/Configuracoes"
import { Detalhe } from "./telas/Detalhe"
import { Lista } from "./telas/Lista"

/** Cabeçalho, conteúdo e o rodapé fixo que aparece em todas as telas. */
export function Moldura({ tela, children }: { tela?: Rota["tela"]; children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex items-center gap-6 border-b px-6 py-3">
        <span className="font-semibold" aria-label="Radar de Leilões" role="img">
          Radar<span className="text-marca" aria-hidden="true">.</span>
        </span>
        <nav className="flex gap-4 text-sm">
          <a className={tela === "lista" ? "font-medium" : "text-muted-foreground"} href={hashDe({ tela: "lista" })}>
            Imóveis
          </a>
          <a
            className={tela === "configuracoes" ? "font-medium" : "text-muted-foreground"}
            href={hashDe({ tela: "configuracoes" })}
          >
            Configurações
          </a>
        </nav>
      </header>
      <main className="flex-1">{children}</main>
      <footer className="sticky bottom-0 border-t bg-background px-6 py-2 text-xs text-muted-foreground">{RODAPE}</footer>
    </div>
  )
}

export function App({ api }: { api: ApiPagina }) {
  const rota = useRota()
  return (
    <Moldura tela={rota.tela}>
      {rota.tela === "imovel" ? (
        <Detalhe key={rota.numero} numero={rota.numero} api={api} />
      ) : rota.tela === "configuracoes" ? (
        <Configuracoes api={api} />
      ) : (
        <Lista api={api} />
      )}
    </Moldura>
  )
}
