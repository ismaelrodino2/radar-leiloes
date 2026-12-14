import { useEffect, useState } from "react"
import { cn } from "cn"
import { Badge } from "@/components/ui/badge"
import { Label } from "@/components/ui/label"
import { Switch } from "@/components/ui/switch"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { BotaoEmail } from "../BotaoEmail"
import type { ApiPagina, EstadoImovel, FiltroImoveis, ItemImovel } from "../api"
import { Carregando, Desconto, Preco, SeloEstado, Sobra } from "../componentes"
import { ESTADOS_EM_ORDEM, formatarCidade, formatarPontos, formatarReais, origemDoAchado, rotuloEstado, rotuloMotivo, rotuloRegra } from "../formato"
import { hashDe, irPara } from "../rotas"
import { Erro } from "./Erro"

type Aba = "todos" | EstadoImovel

interface Props {
  api: ApiPagina
  abrir?: (numero: string) => void
}

function Observacoes({ item }: { item: ItemImovel }) {
  // Regra que reprovou na etapa 1 também é red flag: aparece uma vez só, em vermelho.
  const regrasVermelhas = new Set<string>(item.red_flags.map((r) => r.regra))
  const motivos = item.motivos.filter((m) => !regrasVermelhas.has(m))
  return (
    <div className="flex flex-wrap gap-1">
      {item.red_flags.map((r) => (
        <Badge
          key={r.regra}
          variant="outline"
          className="border-destructive text-destructive"
          title={origemDoAchado(r.fonte, r.nota)}
        >
          red flag: {rotuloRegra(r.regra)}
        </Badge>
      ))}
      {motivos.length > 0 && <span className="text-xs text-muted-foreground">não passou:</span>}
      {motivos.map((m) => (
        <Badge key={m} variant="secondary">
          {rotuloMotivo(m)}
        </Badge>
      ))}
      {item.alertas.map((a) => (
        <Badge key={a} variant="outline" className="border-destructive text-destructive">
          {rotuloMotivo(a)}
        </Badge>
      ))}
      {item.informativos.map((i) => (
        <span key={i} className="text-xs text-muted-foreground">
          {i}
        </span>
      ))}
      {item.verificacao_antiga && <span className="text-xs text-muted-foreground">verificação antiga</span>}
      {item.dados_mudaram && <span className="text-xs text-muted-foreground">os dados mudaram desde a verificação</span>}
    </div>
  )
}

/** A nota que a API mandou; vermelho só quando ela é fraca (é risco). */
function NotaLocalizacao({ item }: { item: ItemImovel }) {
  if (item.nota_localizacao === null) return <span className="text-xs text-muted-foreground">sem nota</span>
  return (
    <div>
      <div className={cn("tabular-nums", item.localizacao_fraca && "font-medium text-destructive")}>
        {formatarPontos(item.nota_localizacao)}
      </div>
      {item.nota_provisoria && <div className="text-xs text-muted-foreground">provisória</div>}
    </div>
  )
}

export function Lista({ api, abrir = (numero) => irPara({ tela: "imovel", numero }) }: Props) {
  const [aba, setAba] = useState<Aba>("todos")
  const [soAcompanhados, setSoAcompanhados] = useState(false)
  const [itens, setItens] = useState<ItemImovel[] | null>(null)
  const [erro, setErro] = useState<unknown>(null)

  useEffect(() => {
    let valendo = true
    const filtro: FiltroImoveis = {}
    if (aba !== "todos") filtro.estado = aba
    if (soAcompanhados) filtro.acompanhados = true
    api.listarImoveis(filtro).then(
      (lista) => valendo && setItens(lista),
      (e: unknown) => valendo && setErro(e),
    )
    return () => {
      valendo = false
    }
  }, [api, aba, soAcompanhados])

  /** Troca o filtro e volta ao "Carregando...": a lista da aba anterior não fica na tela. */
  function filtrar(mudar: () => void) {
    setItens(null)
    mudar()
  }

  if (erro) return <Erro erro={erro} />

  return (
    <div className="space-y-4 p-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <Tabs value={aba} onValueChange={(v) => filtrar(() => setAba(v as Aba))}>
          <TabsList className="h-auto flex-wrap">
            <TabsTrigger value="todos">Todos</TabsTrigger>
            {ESTADOS_EM_ORDEM.map((e) => (
              <TabsTrigger key={e} value={e}>
                {rotuloEstado(e)}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
        <div className="flex flex-wrap items-center gap-4">
          <BotaoEmail api={api} />
          <div className="flex items-center gap-2">
            <Switch
              id="so-acompanhados"
              checked={soAcompanhados}
              onCheckedChange={(v) => filtrar(() => setSoAcompanhados(v))}
            />
            <Label htmlFor="so-acompanhados">só acompanhados</Label>
          </div>
        </div>
      </div>
      {itens === null ? (
        <Carregando />
      ) : itens.length === 0 ? (
        <p className="text-muted-foreground">Nenhum imóvel aqui.</p>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Imóvel</TableHead>
              <TableHead>Preço</TableHead>
              <TableHead>Caixa necessário</TableHead>
              <TableHead>Sobra</TableHead>
              <TableHead>Desconto</TableHead>
              <TableHead>Localização</TableHead>
              <TableHead>Estado</TableHead>
              <TableHead>Motivo</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {itens.map((item) => (
              <TableRow key={item.numero} className="cursor-pointer align-top" onClick={() => abrir(item.numero)}>
                <TableCell className="whitespace-normal">
                  <div className="font-medium">{formatarCidade(item.cidade, item.uf)}</div>
                  <div className="text-xs text-muted-foreground">
                    {item.bairro} · {item.modalidade}
                  </div>
                  <a className="text-xs underline" href={hashDe({ tela: "imovel", numero: item.numero })}>
                    {item.numero}
                  </a>
                  {item.acompanhado && <div className="text-xs text-muted-foreground">acompanhado</div>}
                </TableCell>
                <TableCell>
                  <Preco preco={item.preco} rotulo={item.rotulo_preco} />
                </TableCell>
                <TableCell>{formatarReais(item.caixa_necessario)}</TableCell>
                <TableCell>
                  <Sobra sobra={item.sobra} soPelaFolga={item.so_pela_folga} />
                </TableCell>
                <TableCell className="max-w-56 whitespace-normal">
                  <Desconto desconto={item.desconto} descontoReal={item.desconto_real} />
                </TableCell>
                <TableCell>
                  <NotaLocalizacao item={item} />
                </TableCell>
                <TableCell>
                  <SeloEstado estado={item.estado} />
                </TableCell>
                <TableCell className="max-w-72 whitespace-normal">
                  <Observacoes item={item} />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  )
}
