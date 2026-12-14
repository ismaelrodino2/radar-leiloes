import { useEffect, useRef, useState, type FormEvent } from "react"
import { ErroApi } from "../../api"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Textarea } from "@/components/ui/textarea"
import { BotaoEmail } from "../BotaoEmail"
import type { ApiPagina, DetalheImovel, Edital, ErroCampo, LugarEvitado, Ocupacao } from "../api"
import {
  type AcaoDoToast,
  Carregando,
  Desconto,
  errosDoCampo,
  ErrosGerais,
  errosSemCampo,
  LinkExterno,
  MensagensDoCampo,
  mensagemDe,
  Preco,
  Secao,
  SeloEstado,
  Sobra,
  Toast,
} from "../componentes"
import {
  avisoDaFonte,
  formatarCidade,
  formatarData,
  formatarDia,
  formatarPercentual,
  formatarReais,
  linkSeguro,
  NAO_ENCONTRADO_NO_EDITAL,
  origemDoAchado,
  rotuloMotivo,
  rotuloRegra,
  rotuloResultado,
} from "../formato"
import { dinheiroParaEditar, lerDinheiro } from "../dinheiro"
import { hashDe } from "../rotas"
import { Erro } from "./Erro"
import { Localizacao } from "./Localizacao"

interface Props {
  numero: string
  api: ApiPagina
  /** Data de hoje no formato ISO; os testes fixam. */
  hoje?: string
  /** Quanto tempo o toast do "nunca mais" fica na tela. */
  duracaoToastMs?: number
}

interface AvisoToast {
  texto: string
  acao?: AcaoDoToast
  /** Muda a cada aviso, para o toast recomeçar a contagem. */
  chave: number
}

function nomeDoLugar(lugar: LugarEvitado): string {
  const cidade = formatarCidade(lugar.cidade, lugar.uf)
  return lugar.bairro === null ? `Cidade ${cidade} inteira` : `Bairro ${lugar.bairro} de ${cidade}`
}

const STATUS_MATRICULA: Record<string, string> = {
  baixado: "baixada e guardada",
  indisponivel: "indisponível no site da Caixa",
  erro: "erro ao baixar",
}

function hojeLocal(): string {
  const d = new Date()
  const dois = (n: number) => String(n).padStart(2, "0")
  return `${d.getFullYear()}-${dois(d.getMonth() + 1)}-${dois(d.getDate())}`
}

function errosDe(e: unknown): ErroCampo[] {
  return e instanceof ErroApi ? e.campos : []
}

function DadoDoEdital({ rotulo, valor }: { rotulo: string; valor: string | null }) {
  return (
    <div className="flex gap-2">
      <dt className="text-muted-foreground">{rotulo}:</dt>
      <dd>{valor ?? NAO_ENCONTRADO_NO_EDITAL}</dd>
    </div>
  )
}

function DadosDoEdital({ edital }: { edital: Edital | null }) {
  if (edital === null) return <p className="text-sm text-muted-foreground">Nenhum edital lido para este imóvel.</p>
  const data = (iso: string | null) => (iso === null ? null : formatarData(iso))
  return (
    <dl className="space-y-1 text-sm">
      <DadoDoEdital rotulo="Edital" valor={edital.codigo} />
      <DadoDoEdital rotulo="1º leilão" valor={data(edital.data_1o_leilao)} />
      <DadoDoEdital rotulo="2º leilão" valor={data(edital.data_2o_leilao)} />
      <div className="flex gap-2">
        <dt className="text-muted-foreground">Site do leilão:</dt>
        <dd>
          {edital.site === null ? NAO_ENCONTRADO_NO_EDITAL : <LinkExterno href={edital.site}>{edital.site}</LinkExterno>}
        </dd>
      </div>
      <DadoDoEdital rotulo="Leiloeiro" valor={edital.leiloeiro} />
      {edital.url_caixa !== null && (
        <div>
          <LinkExterno href={edital.url_caixa}>edital (PDF da Caixa)</LinkExterno>
        </div>
      )}
    </dl>
  )
}

