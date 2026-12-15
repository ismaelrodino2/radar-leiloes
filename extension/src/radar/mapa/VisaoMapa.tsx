import { useId, useMemo, useState } from "react"
import { Label } from "@/components/ui/label"
import { Switch } from "@/components/ui/switch"
import type { ItemImovel } from "../api"
import { Preco, Sobra } from "../componentes"
import { formatarCidade } from "../formato"
import { SeloNovidade } from "../inicio"
import { hashDe } from "../rotas"
import { CORES, type CorPonto } from "./cores"
import { MapaLeaflet } from "./MapaLeaflet"
import { montarMapa, textoMotivoSemPonto, type GrupoMapa } from "./pontos"

interface Props {
  itens: ItemImovel[]
  abrir: (numero: string) => void
}

function Bolinha({ cor, vazada = false }: { cor: CorPonto; vazada?: boolean }) {
  const c = CORES[cor]
  return (
    <span
      aria-hidden="true"
      className="inline-block size-3 rounded-full border-2"
      style={{ borderColor: c, backgroundColor: vazada ? "transparent" : c }}
    />
  )
}

function Legenda() {
  return (
    <div role="group" aria-label="Legenda" className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
      <span className="flex items-center gap-1.5">
        <Bolinha cor="verde" /> <span>passou na etapa 1</span>
      </span>
      <span className="flex items-center gap-1.5">
        <Bolinha cor="vermelho" /> <span>red flag</span>
      </span>
      <span className="flex items-center gap-1.5">
        <Bolinha cor="cinza" /> <span>outros</span>
      </span>
      <span className="flex items-center gap-1.5">
        <Bolinha cor="cinza" vazada /> <span>vazado: achado só pela rua, posição aproximada</span>
      </span>
    </div>
  )
}

function LinkImovel({ numero, abrir }: { numero: string; abrir: (numero: string) => void }) {
  return (
    <a
      className="underline"
      href={hashDe({ tela: "imovel", numero })}
      onClick={(e) => {
        e.preventDefault()
        abrir(numero)
      }}
    >
      {numero}
    </a>
  )
}

/** O que a API mandou do imóvel clicado: preço, sobra, como o endereço foi achado e o detalhe. */
function CartaoDoGrupo({ grupo, abrir }: { grupo: GrupoMapa; abrir: (numero: string) => void }) {
  return (
    <section
      role="region"
      aria-label="Imóveis neste ponto"
      className="absolute top-3 right-3 z-[1100] max-h-[60vh] w-72 space-y-3 overflow-y-auto rounded-xl border bg-card p-3 text-xs shadow-md"
    >
      {grupo.itens.map((item) => (
        <div key={item.numero} className="space-y-1 border-b pb-2 last:border-b-0 last:pb-0">
          <div className="flex items-center justify-between gap-2">
            <span className="text-sm font-medium">{formatarCidade(item.cidade, item.uf)}</span>
            <SeloNovidade item={item} />
          </div>
          <div className="text-muted-foreground">{item.bairro}</div>
          <div className="flex gap-6">
            <Preco preco={item.preco} rotulo={item.rotulo_preco} />
            <div>
              <div className="text-muted-foreground">sobra</div>
              <Sobra sobra={item.sobra} soPelaFolga={item.so_pela_folga} />
            </div>
          </div>
          {item.texto_precisao !== null && <div className="text-muted-foreground">{item.texto_precisao}</div>}
          <LinkImovel numero={item.numero} abrir={abrir} />
        </div>
      ))}
    </section>
  )
}

function SemPonto({ itens, abrir }: { itens: ItemImovel[]; abrir: (numero: string) => void }) {
  return (
    <section
      role="region"
      aria-label="Sem ponto no mapa"
      className="max-h-96 space-y-2 overflow-y-auto rounded-xl border bg-card px-3 pb-3 lg:h-full lg:max-h-none"
    >
      <h3 className="sticky top-0 bg-card py-2 text-xs font-extrabold tracking-wider uppercase">
        Sem ponto no mapa ({itens.length})
      </h3>
      <ul className="space-y-1.5 text-xs text-muted-foreground">
        {itens.map((item) => (
          <li key={item.numero}>
            <div className="font-medium text-foreground/80">{formatarCidade(item.cidade, item.uf)}</div>
            <div>{item.bairro}</div>
            <LinkImovel numero={item.numero} abrir={abrir} />
            {item.motivo_sem_ponto !== null && <div>{textoMotivoSemPonto(item.motivo_sem_ponto)}</div>}
          </li>
        ))}
      </ul>
    </section>
  )
}

/** A visão "Mapa" da lista: a chave, a legenda, o mapa e os imóveis que ficaram sem ponto. */
export function VisaoMapa({ itens, abrir }: Props) {
  const idChave = useId()
  const [soPassaram, setSoPassaram] = useState(false)
  const [selecionado, setSelecionado] = useState<string | null>(null)
  const { grupos, semPonto } = useMemo(() => montarMapa(itens, soPassaram), [itens, soPassaram])
  const aberto = grupos.find((g) => g.chave === selecionado) ?? null

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <Legenda />
        <div className="flex items-center gap-2">
          <Switch id={idChave} checked={soPassaram} onCheckedChange={setSoPassaram} />
          <Label htmlFor={idChave}>só os que passaram na etapa 1</Label>
        </div>
      </div>
      <div className="grid gap-4 lg:h-[calc(100vh-16rem)] lg:min-h-[28rem] lg:grid-cols-[1fr_16rem]">
        <div className="relative isolate h-[60vh] min-w-0 lg:h-full">
          {grupos.length === 0 ? (
            <p className="h-full rounded-xl border bg-card p-6 text-muted-foreground">Nenhum imóvel com ponto no mapa aqui.</p>
          ) : (
            <>
              <MapaLeaflet grupos={grupos} selecionado={aberto?.chave ?? null} aoSelecionar={setSelecionado} />
              {aberto !== null && <CartaoDoGrupo grupo={aberto} abrir={abrir} />}
            </>
          )}
        </div>
        <SemPonto itens={semPonto} abrir={abrir} />
      </div>
    </div>
  )
}
