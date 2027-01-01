import { useEffect, useRef, type ReactNode } from "react"
import { cn } from "cn"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import type { ErroCampo, EstadoImovel, ItemImovel } from "./api"
import {
  AVISO_DESCONTO,
  AVISO_LANCE,
  formatarPercentual,
  formatarPontos,
  formatarReais,
  linkSeguro,
  rotuloEstado,
  textoDoLeilao,
} from "./formato"

// Pedaços de tela usados por mais de uma tela. Vermelho (text-destructive) só para red flag,
// alerta e "cabe só pela folga".

/** Classe das pílulas pequenas (selo NOVO, "caiu", "✓ bate com o que você pediu"); a cor vem de quem usa. */
export const PILULA = "rounded-full px-2 py-0.5 text-[10px] font-bold whitespace-nowrap"

export function SeloEstado({ estado }: { estado: EstadoImovel }) {
  const vermelho = estado === "red_flag"
  return (
    <Badge variant="outline" className={cn(vermelho && "border-destructive text-destructive")}>
      {rotuloEstado(estado)}
    </Badge>
  )
}

/** "o lance final pode ser maior": em todo rótulo da API que é de leilão (só "preço" é preço fechado). */
export function AvisoLance({ rotulo, className = "text-xs text-muted-foreground" }: { rotulo: string; className?: string }) {
  if (rotulo === "preço") return null
  return <div className={className}>{AVISO_LANCE}</div>
}

/** A data e o lance inicial do lote de leiloeiro; nada nos imóveis da Caixa. */
export function LinhaDoLeilao({ item, className }: { item: ItemImovel; className?: string }) {
  const texto = textoDoLeilao(item)
  return texto === null ? null : <div className={className}>{texto}</div>
}

/** Preço com o rótulo da API; o de leilão vem com o aviso. */
export function Preco({ preco, rotulo }: { preco: string; rotulo: string }) {
  return (
    <div>
      <div className="text-xs text-muted-foreground">{rotulo}</div>
      <div>{formatarReais(preco)}</div>
      <AvisoLance rotulo={rotulo} />
    </div>
  )
}

type CamposNota = Pick<ItemImovel, "nota_localizacao" | "localizacao_fraca" | "nota_provisoria">

/** A nota que a API mandou; vermelho só quando ela é fraca (é risco), e "provisória" quando a API
 * diz. `emLinha` cabe no meio de uma frase e herda a cor de quem está em volta. */
export function NotaLocalizacao({ item, emLinha = false }: { item: CamposNota; emLinha?: boolean }) {
  const vermelha = item.localizacao_fraca && "font-medium text-destructive"
  if (emLinha) {
    if (item.nota_localizacao === null) return <span>sem nota</span>
    return (
      <span>
        <span className={cn("tabular-nums", vermelha)}>{formatarPontos(item.nota_localizacao)}</span>
        {item.nota_provisoria && <span> (provisória)</span>}
      </span>
    )
  }
  if (item.nota_localizacao === null) return <span className="text-xs text-muted-foreground">sem nota</span>
  return (
    <div>
      <div className={cn("tabular-nums", vermelha)}>{formatarPontos(item.nota_localizacao)}</div>
      {item.nota_provisoria && <div className="text-xs text-muted-foreground">provisória</div>}
    </div>
  )
}

export function Desconto({ desconto, descontoReal }: { desconto: string; descontoReal: string | null }) {
  return (
    <div>
      <div>{formatarPercentual(desconto)}</div>
      <div className="text-xs text-muted-foreground">{AVISO_DESCONTO}</div>
      {descontoReal !== null && (
        <div className="text-xs">desconto real: {formatarPercentual(descontoReal)} (sobre o valor de mercado anotado por você)</div>
      )}
    </div>
  )
}

export function Sobra({ sobra, soPelaFolga }: { sobra: string; soPelaFolga: boolean }) {
  return (
    <div>
      <div className={cn(soPelaFolga && "text-destructive")}>{formatarReais(sobra)}</div>
      {soPelaFolga && <div className="text-xs text-destructive">cabe só pela folga</div>}
    </div>
  )
}

export function Secao({ titulo, children, className }: { titulo: string; children: ReactNode; className?: string }) {
  return (
    <Card role="region" aria-label={titulo} className={className}>
      <CardHeader>
        <CardTitle className="text-xs font-extrabold tracking-wider uppercase">{titulo}</CardTitle>
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  )
}

/** Link para fora a partir de um endereço da API; endereço que não é http(s) vira texto. */
export function LinkExterno({ href, children }: { href: string; children: ReactNode }) {
  const seguro = linkSeguro(href)
  if (seguro === null) return <span>{children}</span>
  return (
    <a className="underline" href={seguro} target="_blank" rel="noreferrer">
      {children}
    </a>
  )
}

export interface AcaoDoToast {
  rotulo: string
  aoClicar: () => void
}

/** Aviso curto no canto de baixo; some depois de `duracaoMs` ou pelo "fechar". Troque a `key` para
 * recomeçar a contagem com um texto novo. */
export function Toast({
  texto,
  acao,
  aoFechar,
  duracaoMs,
}: {
  texto: string
  acao?: AcaoDoToast
  aoFechar: () => void
  duracaoMs: number
}) {
  const fechar = useRef(aoFechar)
  fechar.current = aoFechar
  useEffect(() => {
    const t = setTimeout(() => fechar.current(), duracaoMs)
    return () => clearTimeout(t)
  }, [duracaoMs])
  return (
    <div
      role="status"
      className="fixed right-4 bottom-4 z-20 flex max-w-md items-center gap-3 rounded-md border bg-background px-4 py-3 text-sm shadow-md"
    >
      <span>{texto}</span>
      {acao && (
        <Button size="sm" variant="outline" onClick={acao.aoClicar}>
          {acao.rotulo}
        </Button>
      )}
      <Button size="sm" variant="ghost" onClick={aoFechar}>
        fechar
      </Button>
    </div>
  )
}

export function Carregando() {
  return <p className="p-6 text-muted-foreground">Carregando...</p>
}

/** Erros de validação que pertencem a um campo: o próprio caminho ou algo abaixo dele. */
export function errosDoCampo(erros: ErroCampo[], campo: string): ErroCampo[] {
  return erros.filter((e) => e.campo === campo || e.campo.startsWith(`${campo}.`))
}

/** Mensagens que aparecem logo abaixo do campo; o campo aponta para elas com aria-describedby. */
export function MensagensDoCampo({ id, erros }: { id: string; erros: ErroCampo[] }) {
  if (erros.length === 0) return null
  return (
    <p id={id} className="text-xs text-destructive">
      {erros.map((e) => e.mensagem).join("; ")}
    </p>
  )
}

/** Erros que não cabem em nenhum dos campos dados: aparecem como mensagem geral. */
export function errosSemCampo(erros: ErroCampo[], campos: string[]): ErroCampo[] {
  return erros.filter((e) => !campos.some((c) => errosDoCampo([e], c).length > 0))
}

/** Lista de erros gerais, com o caminho que o servidor mandou. */
export function ErrosGerais({ erros }: { erros: ErroCampo[] }) {
  if (erros.length === 0) return null
  return (
    <ul className="text-sm text-destructive">
      {erros.map((e) => (
        <li key={`${e.campo}-${e.mensagem}`}>
          {e.campo}: {e.mensagem}
        </li>
      ))}
    </ul>
  )
}

export function mensagemDe(erro: unknown): string {
  return erro instanceof Error ? erro.message : "erro inesperado"
}