function ValorDeMercado({ d, aoGravar }: { d: DetalheImovel; aoGravar: (valor: string | null) => Promise<ErroCampo[]> }) {
  const [valor, setValor] = useState(d.valor_mercado === null ? "" : dinheiroParaEditar(d.valor_mercado))
  const [erros, setErros] = useState<ErroCampo[]>([])

  async function gravar(v: string | null) {
    if (v === null) {
      setErros(await aoGravar(null))
      setValor("")
      return
    }
    // Só o jeito brasileiro ("250.000,00"); o que não lê nem vai para a API.
    const leitura = lerDinheiro(v)
    if (!leitura.ok) {
      setErros([{ campo: "valor", mensagem: leitura.erro }])
      return
    }
    setErros(await aoGravar(leitura.valor))
  }

  const doCampo = errosDoCampo(erros, "valor")
  const lido = lerDinheiro(valor)
  return (
    <div className="space-y-2">
      {d.valor_mercado !== null && (
        <p className="text-sm">valor de mercado anotado por você: {formatarReais(d.valor_mercado)}</p>
      )}
      <Label htmlFor="valor-mercado">Valor de mercado</Label>
      <div className="flex gap-2">
        <Input
          id="valor-mercado"
          inputMode="decimal"
          className="max-w-48"
          value={valor}
          onChange={(e) => setValor(e.target.value)}
          aria-invalid={doCampo.length > 0 || undefined}
          aria-describedby={doCampo.length ? "valor-mercado-erro" : undefined}
        />
        {lido.ok && <span className="self-center text-sm text-muted-foreground">{formatarReais(lido.valor)}</span>}
        <Button variant="outline" onClick={() => void gravar(valor)}>
          salvar valor
        </Button>
        {d.valor_mercado !== null && (
          <Button variant="ghost" onClick={() => void gravar(null)}>
            apagar valor
          </Button>
        )}
      </div>
      <p className="text-xs text-muted-foreground">em reais, com vírgula nos centavos (ex.: 250.000,00)</p>
      <MensagensDoCampo id="valor-mercado-erro" erros={doCampo} />
      <ErrosGerais erros={errosSemCampo(erros, ["valor"])} />
    </div>
  )
}

function NovaAnotacao({
  hoje,
  aoAnotar,
}: {
  hoje: string
  aoAnotar: (data: string, texto: string, ocupacao: Ocupacao | null) => Promise<ErroCampo[] | null>
}) {
  const [data, setData] = useState(hoje)
  const [texto, setTexto] = useState("")
  const [ocupacao, setOcupacao] = useState<"" | Ocupacao>("")
  const [erros, setErros] = useState<ErroCampo[]>([])

  async function enviar(e: FormEvent) {
    e.preventDefault()
    const falhas = await aoAnotar(data, texto, ocupacao === "" ? null : ocupacao)
    if (falhas === null) {
      setTexto("")
      setOcupacao("")
      setErros([])
    } else {
      setErros(falhas)
    }
  }

  const campo = (nome: string) => errosDoCampo(erros, nome)
  const descrito = (nome: string) => (campo(nome).length ? `anotacao-${nome}-erro` : undefined)
  return (
    <form className="space-y-3" onSubmit={(e) => void enviar(e)}>
      <div className="flex flex-wrap gap-4">
        <div className="space-y-1">
          <Label htmlFor="anotacao-data">Data</Label>
          <Input
            id="anotacao-data"
            type="date"
            max={hoje}
            value={data}
            onChange={(e) => setData(e.target.value)}
            aria-describedby={descrito("data")}
          />
          <MensagensDoCampo id="anotacao-data-erro" erros={campo("data")} />
        </div>
        <div className="space-y-1">
          <Label htmlFor="anotacao-ocupacao">Ocupação</Label>
          <select
            id="anotacao-ocupacao"
            className="h-9 rounded-md border bg-transparent px-3 text-sm"
            value={ocupacao}
            onChange={(e) => setOcupacao(e.target.value as "" | Ocupacao)}
            aria-describedby={descrito("ocupacao")}
          >
            <option value="">sem marcar</option>
            <option value="ocupado">está ocupado</option>
            <option value="desocupado">está desocupado</option>
          </select>
          <MensagensDoCampo id="anotacao-ocupacao-erro" erros={campo("ocupacao")} />
        </div>
      </div>
      <div className="space-y-1">
        <Label htmlFor="anotacao-texto">Anotação</Label>
        <Textarea
          id="anotacao-texto"
          maxLength={2000}
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          aria-describedby={descrito("texto")}
        />
        <MensagensDoCampo id="anotacao-texto-erro" erros={campo("texto")} />
      </div>
      <ErrosGerais erros={errosSemCampo(erros, ["data", "texto", "ocupacao"])} />
      <Button type="submit">Anotar</Button>
    </form>
  )
}

