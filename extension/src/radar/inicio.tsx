import { useId, type ReactNode } from "react"
import { cn } from "cn"
import { Badge } from "@/components/ui/badge"
import type { Inicio, ItemImovel } from "./api"
import { AvisoLance, LinhaDoLeilao, NotaLocalizacao, PILULA } from "./componentes"
import {
  doSite,
  formatarCidade,
  formatarData,
  formatarPercentual,
  formatarReais,
  formatarReaisCurto,
  linkSeguro,
  rotuloDesconto,
  rotuloRegra,
} from "./formato"
import { hashDe } from "./rotas"

// O topo da tela inicial: os melhores e as novidades, como a API mandou (quem é novo e quem é
// melhor é decidido no servidor). Verde é oportunidade; vermelho só no selo de red flag e no
// "cabe só pela folga".

/** "NOVO", "voltou" ou "▼ caiu 12,00%"; nada quando o imóvel não é novidade. */
export function SeloNovidade({ item, className }: { item: ItemImovel; className?: string }) {
  if (item.novidade === null) return null
  if (item.novidade === "novo") return <span className={cn(PILULA, "bg-marca text-white", className)}>NOVO</span>
  const texto =
    item.novidade === "voltou"
      ? "voltou"
      : `▼ caiu ${item.queda_percentual === null ? "" : formatarPercentual(item.queda_percentual)}`.trim()
  return <span className={cn(PILULA, "bg-marca-suave text-marca-texto", className)}>{texto}</span>
}

/** A primeira foto do imóvel, pequena; sem foto (ou com endereço que não é http), nada no lugar. */
function Miniatura({ item }: { item: ItemImovel }) {
  const primeira = item.fotos[0]
  const foto = primeira === undefined ? null : linkSeguro(primeira)
  if (foto === null) return null
  return (
    <img
      src={foto}
      alt={`foto ${doSite(item)}`}
      className="h-11 w-14 shrink-0 rounded-md border-2 border-white/60 object-cover"
    />
  )
}

function Numero({ valor, rotulo }: { valor: ReactNode; rotulo: string }) {
  return (
    <div>
      <div className="text-sm font-extrabold tabular-nums">{valor}</div>
      <div className="text-[11px] opacity-80">{rotulo}</div>
    </div>
  )
}

function onde(item: ItemImovel): string {
  return `${formatarCidade(item.cidade, item.uf)} · ${item.bairro}`
}

