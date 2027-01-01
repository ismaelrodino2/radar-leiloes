import { Fragment, useEffect, useId, useRef, useState } from "react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { Switch } from "@/components/ui/switch"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { BotaoEmail } from "../BotaoEmail"
import { POR_PAGINA, type ApiPagina, type EstadoImovel, type FiltroImoveis, type Inicio, type ItemImovel, type OrdemImoveis } from "../api"
import { Carregando, Desconto, LinhaDoLeilao, NotaLocalizacao, Preco, SeloEstado, Sobra, mensagemDe } from "../componentes"
import { ESTADOS_EM_ORDEM, formatarCidade, formatarReais, origemDoAchado, rotuloEstado, rotuloMotivo, rotuloRegra } from "../formato"
import { Destaques } from "../inicio"
import { VisaoMapa } from "../mapa/VisaoMapa"
import { hashDe, irPara, useRota } from "../rotas"
import { Erro } from "./Erro"

type Aba = "todos" | "quase_passou" | EstadoImovel

const ORDENS: { valor: OrdemImoveis; rotulo: string }[] = [
  { valor: "relevancia", rotulo: "Relevância" },
  { valor: "novos", rotulo: "Novos primeiro" },
  { valor: "menor_caixa", rotulo: "Menor caixa necessário" },
  { valor: "maior_desconto", rotulo: "Maior desconto" },
]

const CABECALHO = "h-8 text-xs font-medium text-muted-foreground"

interface Props {
  api: ApiPagina
  abrir?: (numero: string) => void
  /** Chamado uma vez, depois que a abertura foi registrada no servidor. */
  aoAbrir?: () => void
}

/** Pede ao worker para atualizar o número do ícone (a abertura zera as oportunidades novas).
 * Fora da extensão (testes, página aberta à parte) não faz nada. */
export function avisarWorker(): void {
  try {
    if (typeof chrome === "undefined" || !chrome.runtime?.sendMessage) return
    void Promise.resolve(chrome.runtime.sendMessage({ tipo: "contagem" })).catch(() => {})
  } catch {
    // Sem worker para ouvir: o número só espera o próximo alarme.
  }
}

type EstadoInicio = { tipo: "carregando" } | { tipo: "pronto"; inicio: Inicio } | { tipo: "erro"; erro: unknown }

/** A abertura de cada `ApiPagina` (uma por carga da página, criada em `iniciar.tsx`). Fica fora do
 * componente: ir ao detalhe desmonta a Lista, e voltar não pode registrar outra abertura. */
const aberturas = new WeakMap<ApiPagina, Promise<Inicio>>()

/** Registra a abertura uma vez por carga da página e avisa o worker depois. Se falhar, a próxima
 * volta à lista tenta de novo. */
function abrirUmaVez(api: ApiPagina, aoAbrir: () => void): Promise<Inicio> {
  const ja = aberturas.get(api)
  if (ja !== undefined) return ja
  const promessa = api.abrirInicio()
  aberturas.set(api, promessa)
  promessa.then(aoAbrir, () => aberturas.delete(api))
  return promessa
}

function useInicio(api: ApiPagina, aoAbrir: () => void): EstadoInicio {
  const avisar = useRef(aoAbrir)
  avisar.current = aoAbrir
  const [estado, setEstado] = useState<EstadoInicio>({ tipo: "carregando" })
  useEffect(() => {
    let valendo = true
    abrirUmaVez(api, () => avisar.current()).then(
      (inicio) => valendo && setEstado({ tipo: "pronto", inicio }),
      (erro: unknown) => valendo && setEstado({ tipo: "erro", erro }),
    )
    return () => {
      valendo = false
    }
  }, [api])
  return estado
}

