import { useEffect, useRef, useState } from "react"
import { ErroApi } from "../../api"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Switch } from "@/components/ui/switch"
import { Textarea } from "@/components/ui/textarea"
import type { ApiPagina, Configuracao, ErroCampo, Perfil, Regra, Simulacao } from "../api"
import { Carregando, errosDoCampo, MensagensDoCampo, mensagemDe, Secao } from "../componentes"
import { REGRAS_EM_ORDEM, rotuloRegra } from "../formato"
import { Erro } from "./Erro"

interface Props {
  api: ApiPagina
  /** Espera depois da última mudança antes de simular (decisão 3: 300 ms). */
  esperaMs?: number
}

const PERFIS: Perfil[] = ["conservador", "equilibrado", "agressivo"]

type Parte = "preferencias" | "custos" | "regras"

// Campos de texto do formulário: [chave, rótulo]. Os valores vão para a API como texto.
const CAMPOS_PREFERENCIAS = [
  ["caixa_disponivel", "Caixa disponível"],
  ["preco_minimo", "Preço mínimo"],
  ["preco_maximo", "Preço máximo"],
  ["desconto_minimo", "Desconto mínimo (%)"],
  ["percentual_financiado", "Percentual financiado"],
] as const
const CAMPOS_CUSTOS = [
  ["itbi_percentual_padrao", "ITBI padrão (%)"],
  ["registro_percentual", "Registro (%)"],
  ["comissao_leiloeiro_percentual", "Comissão do leiloeiro (%)"],
  ["manutencao_mensal", "Manutenção mensal"],
] as const
const CAMPOS_REGRAS = [
  ["folga_caixa_percentual", "Folga no caixa (%)"],
  ["area_minima_m2", "Área mínima (m²)"],
] as const

/** Todos os caminhos que têm lugar no formulário; erro de outro caminho aparece junto do "Salvar". */
const CAMINHOS = [
  ...CAMPOS_PREFERENCIAS.map(([c]) => `preferencias.${c}`),
  "preferencias.cidades",
  "preferencias.financiar",
  ...CAMPOS_CUSTOS.map(([c]) => `custos.${c}`),
  "custos.itbi_por_cidade",
  ...CAMPOS_REGRAS.map(([c]) => `regras.${c}`),
  "regras.ligadas",
  "regras.perfil",
]

function cidadesEmTexto(cidades: string[]): string {
  return cidades.join(", ")
}

function textoEmCidades(texto: string): string[] {
  return texto
    .split(",")
    .map((c) => c.trim())
    .filter(Boolean)
}

function itbiEmTexto(itbi: Record<string, string>): string {
  return Object.entries(itbi)
    .map(([cidade, p]) => `${cidade} = ${p}`)
    .join("\n")
}

/** Uma linha "CIDADE = percentual" por cidade; linha sem "=" vai vazia e o servidor aponta o erro. */
function textoEmItbi(texto: string): Record<string, string> {
  const itbi: Record<string, string> = {}
  for (const linha of texto.split("\n")) {
    if (!linha.trim()) continue
    const i = linha.lastIndexOf("=")
    const cidade = (i < 0 ? linha : linha.slice(0, i)).trim()
    itbi[cidade] = i < 0 ? "" : linha.slice(i + 1).trim()
  }
  return itbi
}

