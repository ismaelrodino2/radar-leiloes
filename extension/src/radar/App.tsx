import type { ApiPagina } from "./api"
import { RODAPE } from "./formato"
import { hashDe, useRota } from "./rotas"
import { Configuracoes } from "./telas/Configuracoes"
import { Detalhe } from "./telas/Detalhe"
import { Lista } from "./telas/Lista"

export function App({ api }: { api: ApiPagina }) {
  const rota = useRota()
  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex items-center gap-6 border-b px-6 py-3">
        <span className="font-semibold">Radar de Leilões</span>
        <nav className="flex gap-4 text-sm">
          <a className={rota.tela === "lista" ? "font-medium" : "text-muted-foreground"} href={hashDe({ tela: "lista" })}>
            Imóveis
          </a>
          <a
            className={rota.tela === "configuracoes" ? "font-medium" : "text-muted-foreground"}
            href={hashDe({ tela: "configuracoes" })}
          >
            Configurações
          </a>
        </nav>
      </header>
      <main className="flex-1">
        {rota.tela === "imovel" ? (
          <Detalhe key={rota.numero} numero={rota.numero} api={api} />
        ) : rota.tela === "configuracoes" ? (
          <Configuracoes api={api} />
        ) : (
          <Lista api={api} />
        )}
      </main>
      <footer className="sticky bottom-0 border-t bg-background px-6 py-2 text-xs text-muted-foreground">{RODAPE}</footer>
    </div>
  )
}
