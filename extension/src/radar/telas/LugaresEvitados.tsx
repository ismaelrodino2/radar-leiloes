import { useEffect, useState } from "react"
import { ErroApi } from "../../api"
import { Button } from "@/components/ui/button"
import type { ApiPagina, LugarEvitado } from "../api"
import { mensagemDe, Secao } from "../componentes"
import { formatarCidade, formatarDia } from "../formato"

function nome(lugar: LugarEvitado): string {
  const cidade = formatarCidade(lugar.cidade, lugar.uf)
  return lugar.bairro === null ? `${cidade} (cidade inteira)` : `${cidade}, bairro ${lugar.bairro}`
}

/** A lista "nunca mais": fica só no banco; aqui só se vê e se remove. */
export function LugaresEvitados({ api }: { api: ApiPagina }) {
  const [lugares, setLugares] = useState<LugarEvitado[] | null>(null)
  const [aviso, setAviso] = useState("")

  useEffect(() => {
    let valendo = true
    api.listarLugaresEvitados().then(
      (lista) => valendo && setLugares(lista),
      (e: unknown) => valendo && setAviso(mensagemDe(e)),
    )
    return () => {
      valendo = false
    }
  }, [api])

  async function remover(id: number) {
    try {
      await api.removerLugarEvitado(id)
    } catch (e) {
      // 404: já tinha saído (outra aba, "desfazer"); a linha some do mesmo jeito.
      if (!(e instanceof ErroApi && e.status === 404)) {
        setAviso(mensagemDe(e))
        return
      }
    }
    setLugares((l) => (l === null ? l : l.filter((lugar) => lugar.id !== id)))
    setAviso("")
  }

  return (
    <Secao titulo="Lugares que você evita">
      <div className="space-y-2 text-sm">
        {lugares !== null && lugares.length === 0 && (
          <p className="text-muted-foreground">Nenhum lugar na lista. Use "nunca mais" no detalhe de um imóvel.</p>
        )}
        {lugares !== null && lugares.length > 0 && (
          <ul className="space-y-1">
            {lugares.map((lugar) => (
              <li key={lugar.id} className="flex flex-wrap items-center gap-3">
                <span>{nome(lugar)}</span>
                <span className="text-xs text-muted-foreground">desde {formatarDia(lugar.criado_em)}</span>
                <Button variant="ghost" size="sm" onClick={() => void remover(lugar.id)}>
                  remover
                </Button>
              </li>
            ))}
          </ul>
        )}
        {aviso && <p>{aviso}</p>}
      </div>
    </Secao>
  )
}
