import { abrirOpcoes } from "../../abas"
import { ErroApi } from "../../api"
import { Button } from "@/components/ui/button"
import { mensagemDe, Secao } from "../componentes"

function oQueFazer(erro: unknown): string {
  if (erro instanceof ErroApi && erro.status === undefined) {
    return "Suba a API: em backend/, rode `uv run python -m radar api` (ou `docker compose --profile api up -d --build` na raiz do projeto). Depois recarregue esta página."
  }
  if (erro instanceof ErroApi && erro.status === 401) {
    return "Confira o token nas opções da extensão: ele precisa ser igual ao RADAR_API_TOKEN do .env."
  }
  if (erro instanceof ErroApi && erro.status === 409) {
    return "Em backend/, rode `uv run python -m radar configurar` e depois recarregue esta página."
  }
  return "Recarregue a página. Se continuar, confira a URL e o token nas opções e o log da API."
}

/** Tela de erro: o que deu errado e o que fazer, em vez de uma página em branco. */
export function Erro({ erro }: { erro: unknown }) {
  return (
    <div className="p-6">
      <Secao titulo="Não deu para falar com o radar" className="max-w-xl">
        <p className="mb-2 font-medium">{mensagemDe(erro)}</p>
        <p className="mb-4 text-sm text-muted-foreground">{oQueFazer(erro)}</p>
        <Button variant="outline" onClick={() => void abrirOpcoes()}>
          abrir as opções
        </Button>
      </Secao>
    </div>
  )
}