/** O topo da aba "Todos": os destaques, ou o erro deles sem vermelho (não é risco). */
function Topo({ estado }: { estado: EstadoInicio }) {
  if (estado.tipo === "carregando") return null
  if (estado.tipo === "erro") {
    return (
      <p className="text-sm text-muted-foreground">
        Não deu para carregar os destaques: {mensagemDe(estado.erro)}. A lista abaixo continua valendo.
      </p>
    )
  }
  return <Destaques inicio={estado.inicio} />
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
      {item.falta_caixa !== null && (
        <span className="text-xs text-muted-foreground">falta {formatarReais(item.falta_caixa)} no caixa</span>
      )}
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

/** Por que a lista está vazia, conforme o filtro que a esvaziou. */
function mensagemVazia(aba: Aba, soNovos: boolean): string {
  if (soNovos) return "Nada novo desde a última abertura"
  if (aba === "quase_passou") return "Nenhum imóvel passou em tudo menos um critério"
  return "Nenhum imóvel aqui."
}

/** Os estados escolhidos na configuração; sem configuração (ou com erro), nenhum: o seletor some. */
function useUfsEscolhidas(api: ApiPagina): string[] {
  const [ufs, setUfs] = useState<string[]>([])
  useEffect(() => {
    let valendo = true
    api.lerConfiguracao().then(
      (c) => valendo && setUfs(Object.keys(c.preferencias.estados).sort()),
      () => valendo && setUfs([]),
    )
    return () => {
      valendo = false
    }
  }, [api])
  return ufs
}

export function Lista({ api, abrir = (numero) => irPara({ tela: "imovel", numero }), aoAbrir = avisarWorker }: Props) {
  const inicio = useInicio(api, aoAbrir)
  const rota = useRota()
  const noMapa = rota.tela === "lista" && rota.ver === "mapa"
  const idTodos = useId()
  const [aba, setAba] = useState<Aba>("todos")
  const [soAcompanhados, setSoAcompanhados] = useState(false)
  const [soNovos, setSoNovos] = useState(false)
  const [ordem, setOrdem] = useState<OrdemImoveis>("relevancia")
  const [uf, setUf] = useState("")
  const [pagina, setPagina] = useState(1)
  const [total, setTotal] = useState<number | null>(null)
  const ufs = useUfsEscolhidas(api)
  const [itens, setItens] = useState<ItemImovel[] | null>(null)
  const [erro, setErro] = useState<unknown>(null)

  // A primeira lista espera a abertura terminar (certa ou com erro): a janela das novidades só
  // anda para a frente no `POST /inicio`, e a lista precisa ler as mesmas marcas das próximas.
  const abertura = inicio.tipo !== "carregando"

  useEffect(() => {
    if (!abertura) return
    let valendo = true
    const filtro: FiltroImoveis = {}
    if (aba === "quase_passou") filtro.quase_passou = true
    else if (aba !== "todos") filtro.estado = aba
    if (soAcompanhados) filtro.acompanhados = true
    if (soNovos) filtro.novos = true
    if (ordem !== "relevancia") filtro.ordem = ordem
    if (uf) filtro.uf = uf
    // O mapa precisa de todos os pontos; só a tabela vem em páginas.
    const pedido = noMapa
      ? api.listarImoveis(filtro).then((lista) => ({ itens: lista, total: null }))
      : api.listarPagina(filtro, pagina)
    pedido.then(
      (resultado) => {
        if (!valendo) return
        setItens(resultado.itens)
        setTotal(resultado.total)
      },
      (e: unknown) => valendo && setErro(e),
    )
    return () => {
      valendo = false
    }
  }, [api, abertura, aba, soAcompanhados, soNovos, ordem, uf, noMapa, pagina])

  /** Troca o filtro e volta ao "Carregando...": a lista da aba anterior não fica na tela. */
  function filtrar(mudar: () => void) {
    setItens(null)
    setPagina(1)
    mudar()
  }

  function irParaPagina(nova: number) {
    setItens(null)
    setPagina(nova)
  }

  if (erro) return <Erro erro={erro} />

  const comDestaques = aba === "todos" && !soAcompanhados && !soNovos && !uf && !noMapa

  return (
    <div className="space-y-8 p-6">
      {comDestaques && <Topo estado={inicio} />}
      <section aria-labelledby={idTodos} className="space-y-3">
        <h2 id={idTodos} className="text-xs font-extrabold tracking-wider uppercase">
          Todos os imóveis
        </h2>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <Tabs value={aba} onValueChange={(v) => filtrar(() => setAba(v as Aba))}>
            <TabsList className="group-data-[orientation=horizontal]/tabs:h-auto flex-wrap">
              <TabsTrigger value="todos">Todos</TabsTrigger>
              {ESTADOS_EM_ORDEM.map((e) => (
                <Fragment key={e}>
                  <TabsTrigger value={e}>{rotuloEstado(e)}</TabsTrigger>
                  {e === "cabe_no_caixa" && <TabsTrigger value="quase_passou">Quase passou</TabsTrigger>}
                </Fragment>
              ))}
            </TabsList>
          </Tabs>
          <div className="flex flex-wrap items-center gap-4">
            <Tabs
              value={noMapa ? "mapa" : "tabela"}
              onValueChange={(v) => irPara(v === "mapa" ? { tela: "lista", ver: "mapa" } : { tela: "lista" })}
            >
              <TabsList aria-label="Visão">
                <TabsTrigger value="tabela">Tabela</TabsTrigger>
                <TabsTrigger value="mapa">Mapa</TabsTrigger>
              </TabsList>
            </Tabs>
            {ufs.length > 0 && (
              <div className="flex items-center gap-2">
                <Label htmlFor="filtro-uf">Estado</Label>
                <select
                  id="filtro-uf"
                  value={uf}
                  onChange={(e) => filtrar(() => setUf(e.target.value))}
                  className="h-8 rounded-lg border border-input bg-background px-2 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
                >
                  <option value="">Todos</option>
                  {ufs.map((sigla) => (
                    <option key={sigla} value={sigla}>
                      {sigla}
                    </option>
                  ))}
                </select>
              </div>
            )}
            <div className="flex items-center gap-2">
              <Label htmlFor="ordenar-por">Ordenar por</Label>
              <select
                id="ordenar-por"
                value={ordem}
                onChange={(e) => filtrar(() => setOrdem(e.target.value as OrdemImoveis))}
                className="h-8 rounded-lg border border-input bg-background px-2 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                {ORDENS.map((o) => (
                  <option key={o.valor} value={o.valor}>
                    {o.rotulo}
                  </option>
                ))}
              </select>
            </div>
            <BotaoEmail api={api} />
            <div className="flex items-center gap-2">
              <Switch
                id="so-acompanhados"
                checked={soAcompanhados}
                onCheckedChange={(v) => filtrar(() => setSoAcompanhados(v))}
              />
              <Label htmlFor="so-acompanhados">só acompanhados</Label>
            </div>
            <div className="flex items-center gap-2">
              <Switch id="so-novos" checked={soNovos} onCheckedChange={(v) => filtrar(() => setSoNovos(v))} />
              <Label htmlFor="so-novos">só novos</Label>
            </div>
          </div>
        </div>
        {itens === null ? (
          <Carregando />
        ) : itens.length === 0 ? (
          <p className="text-muted-foreground">{mensagemVazia(aba, soNovos)}</p>
        ) : noMapa ? (
          <VisaoMapa itens={itens} abrir={abrir} />
        ) : (
          // Linhas compactas e mais apagadas: o destaque fica no topo; o vermelho continua só no risco.
          <div className="rounded-xl border bg-card px-2">
            <Table className="text-xs text-muted-foreground">
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className={CABECALHO}>Imóvel</TableHead>
                  <TableHead className={CABECALHO}>Preço</TableHead>
                  <TableHead className={CABECALHO}>Caixa necessário</TableHead>
                  <TableHead className={CABECALHO}>Sobra</TableHead>
                  <TableHead className={CABECALHO}>Desconto</TableHead>
                  <TableHead className={CABECALHO}>Localização</TableHead>
                  <TableHead className={CABECALHO}>Estado</TableHead>
                  <TableHead className={CABECALHO}>Motivo</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {itens.map((item) => (
                  <TableRow
                    key={item.numero}
                    className="cursor-pointer align-top [&>td]:py-1.5"
                    onClick={() => abrir(item.numero)}
                  >
                    <TableCell className="whitespace-normal">
                      <div className="text-sm font-medium text-foreground/80">{formatarCidade(item.cidade, item.uf)}</div>
                      <div>
                        {item.bairro} · {item.modalidade}
                        {item.fonte !== "caixa" && ` · ${item.site}`}
                      </div>
                      <LinhaDoLeilao item={item} className="text-xs text-muted-foreground" />
                      <a className="underline" href={hashDe({ tela: "imovel", numero: item.numero })}>
                        {item.numero}
                      </a>
                      {item.novo_na_lista && (
                        <span className="ml-1 mr-1 inline-block rounded-full bg-marca-suave px-2 text-[11px] font-bold text-marca-texto">
                          novo
                        </span>
                      )}
                      {item.acompanhado && <div>acompanhado</div>}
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
            {total !== null && <Paginacao pagina={pagina} total={total} irPara={irParaPagina} />}
          </div>
        )}
      </section>
    </div>
  )
}

function Paginacao({ pagina, total, irPara }: { pagina: number; total: number; irPara: (pagina: number) => void }) {
  const paginas = Math.max(1, Math.ceil(total / POR_PAGINA))
  const quantos = `${total.toLocaleString("pt-BR")} ${total === 1 ? "imóvel" : "imóveis"}`
  if (paginas === 1) return <p className="px-2 py-3 text-xs text-muted-foreground">{quantos}</p>
  return (
    <div className="flex items-center justify-between gap-4 px-2 py-3 text-xs text-muted-foreground">
      <span>
        Página {pagina} de {paginas} · {quantos}
      </span>
      <div className="flex gap-2">
        <Button size="sm" variant="outline" disabled={pagina <= 1} onClick={() => irPara(pagina - 1)}>
          Anterior
        </Button>
        <Button size="sm" variant="outline" disabled={pagina >= paginas} onClick={() => irPara(pagina + 1)}>
          Próxima
        </Button>
      </div>
    </div>
  )
}