export function Detalhe({ numero, api, hoje = hojeLocal(), duracaoToastMs = 8000 }: Props) {
  const [d, setD] = useState<DetalheImovel | null>(null)
  const [erro, setErro] = useState<unknown>(null)
  const [aviso, setAviso] = useState("")
  const [toast, setToast] = useState<AvisoToast | null>(null)
  // Um "nunca mais" ou "desfazer" por vez: o clique duplo não grava duas vezes nem troca o toast.
  const gravandoLugar = useRef(false)
  const [lugarOcupado, setLugarOcupado] = useState(false)

  function mostrar(texto: string, acao?: AcaoDoToast) {
    setToast((t) => ({ texto, acao, chave: (t?.chave ?? 0) + 1 }))
  }

  useEffect(() => {
    let valendo = true
    api.detalhar(numero).then(
      (detalhe) => valendo && setD(detalhe),
      (e: unknown) => valendo && setErro(e),
    )
    return () => {
      valendo = false
    }
  }, [api, numero])

  /** Roda uma escrita que devolve o detalhe novo; devolve os erros de campo, ou null se deu certo. */
  async function escrever(acao: () => Promise<DetalheImovel>, sucesso = ""): Promise<ErroCampo[] | null> {
    try {
      setD(await acao())
      setAviso(sucesso)
      return null
    } catch (e) {
      const campos = errosDe(e)
      setAviso(campos.length ? "" : mensagemDe(e))
      return campos
    }
  }

  if (erro) return <Erro erro={erro} />
  if (d === null) return <Carregando />

  const fotos = d.fotos.map(linkSeguro).filter((f): f is string => f !== null)
  const vermelhas = new Set(d.red_flags.map((r) => r.regra))

  /** Roda uma escrita da lista "nunca mais", uma por vez. */
  async function umaPorVez(escrita: () => Promise<void>) {
    if (gravandoLugar.current) return
    gravandoLugar.current = true
    setLugarOcupado(true)
    try {
      await escrita()
    } finally {
      gravandoLugar.current = false
      setLugarOcupado(false)
    }
  }

  /** Lê o detalhe de novo (o estado muda na hora); a falha não esconde o que já foi gravado. */
  async function reler() {
    try {
      setD(await api.detalhar(numero))
    } catch (e) {
      setAviso(mensagemDe(e))
    }
  }

  /** "nunca mais": grava, avisa no toast e lê o detalhe de novo. */
  function evitar(uf: string, cidade: string, bairro: string | null) {
    return umaPorVez(async () => {
      let lugar: LugarEvitado
      try {
        lugar = await api.evitarLugar(uf, cidade, bairro)
      } catch (e) {
        mostrar(mensagemDe(e))
        return
      }
      if (lugar.novo) {
        mostrar(`${nomeDoLugar(lugar)} na lista "nunca mais".`, {
          rotulo: "desfazer",
          aoClicar: () => void desfazer(lugar.id),
        })
      } else {
        // O DELETE apagaria uma marcação antiga: sem "desfazer".
        mostrar(`${nomeDoLugar(lugar)} já estava na lista desde ${formatarDia(lugar.criado_em)}.`)
      }
      await reler()
    })
  }

  function desfazer(id: number) {
    return umaPorVez(async () => {
      try {
        await api.removerLugarEvitado(id)
      } catch (e) {
        mostrar(mensagemDe(e))
        return
      }
      mostrar("Desfeito.")
      await reler()
    })
  }

  async function abrirMatricula() {
    try {
      await api.abrirMatricula(numero)
    } catch (e) {
      setAviso(mensagemDe(e))
    }
  }

  return (
    <div className="space-y-4 p-6">
      <a className="text-sm underline" href={hashDe({ tela: "lista" })}>
        ← voltar para a lista
      </a>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-xl font-semibold">
            {formatarCidade(d.cidade, d.uf)} · {d.bairro}
          </h1>
          <p className="text-sm text-muted-foreground">
            {d.modalidade} · imóvel {d.numero}
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <SeloEstado estado={d.estado} />
            {d.verificacao_antiga && <span className="text-xs text-muted-foreground">verificação antiga</span>}
            {d.dados_mudaram && (
              <span className="text-xs text-muted-foreground">os dados mudaram desde a verificação</span>
            )}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <BotaoEmail api={api} />
          <Button variant="outline" onClick={() => void escrever(() => api.acompanhar(numero, !d.acompanhado))}>
            {d.acompanhado ? "deixar de acompanhar" : "acompanhar"}
          </Button>
          {d.pode_verificar && (
            <Button
              variant="outline"
              onClick={() =>
                void escrever(
                  () => api.reverificar(numero),
                  "Pedido registrado: a extensão visita o imóvel de novo na próxima rodada.",
                )
              }
            >
              verificar de novo
            </Button>
          )}
        </div>
      </div>
      {aviso && <p className="text-sm">{aviso}</p>}
      {d.red_flags.length > 0 && (
        <ul className="space-y-1">
          {d.red_flags.map((r) => (
            <li key={r.regra} className="text-sm text-destructive">
              <span className="font-medium text-destructive">red flag: {rotuloRegra(r.regra)}</span>{" "}
              <span className="text-xs">{origemDoAchado(r.fonte, r.nota)}</span>
              {avisoDaFonte(r.fonte) && <span className="text-xs"> · {avisoDaFonte(r.fonte)}</span>}
            </li>
          ))}
        </ul>
      )}
      {d.alertas.length > 0 && (
        <ul className="space-y-1">
          {d.alertas.map((a) => (
            <li key={a} className="text-sm font-medium text-destructive">
              alerta: {rotuloMotivo(a)}
            </li>
          ))}
        </ul>
      )}
      {d.informativos.length > 0 && (
        <ul className="list-disc pl-5 text-sm text-muted-foreground">
          {d.informativos.map((i) => (
            <li key={i}>{i}</li>
          ))}
        </ul>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        {d.motivos_de_interesse.length > 0 && (
          <Secao titulo="Por que interessa">
            <ul className="list-disc pl-5 text-sm">
              {d.motivos_de_interesse.map((m) => (
                <li key={m}>{m}</li>
              ))}
            </ul>
          </Secao>
        )}
        <Localizacao
          localizacao={d.localizacao}
          bairro={d.bairro}
          ocupado={lugarOcupado}
          aoEvitar={(b) => void evitar(d.uf, d.cidade, b)}
        />
        {d.motivos.length > 0 && (
          <Secao titulo="Por que não passou no funil">
            <ul className="list-disc pl-5 text-sm">
              {d.motivos.map((m) => (
                <li key={m}>{rotuloMotivo(m)}</li>
              ))}
            </ul>
          </Secao>
        )}

        <Secao titulo="Preço e desconto">
          <div className="space-y-4">
            <div className="flex gap-8">
              <Preco preco={d.preco} rotulo={d.rotulo_preco} />
              <Desconto desconto={d.desconto} descontoReal={d.desconto_real} />
            </div>
            <ValorDeMercado
              key={d.valor_mercado ?? ""}
              d={d}
              aoGravar={async (v) => (await escrever(() => api.gravarValorMercado(numero, v))) ?? []}
            />
          </div>
        </Secao>

        <Secao titulo="Caixa necessário">
          <Table>
            <TableBody>
              {d.caixa.map((p) => (
                <TableRow key={p.parcela}>
                  <TableCell>{p.parcela}</TableCell>
                  <TableCell>{formatarReais(p.valor)}</TableCell>
                  <TableCell>
                    <Badge variant="secondary">{p.origem}</Badge>
                  </TableCell>
                </TableRow>
              ))}
              <TableRow className="font-medium">
                <TableCell>Total</TableCell>
                <TableCell>{formatarReais(d.caixa_necessario)}</TableCell>
                <TableCell />
              </TableRow>
              <TableRow>
                <TableCell>Sobra</TableCell>
                <TableCell>
                  <Sobra sobra={d.sobra} soPelaFolga={d.so_pela_folga} />
                </TableCell>
                <TableCell />
              </TableRow>
            </TableBody>
          </Table>
        </Secao>

        <Secao titulo="Regras">
          {d.achados_por_fonte.length === 0 ? (
            <p className="text-sm text-muted-foreground">Nenhuma regra conferida ainda.</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Regra</TableHead>
                  <TableHead>Resultado</TableHead>
                  <TableHead>Fonte</TableHead>
                  <TableHead>Nota</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {d.achados_por_fonte.map((a, i) => {
                  const aviso = avisoDaFonte(a.fonte)
                  return (
                    <TableRow key={`${a.regra}-${a.fonte}-${i}`}>
                      <TableCell>
                        <div>{rotuloRegra(a.regra)}</div>
                        {vermelhas.has(a.regra) && a.resultado === "achou" && (
                          <div className="text-xs font-medium text-destructive">red flag</div>
                        )}
                        {!a.ligada && <div className="text-xs text-muted-foreground">regra desligada</div>}
                      </TableCell>
                      <TableCell>{rotuloResultado(a.resultado)}</TableCell>
                      <TableCell>
                        <div>{a.fonte}</div>
                        {aviso && <div className="text-xs text-muted-foreground">{aviso}</div>}
                      </TableCell>
                      {/* O lembrete já está na fonte: a nota igual a ele não se repete. */}
                      <TableCell className="whitespace-normal">{a.nota === aviso ? "" : (a.nota ?? "")}</TableCell>
                    </TableRow>
                  )
                })}
              </TableBody>
            </Table>
          )}
        </Secao>

        <Secao titulo="O que continua com você">
          <ul className="list-disc pl-5 text-sm">
            {d.pendencias.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </Secao>

        <Secao titulo="Leilão e documentos">
          <div className="space-y-4">
            <DadosDoEdital edital={d.edital} />
            <ul className="space-y-1 text-sm">
              <li>
                <LinkExterno href={d.link}>página da Caixa</LinkExterno>
              </li>
              <li>
                <LinkExterno href={d.matricula.url_caixa}>matrícula no site da Caixa</LinkExterno>
                <span className="text-muted-foreground">
                  {" "}
                  ({d.matricula.status === null ? "ainda não baixada" : (STATUS_MATRICULA[d.matricula.status] ?? d.matricula.status)})
                </span>
              </li>
            </ul>
            {d.matricula.analisada_por !== null && (
              <p className="text-sm text-muted-foreground">
                leitura por IA: {d.matricula.analisada_por} ·{" "}
                {d.matricula.data_certidao === null
                  ? "data da certidão não encontrada no texto — confira no PDF"
                  : `certidão de ${formatarData(d.matricula.data_certidao)} — confira no PDF`}
              </p>
            )}
            {d.matricula.analisada_por !== null && d.matricula.confianca_baixa && (
              <p className="text-sm text-destructive">
                confiança baixa: confira no PDF
                {d.matricula.motivos_confianca.length > 0 &&
                  ` (${d.matricula.motivos_confianca.join("; ")})`}
              </p>
            )}
            {d.matricula.disponivel_local && (
              <Button variant="outline" onClick={() => void abrirMatricula()}>
                abrir a matrícula guardada
              </Button>
            )}
          </div>
        </Secao>

        <Secao titulo="Histórico de preço">
          {d.historico.length === 0 ? (
            <p className="text-sm text-muted-foreground">Sem histórico.</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Quando</TableHead>
                  <TableHead>Evento</TableHead>
                  <TableHead>Preço</TableHead>
                  <TableHead>Desconto</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {d.historico.map((h) => (
                  <TableRow key={`${h.registrado_em}-${h.evento}`}>
                    <TableCell>{formatarData(h.registrado_em)}</TableCell>
                    <TableCell>{h.evento}</TableCell>
                    <TableCell>{formatarReais(h.preco)}</TableCell>
                    <TableCell>{formatarPercentual(h.desconto)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </Secao>
      </div>

      {fotos.length > 0 && (
        <Secao titulo="Fotos">
          <div className="flex flex-wrap gap-2">
            {fotos.map((f, i) => (
              <img key={f} src={f} alt={`foto ${i + 1} do imóvel`} className="h-40 rounded-md object-cover" />
            ))}
          </div>
        </Secao>
      )}

      <Secao titulo="Anotações">
        <div className="space-y-4">
          {d.anotacoes.length === 0 ? (
            <p className="text-sm text-muted-foreground">Nenhuma anotação.</p>
          ) : (
            <ul className="space-y-2">
              {d.anotacoes.map((a) => (
                <li key={a.id} className="text-sm">
                  <span className="text-muted-foreground">{formatarData(a.data)}</span>{" "}
                  {a.ocupacao && <Badge variant="outline">{a.ocupacao}</Badge>} <span>{a.texto}</span>
                </li>
              ))}
            </ul>
          )}
          <NovaAnotacao
            hoje={hoje}
            aoAnotar={(data, texto, ocupacao) => escrever(() => api.anotar(numero, { data, texto, ocupacao }))}
          />
        </div>
      </Secao>
      {toast && (
        <Toast
          key={toast.chave}
          texto={toast.texto}
          acao={toast.acao}
          duracaoMs={duracaoToastMs}
          aoFechar={() => setToast(null)}
        />
      )}
    </div>
  )
}