/** Um dos melhores: verde, com a sobra em letra grande. O cartão inteiro abre o detalhe. */
export function CartaoDestaque({ item, posicao, grande }: { item: ItemImovel; posicao: number; grande: boolean }) {
  return (
    <a
      href={hashDe({ tela: "imovel", numero: item.numero })}
      className={cn(
        "flex flex-col gap-2 rounded-2xl bg-linear-to-br from-marca-forte to-marca p-4 text-white shadow-lg shadow-marca/30",
        "hover:shadow-xl focus-visible:ring-[3px] focus-visible:ring-marca/50 focus-visible:outline-none",
        "motion-safe:transition-all motion-safe:duration-500 motion-safe:starting:translate-y-2 motion-safe:starting:opacity-0",
        grande && "md:row-span-2",
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-bold tracking-widest text-marca-suave">Nº {posicao}</span>
        <SeloNovidade item={item} className="ring-1 ring-white/70" />
      </div>
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className={cn("leading-none font-extrabold tabular-nums", grande ? "text-5xl" : "text-3xl")}>
            {formatarReaisCurto(item.sobra)}
          </div>
          <div className="mt-1 text-xs text-marca-suave">de sobra no seu caixa</div>
        </div>
        <Miniatura item={item} />
      </div>
      <div className={cn("font-bold", grande ? "mt-auto text-base" : "text-sm")}>{onde(item)}</div>
      <div className="flex flex-wrap gap-x-4 gap-y-2 border-t border-white/20 pt-2">
        <Numero valor={formatarReais(item.preco)} rotulo={item.rotulo_preco} />
        <Numero valor={rotuloDesconto(item.desconto, item.desconto_real)} rotulo="desconto" />
        <Numero valor={<NotaLocalizacao item={item} emLinha />} rotulo="localização" />
      </div>
      <LinhaDoLeilao item={item} className="text-[11px] opacity-80" />
      <AvisoLance rotulo={item.rotulo_preco} className="text-[11px] opacity-80" />
    </a>
  )
}

/** Uma novidade: cartão branco, a mesma sobra em destaque e os selos. */
export function CartaoNovidade({ item }: { item: ItemImovel }) {
  const regras = item.red_flags.map((r) => rotuloRegra(r.regra)).join(" · ")
  return (
    <a
      href={hashDe({ tela: "imovel", numero: item.numero })}
      className="flex flex-col gap-1 rounded-xl border bg-card p-3 text-card-foreground hover:bg-accent/50 focus-visible:ring-[3px] focus-visible:ring-ring/50 focus-visible:outline-none"
    >
      <div className="flex min-h-5 flex-wrap items-center gap-1">
        <SeloNovidade item={item} />
        {item.red_flags.length > 0 && (
          <Badge variant="outline" className="border-destructive text-destructive" title={regras}>
            red flag
          </Badge>
        )}
      </div>
      {item.red_flags.length > 0 && <div className="text-xs text-muted-foreground">{regras}</div>}
      <div className="flex items-start justify-between gap-2">
        <div>
          <div
            className={cn(
              "text-2xl leading-tight font-extrabold tabular-nums",
              // Folga é risco (vermelho); com red flag, a sobra não é oportunidade (neutro).
              item.so_pela_folga ? "text-destructive" : item.red_flags.length > 0 ? "text-foreground" : "text-marca-texto",
            )}
          >
            {formatarReaisCurto(item.sobra)}
          </div>
          {item.so_pela_folga ? (
            <div className="text-xs text-destructive">cabe só pela folga</div>
          ) : (
            <div className="text-xs text-muted-foreground">de sobra no seu caixa</div>
          )}
        </div>
        <Miniatura item={item} />
      </div>
      <div className="text-sm font-medium">{onde(item)}</div>
      <div className="text-xs text-muted-foreground">
        {item.rotulo_preco} {formatarReais(item.preco)} · {rotuloDesconto(item.desconto, item.desconto_real)} ·
        localização <NotaLocalizacao item={item} emLinha />
      </div>
      <LinhaDoLeilao item={item} className="text-xs text-muted-foreground" />
      <AvisoLance rotulo={item.rotulo_preco} />
    </a>
  )
}

function Secao({ titulo, detalhe, children }: { titulo: string; detalhe?: string; children: ReactNode }) {
  const id = useId()
  return (
    <section aria-labelledby={id} className="space-y-2">
      <div className="flex flex-wrap items-baseline gap-2">
        <h2 id={id} className="text-xs font-extrabold tracking-wider uppercase">
          {titulo}
        </h2>
        {detalhe && <span className="text-xs text-muted-foreground">{detalhe}</span>}
      </div>
      {children}
    </section>
  )
}

/** "Os melhores agora" (o nº 1 maior) e "Novidades" desde a abertura anterior. */
export function Destaques({ inicio }: { inicio: Inicio }) {
  const desde = formatarData(inicio.desde)
  // O servidor tira das novidades quem já está nos melhores: se o topo tem novidade, não é "nada novo".
  const novidadeNoTopo = inicio.melhores.some((item) => item.novidade !== null)
  const semNovidade = novidadeNoTopo ? `Nada mais de novo desde ${desde}.` : `Nada novo desde ${desde}.`
  return (
    <div className="space-y-6">
      {inicio.aviso_saude && (
        <p role="status" className="rounded-xl border bg-muted p-3 text-sm font-medium">
          {inicio.aviso_saude}
        </p>
      )}
      <Secao titulo="Os melhores agora">
        {inicio.melhores.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nenhum imóvel passou em tudo agora.</p>
        ) : (
          <div className="grid gap-3 md:grid-cols-[1.6fr_1fr] md:grid-rows-2">
            {inicio.melhores.map((item, i) => (
              <CartaoDestaque key={item.numero} item={item} posicao={i + 1} grande={i === 0} />
            ))}
          </div>
        )}
      </Secao>
      {inicio.novidades.length === 0 ? (
        <Secao titulo="Novidades">
          <p className="text-sm text-muted-foreground">{semNovidade}</p>
        </Secao>
      ) : (
        <Secao titulo="Novidades" detalhe={`desde a sua última visita, em ${desde}`}>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {inicio.novidades.map((item) => (
              <CartaoNovidade key={item.numero} item={item} />
            ))}
          </div>
        </Secao>
      )}
    </div>
  )
}