export function Configuracoes({ api, esperaMs = 300 }: Props) {
  const [form, setForm] = useState<Configuracao | null>(null)
  const [cidades, setCidades] = useState("")
  const [itbi, setItbi] = useState("")
  const [erroCarga, setErroCarga] = useState<unknown>(null)
  const [simulacao, setSimulacao] = useState<Simulacao | null>(null)
  const [falhaSimulacao, setFalhaSimulacao] = useState("")
  const [errosSimulacao, setErrosSimulacao] = useState<ErroCampo[]>([])
  const [errosSalvar, setErrosSalvar] = useState<ErroCampo[]>([])
  const [aviso, setAviso] = useState("")
  const rodada = useRef(0)

  function carregar(c: Configuracao) {
    setForm(c)
    setCidades(cidadesEmTexto(c.preferencias.cidades))
    setItbi(itbiEmTexto(c.custos.itbi_por_cidade))
  }

  useEffect(() => {
    api.lerConfiguracao().then(carregar, setErroCarga)
  }, [api])

  const montada: Configuracao | null =
    form === null
      ? null
      : {
          ...form,
          preferencias: { ...form.preferencias, cidades: textoEmCidades(cidades) },
          custos: { ...form.custos, itbi_por_cidade: textoEmItbi(itbi) },
        }
  const chave = JSON.stringify(montada)

  // Contador ao vivo: simula a configuração da tela depois de `esperaMs` sem mudança; não grava nada.
  useEffect(() => {
    if (montada === null) return
    const minha = ++rodada.current
    const espera = setTimeout(() => {
      api.simular(montada).then(
        (s) => {
          if (minha !== rodada.current) return
          setSimulacao(s)
          setErrosSimulacao([])
          setFalhaSimulacao("")
        },
        (e: unknown) => {
          if (minha !== rodada.current) return
          setSimulacao(null)
          const campos = e instanceof ErroApi ? e.campos : []
          setErrosSimulacao(campos)
          setFalhaSimulacao(campos.length ? "" : mensagemDe(e))
        },
      )
    }, esperaMs)
    return () => clearTimeout(espera)
    // `chave` resume `montada`: simula de novo só quando o conteúdo muda.
  }, [api, chave, esperaMs])

  if (erroCarga) return <Erro erro={erroCarga} />
  if (form === null || montada === null) return <Carregando />

  const erros = [...errosSalvar, ...errosSimulacao]
  const geral = erros.filter((e) => !CAMINHOS.some((c) => errosDoCampo([e], c).length > 0))

  function mudar<S extends Parte>(secao: S, chave: keyof Configuracao[S], valor: unknown) {
    setErrosSalvar([])
    setAviso("")
    setForm((f) => (f === null ? f : { ...f, [secao]: { ...f[secao], [chave]: valor } }))
  }

  function ligar(regra: Regra, ligada: boolean) {
    if (form === null) return
    const outras = form.regras.ligadas.filter((r) => r !== regra)
    mudar("regras", "ligadas", ligada ? [...outras, regra] : outras)
  }

  async function salvar() {
    if (montada === null) return
    try {
      carregar(await api.salvarConfiguracao(montada))
      setErrosSalvar([])
      setAviso("Salvo.")
    } catch (e) {
      const campos = e instanceof ErroApi ? e.campos : []
      setErrosSalvar(campos)
      setAviso(campos.length ? "" : mensagemDe(e))
    }
  }

  async function aplicarPerfil(perfil: Perfil) {
    try {
      const nova = await api.aplicarPerfil(perfil)
      // O servidor grava só o perfil; o resto do formulário continua como está na tela.
      setForm((f) => (f === null ? f : { ...f, regras: nova.regras }))
      setAviso(`Perfil ${perfil} aplicado e salvo.`)
    } catch (e) {
      setAviso(mensagemDe(e))
    }
  }

  function campoTexto(secao: Parte, chave: string, rotulo: string, valor: string) {
    const caminho = `${secao}.${chave}`
    const id = caminho.replace(".", "-")
    const doCampo = errosDoCampo(erros, caminho)
    return (
      <div key={caminho} className="space-y-1">
        <Label htmlFor={id}>{rotulo}</Label>
        <Input
          id={id}
          inputMode="decimal"
          value={valor}
          aria-invalid={doCampo.length > 0 || undefined}
          aria-describedby={doCampo.length ? `${id}-erro` : undefined}
          onChange={(e) => mudar(secao, chave as never, e.target.value)}
        />
        <MensagensDoCampo id={`${id}-erro`} erros={doCampo} />
      </div>
    )
  }

  const errosCidades = errosDoCampo(erros, "preferencias.cidades")
  const errosItbi = errosDoCampo(erros, "custos.itbi_por_cidade")
  const errosLigadas = errosDoCampo(erros, "regras.ligadas")

  return (
    <div className="max-w-3xl space-y-4 p-6">
      <div className="sticky top-0 z-10 flex flex-wrap items-center gap-4 border-b bg-background py-3">
        <p className="font-medium">
          {simulacao
            ? `${simulacao.passam} de ${simulacao.total} imóveis passam`
            : falhaSimulacao
              ? `não deu para simular: ${falhaSimulacao}`
              : errosSimulacao.length
                ? "corrija os campos marcados para ver quantos passam"
                : "simulando..."}
        </p>
        <Button onClick={() => void salvar()}>Salvar</Button>
        {aviso && <p className="text-sm">{aviso}</p>}
        {geral.length > 0 && (
          <ul className="text-sm text-destructive">
            {geral.map((e) => (
              <li key={`${e.campo}-${e.mensagem}`}>
                {e.campo}: {e.mensagem}
              </li>
            ))}
          </ul>
        )}
      </div>
      <p className="text-sm text-muted-foreground">
        O contador simula com o que está na tela e não grava nada; só o botão "Salvar" grava. Use ponto para os centavos
        (ex.: 2.5).
      </p>

      <Secao titulo="Preferências">
        <div className="grid gap-4 sm:grid-cols-2">
          {CAMPOS_PREFERENCIAS.map(([c, rotulo]) => campoTexto("preferencias", c, rotulo, form.preferencias[c]))}
          <div className="space-y-1 sm:col-span-2">
            <Label htmlFor="preferencias-cidades">Cidades</Label>
            <Input
              id="preferencias-cidades"
              value={cidades}
              aria-describedby={errosCidades.length ? "preferencias-cidades-erro" : undefined}
              onChange={(e) => {
                setErrosSalvar([])
                setCidades(e.target.value)
              }}
            />
            <p className="text-xs text-muted-foreground">separadas por vírgula</p>
            <MensagensDoCampo id="preferencias-cidades-erro" erros={errosCidades} />
          </div>
          <div className="flex items-center gap-2">
            <Switch
              id="preferencias-financiar"
              checked={form.preferencias.financiar}
              onCheckedChange={(v) => mudar("preferencias", "financiar", v)}
            />
            <Label htmlFor="preferencias-financiar">Financiar</Label>
          </div>
        </div>
      </Secao>

      <Secao titulo="Custos">
        <div className="grid gap-4 sm:grid-cols-2">
          {CAMPOS_CUSTOS.map(([c, rotulo]) => campoTexto("custos", c, rotulo, form.custos[c]))}
          <div className="space-y-1 sm:col-span-2">
            <Label htmlFor="custos-itbi">ITBI por cidade</Label>
            <Textarea
              id="custos-itbi"
              value={itbi}
              aria-describedby={errosItbi.length ? "custos-itbi-erro" : undefined}
              onChange={(e) => {
                setErrosSalvar([])
                setItbi(e.target.value)
              }}
            />
            <p className="text-xs text-muted-foreground">uma cidade por linha, no formato CIDADE = percentual</p>
            <MensagensDoCampo id="custos-itbi-erro" erros={errosItbi} />
          </div>
        </div>
      </Secao>

      <Secao titulo="Perfil e regras">
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            {PERFIS.map((p) => (
              <Button key={p} variant={form.regras.perfil === p ? "default" : "outline"} onClick={() => void aplicarPerfil(p)}>
                {p}
              </Button>
            ))}
            {form.regras.alterado && <span className="text-sm text-muted-foreground">(perfil alterado por você)</span>}
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            {REGRAS_EM_ORDEM.map((r) => (
              <div key={r} className="flex items-center gap-2">
                <Switch id={`regra-${r}`} checked={form.regras.ligadas.includes(r)} onCheckedChange={(v) => ligar(r, v)} />
                <Label htmlFor={`regra-${r}`}>{rotuloRegra(r)}</Label>
              </div>
            ))}
          </div>
          <MensagensDoCampo id="regras-ligadas-erro" erros={errosLigadas} />
          <div className="grid gap-4 sm:grid-cols-2">
            {CAMPOS_REGRAS.map(([c, rotulo]) => campoTexto("regras", c, rotulo, form.regras[c]))}
          </div>
        </div>
      </Secao>
    </div>
  )
}
