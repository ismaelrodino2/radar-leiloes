import type { ReactNode } from "react"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
import type { DetalheImovel } from "../api"
import { Sobra } from "../componentes"
import { formatarPercentual, formatarPercentualCurto, formatarPontos, formatarReais, rotuloDesconto } from "../formato"

// As 4 respostas do detalhe (spec visual, 7.1 item 4). Os cartões são neutros: nenhum fica verde,
// porque dizer que uma resposta é "boa" seria uma regra nova. Vermelho só no risco que a API já
// marca (localização fraca, "cabe só pela folga" e a regra de financiamento nos red flags ou alertas).

const GRANDE = "text-2xl font-bold tabular-nums"
const PEQUENO = "text-xs text-muted-foreground"

function Resposta({ titulo, vermelho = false, children }: { titulo: string; vermelho?: boolean; children: ReactNode }) {
  return (
    <section
      role="region"
      aria-label={titulo}
      className={cn(
        "space-y-1 rounded-xl border bg-card p-4 text-card-foreground",
        vermelho && "border-destructive text-destructive",
      )}
    >
      <h2 className={cn("text-xs font-semibold", vermelho ? "text-destructive" : "text-muted-foreground")}>{titulo}</h2>
      {children}
    </section>
  )
}

function RespostaLocalizacao({ d }: { d: DetalheImovel }) {
  const loc = d.localizacao
  return (
    <Resposta titulo="Localização">
      {loc.nota !== null && (
        <div className="flex flex-wrap items-baseline gap-x-2">
          <span className={cn(GRANDE, loc.fraca && "text-destructive")}>{formatarPontos(loc.nota)}</span>
          {loc.fraca && <span className="text-sm font-medium text-destructive">localização fraca</span>}
          {loc.parcial && <span className={PEQUENO}>parcial</span>}
          {loc.aviso_calibracao !== null && <span className={PEQUENO}>provisória</span>}
        </div>
      )}
      <p className={PEQUENO}>{loc.texto_precisao}</p>
    </Resposta>
  )
}

function RespostaValeMesmo({ d, aoAnotarValor }: { d: DetalheImovel; aoAnotarValor: () => void }) {
  if (d.desconto_real !== null) {
    const anotado = d.valor_mercado === null ? "" : ` (${formatarReais(d.valor_mercado)})`
    return (
      <Resposta titulo="Vale mesmo?">
        <div className={GRANDE}>{rotuloDesconto(d.desconto, d.desconto_real)}</div>
        <p className="text-sm">{`sobre o valor de mercado que você anotou${anotado}`}</p>
        <p className={PEQUENO}>{rotuloDesconto(d.desconto, null)}</p>
      </Resposta>
    )
  }
  return (
    <Resposta titulo="Vale mesmo?">
      <div className={GRANDE}>{formatarPercentual(d.desconto)}</div>
      <p className="text-sm">sobre a avaliação do banco</p>
      <Button variant="link" className="h-auto p-0 text-sm underline" onClick={aoAnotarValor}>
        anotar o valor de mercado
      </Button>
    </Resposta>
  )
}

function RespostaEntrada({ d }: { d: DetalheImovel }) {
  return (
    <Resposta titulo="Entrada">
      <div className={GRANDE}>{formatarReais(d.caixa_necessario)}</div>
      <div className="text-sm">
        {Number(d.sobra) < 0 ? (
          <>
            <div className={PEQUENO}>falta no seu caixa</div>
            <Sobra sobra={d.sobra.replace("-", "")} soPelaFolga={d.so_pela_folga} />
          </>
        ) : (
          <>
            <div className={PEQUENO}>sobra no seu caixa</div>
            <Sobra sobra={d.sobra} soPelaFolga={d.so_pela_folga} />
          </>
        )}
      </div>
    </Resposta>
  )
}

const REGRA_FINANCIAMENTO = "nao_aceita_financiamento"

function RespostaFinanciamento({ d }: { d: DetalheImovel }) {
  // Só repete o risco que a API já marcou; a página não compara nada por conta própria.
  const vermelho =
    d.red_flags.some((r) => r.regra === REGRA_FINANCIAMENTO) || d.alertas.includes(REGRA_FINANCIAMENTO)
  return (
    <Resposta titulo="Financiamento" vermelho={vermelho}>
      <div className={GRANDE}>{d.aceita_financiamento ? "aceita" : "não aceita"}</div>
      {d.financiamento_preferido !== null && (
        <p className="text-sm">{`você financia ${formatarPercentualCurto(d.financiamento_preferido)}`}</p>
      )}
    </Resposta>
  )
}

/** Localização, vale mesmo?, entrada e financiamento, lado a lado, só com o que a API mandou. */
export function Respostas({ d, aoAnotarValor }: { d: DetalheImovel; aoAnotarValor: () => void }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <RespostaLocalizacao d={d} />
      <RespostaValeMesmo d={d} aoAnotarValor={aoAnotarValor} />
      <RespostaEntrada d={d} />
      <RespostaFinanciamento d={d} />
    </div>
  )
}
