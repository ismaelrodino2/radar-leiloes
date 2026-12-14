import { useEffect, useId, useMemo, useState } from "react"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import type { ApiPagina, Municipio } from "../api"
import { mensagemDe } from "../componentes"

interface Props {
  uf: string
  escolhidas: Municipio[]
  onMudar: (escolhidas: Municipio[]) => void
  api: Pick<ApiPagina, "listarMunicipios">
  /** Rótulo do campo de texto; o padrão é "Cidades de UF". */
  rotulo?: string
  /** Texto quando não há nenhuma cidade escolhida. */
  vazio?: string
}

const MAXIMO_SUGESTOES = 8

/** Minúsculas e sem acento: "Água" e "agua" são a mesma busca. */
function chave(texto: string): string {
  return texto.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase().trim()
}

/**
 * Escolha de cidades de um estado: um campo de texto que filtra a lista do IBGE (por prefixo, sem acento)
 * e as escolhidas em badges com "×". Só aceita nome que está na lista que a API devolveu.
 */
export function EscolhaDeCidades({
  uf,
  escolhidas,
  onMudar,
  api,
  rotulo = `Cidades de ${uf}`,
  vazio = "(todas as cidades)",
}: Props) {
  const id = useId()
  const [lista, setLista] = useState<Municipio[]>([])
  const [falha, setFalha] = useState("")
  const [texto, setTexto] = useState("")

  useEffect(() => {
    let valendo = true
    setFalha("")
    api.listarMunicipios(uf).then(
      (l) => valendo && setLista(l),
      (e: unknown) => valendo && setFalha(mensagemDe(e)),
    )
    return () => {
      valendo = false
    }
  }, [api, uf])

  const sugestoes = useMemo(() => {
    const busca = chave(texto)
    if (!busca) return []
    const ja = new Set(escolhidas.map((m) => m.codigo))
    return lista.filter((m) => !ja.has(m.codigo) && chave(m.nome).startsWith(busca)).slice(0, MAXIMO_SUGESTOES)
  }, [texto, lista, escolhidas])

  function adicionar(m: Municipio) {
    onMudar([...escolhidas, m].sort((a, b) => a.nome.localeCompare(b.nome, "pt-BR")))
    setTexto("")
  }

  return (
    <div role="group" aria-label={`Escolha: ${rotulo}`} className="space-y-2">
      <Label htmlFor={id}>{rotulo}</Label>
      <div className="flex flex-wrap items-center gap-2">
        {escolhidas.length === 0 && <span className="text-sm text-muted-foreground">{vazio}</span>}
        {escolhidas.map((m) => (
          <Badge key={m.codigo} variant="secondary">
            {m.nome}
            <button
              type="button"
              aria-label={`remover ${m.nome}`}
              onClick={() => onMudar(escolhidas.filter((e) => e.codigo !== m.codigo))}
            >
              ×
            </button>
          </Badge>
        ))}
      </div>
      <Input
        id={id}
        className="max-w-sm"
        autoComplete="off"
        value={texto}
        onChange={(e) => setTexto(e.target.value)}
        onKeyDown={(e) => {
          if (e.key !== "Enter") return
          // Dentro do formulário, Enter não deve fazer mais nada além de escolher da lista.
          e.preventDefault()
          const primeira = sugestoes[0]
          if (primeira) adicionar(primeira)
        }}
      />
      {sugestoes.length > 0 && (
        <div role="listbox" aria-label={`Sugestões de ${uf}`} className="max-w-sm rounded-md border text-sm">
          {sugestoes.map((m) => (
            <button
              key={m.codigo}
              type="button"
              role="option"
              aria-selected={false}
              className="block w-full px-3 py-1 text-left hover:bg-accent"
              onClick={() => adicionar(m)}
            >
              {m.nome}
            </button>
          ))}
        </div>
      )}
      {falha && <p className="text-xs text-muted-foreground">não deu para carregar as cidades de {uf}: {falha}</p>}
    </div>
  )
}
