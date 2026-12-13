import { useEffect, useRef, useState } from "react"
import { ErroApi } from "../../api"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Switch } from "@/components/ui/switch"
import { Textarea } from "@/components/ui/textarea"
import type { ApiPagina, Configuracao, ErroCampo, Perfil, Regra, Simulacao } from "../api"
import { Carregando, errosDoCampo, ErrosGerais, errosSemCampo, MensagensDoCampo, mensagemDe, Secao } from "../componentes"
import { dinheiroParaEditar, lerDinheiro } from "../dinheiro"
import { formatarReais, REGRAS_EM_ORDEM, rotuloRegra } from "../formato"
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

/** Campos em reais: na tela vão do jeito brasileiro ("30.000,00"); para a API, o valor canônico. */
const CAMPOS_DINHEIRO = new Set<string>([
  "preferencias.caixa_disponivel",
  "preferencias.preco_minimo",
  "preferencias.preco_maximo",
  "custos.manutencao_mensal",
])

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

/** A configuração da API com os campos em reais no formato da tela. */
function paraEditar(c: Configuracao): Configuracao {
  const p = c.preferencias
  return {
    ...c,
    preferencias: {
      ...p,
      caixa_disponivel: dinheiroParaEditar(p.caixa_disponivel),
      preco_minimo: dinheiroParaEditar(p.preco_minimo),
      preco_maximo: dinheiroParaEditar(p.preco_maximo),
    },
    custos: { ...c.custos, manutencao_mensal: dinheiroParaEditar(c.custos.manutencao_mensal) },
  }
}

/** O formulário com os campos em reais lidos de volta; um campo que não lê vira erro de campo. */
function paraApi(c: Configuracao): { config: Configuracao; erros: ErroCampo[] } {
  const erros: ErroCampo[] = []
  function ler(campo: string, texto: string): string {
    const leitura = lerDinheiro(texto)
    if (leitura.ok) return leitura.valor
    erros.push({ campo, mensagem: leitura.erro })
    return texto
  }
  const p = c.preferencias
  const config = {
    ...c,
    preferencias: {
      ...p,
      caixa_disponivel: ler("preferencias.caixa_disponivel", p.caixa_disponivel),
      preco_minimo: ler("preferencias.preco_minimo", p.preco_minimo),
      preco_maximo: ler("preferencias.preco_maximo", p.preco_maximo),
    },
    custos: { ...c.custos, manutencao_mensal: ler("custos.manutencao_mensal", c.custos.manutencao_mensal) },
  }
  return { config, erros }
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
    setForm(paraEditar(c))
    setCidades(cidadesEmTexto(c.preferencias.cidades))
    setItbi(itbiEmTexto(c.custos.itbi_por_cidade))
  }

  useEffect(() => {
    api.lerConfiguracao().then(carregar, setErroCarga)
  }, [api])

  const leitura =
    form === null
      ? null
      : paraApi({
          ...form,
          preferencias: { ...form.preferencias, cidades: textoEmCidades(cidades) },
          custos: { ...form.custos, itbi_por_cidade: textoEmItbi(itbi) },
        })
  const errosLocais = leitura?.erros ?? []
  // O que vai para a API; `null` enquanto algum campo em reais não lê (nem simula nem salva).
  const montada: Configuracao | null = leitura === null || errosLocais.length ? null : leitura.config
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
  if (form === null) return <Carregando />

  // Erro da página vale sobre o do servidor no mesmo campo (o do servidor é de um conteúdo antigo).
  const locais = new Set(errosLocais.map((e) => e.campo))
  // Depois de "Salvar", valem os erros dele; senão, os da simulação (os dois juntos repetiriam).
  const doServidor = (errosSalvar.length ? errosSalvar : errosSimulacao).filter((e) => !locais.has(e.campo))
  const erros = [...errosLocais, ...doServidor]
  const geral = errosSemCampo(erros, CAMINHOS)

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
    if (montada === null) {
      setAviso("Corrija os campos marcados antes de salvar.")
      return
    }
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
    const dinheiro = CAMPOS_DINHEIRO.has(caminho)
    const lido = dinheiro ? lerDinheiro(valor) : null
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
        {lido?.ok && <p className="text-xs text-muted-foreground">{formatarReais(lido.valor)}</p>}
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
          {errosLocais.length
            ? "corrija os campos marcados para ver quantos passam"
            : simulacao
              ? `${simulacao.passam} de ${simulacao.total} imóveis passam`
              : falhaSimulacao
                ? `não deu para simular: ${falhaSimulacao}`
                : errosSimulacao.length
                  ? "corrija os campos marcados para ver quantos passam"
                  : "simulando..."}
        </p>
        <Button onClick={() => void salvar()}>Salvar</Button>
        {aviso && <p className="text-sm">{aviso}</p>}
        <ErrosGerais erros={geral} />
      </div>
      <p className="text-sm text-muted-foreground">
        O contador simula com o que está na tela e não grava nada; só o botão "Salvar" grava. Valores em reais do jeito
        brasileiro, com vírgula nos centavos (ex.: 30.000,00). Percentuais e área com ponto na parte decimal (ex.: 2.5
        para 2,5%).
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
          <p className="text-xs text-muted-foreground">
            Aplicar um perfil grava na hora e troca regras, folga e área: o que você mudou nelas e não salvou se perde.
          </p>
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
