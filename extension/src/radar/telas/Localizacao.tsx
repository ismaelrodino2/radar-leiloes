import { cn } from "cn"
import { Button } from "@/components/ui/button"
import type { LocalizacaoDetalhe } from "../api"
import { LinkExterno, Secao } from "../componentes"
import { formatarPontos } from "../formato"

interface Props {
  localizacao: LocalizacaoDetalhe
  /** Bairro do imóvel, como veio do CSV; vazio esconde o "nunca mais este bairro". */
  bairro: string
  /** Um "nunca mais" em andamento: os botões ficam desligados. */
  ocupado?: boolean
  /** `null` = a cidade inteira. */
  aoEvitar: (bairro: string | null) => void
}

/** A nota aberta, sinal por sinal (spec da localização, 6.7). Só mostra o que a API devolve. */
export function Localizacao({ localizacao: loc, bairro, ocupado = false, aoEvitar }: Props) {
  const medida = loc.nota !== null
  return (
    <Secao titulo="Localização">
      <div className="space-y-3 text-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          {medida ? (
            <p className={cn("font-medium", loc.fraca && "text-destructive")}>
              {`nota ${formatarPontos(loc.nota ?? 0)}${loc.fraca ? ", localização fraca" : ""}${loc.parcial ? " (parcial)" : ""}`}
            </p>
          ) : (
            <p className="text-muted-foreground">{loc.texto_precisao}</p>
          )}
          <LinkExterno href={loc.google_maps}>ver no Google Maps</LinkExterno>
        </div>
        {loc.aviso_calibracao && <p className="text-xs text-muted-foreground">{loc.aviso_calibracao}</p>}
        {loc.parcelas.length > 0 && (
          <ul className="space-y-1">
            {loc.parcelas.map((p) => (
              <li key={p.sinal} className="flex justify-between gap-4">
                <span>{p.texto}</span>
                {/* Sinal não verificado não vale zero: fica sem número. */}
                <span className="tabular-nums">{p.faixa === null ? "" : formatarPontos(p.pontos)}</span>
              </li>
            ))}
          </ul>
        )}
        {medida && <p className="text-muted-foreground">{loc.texto_precisao}</p>}
        <div className="flex flex-wrap gap-2">
          {bairro.trim() !== "" && (
            <Button variant="outline" size="sm" disabled={ocupado} onClick={() => aoEvitar(bairro)}>
              nunca mais este bairro
            </Button>
          )}
          <Button variant="outline" size="sm" disabled={ocupado} onClick={() => aoEvitar(null)}>
            nunca mais esta cidade
          </Button>
        </div>
        {/* O aviso de triagem (`loc.aviso`) já está no rodapé de toda página do Radar. */}
        {loc.parcelas.length > 0 && <p className="text-xs text-muted-foreground">{loc.atribuicao}</p>}
      </div>
    </Secao>
  )
}
