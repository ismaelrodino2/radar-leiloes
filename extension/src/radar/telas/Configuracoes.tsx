import { useEffect, useRef, useState } from "react"
import { ErroApi } from "../../api"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Switch } from "@/components/ui/switch"
import type { ApiPagina, Configuracao, ErroCampo, ItbiMunicipio, Municipio, Perfil, Regra, Simulacao } from "../api"
import { Carregando, errosDoCampo, ErrosGerais, errosSemCampo, MensagensDoCampo, mensagemDe, Secao } from "../componentes"
import { dinheiroParaEditar, lerDinheiro } from "../dinheiro"
import { formatarCidade, formatarPontos, formatarReais, REGRAS_EM_ORDEM, rotuloRegra } from "../formato"
import { EscolhaDeCidades } from "./EscolhaDeCidades"
import { Erro } from "./Erro"
import { LugaresEvitados } from "./LugaresEvitados"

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
  "preferencias.estados",
  "preferencias.financiar",
  ...CAMPOS_CUSTOS.map(([c]) => `custos.${c}`),
  "custos.itbi_por_municipio",
  ...CAMPOS_REGRAS.map(([c]) => `regras.${c}`),
  "regras.ligadas",
  "regras.perfil",
  "localizacao",
]

/** Erros da nota que não são de uma faixa só (ex.: a cidade procurada com ponto negativo). */
const CAMINHOS_DA_NOTA = new Set(["localizacao", "localizacao.pontos"])

export const MENSAGEM_INTEIRO = "use um número inteiro (ex.: -2)"

/** Texto da tela → inteiro; aceita o menos tipográfico ("−2") e o "+". `null` se não é inteiro. */
function lerInteiro(texto: string): number | null {
  const limpo = texto.trim().replace("\u2212", "-")
  return /^[+-]?\d+$/.test(limpo) ? Number(limpo) : null
}

/** Limite e pontos da nota como estão nos campos (texto, para mostrar o que se digitou). */
interface NotaEmTexto {
  limite: string
  pontos: Record<string, string>
}

function notaEmTexto(c: Configuracao): NotaEmTexto {
  return {
    limite: String(c.localizacao.limite),
    pontos: Object.fromEntries(Object.entries(c.localizacao.pontos).map(([f, p]) => [f, String(p)])),
  }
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

/** O formulário com os campos em reais e os da nota lidos de volta; o que não lê vira erro de campo. */
function paraApi(c: Configuracao, nota: NotaEmTexto): { config: Configuracao; erros: ErroCampo[] } {
  const erros: ErroCampo[] = []
  function ler(campo: string, texto: string): string {
    const leitura = lerDinheiro(texto)
    if (leitura.ok) return leitura.valor
    erros.push({ campo, mensagem: leitura.erro })
    return texto
  }
  function inteiro(campo: string, texto: string): number {
    const n = lerInteiro(texto)
    if (n !== null) return n
    erros.push({ campo, mensagem: MENSAGEM_INTEIRO })
    return 0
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
    localizacao: {
      ...c.localizacao,
      limite: inteiro("localizacao.limite", nota.limite),
      pontos: Object.fromEntries(
        Object.entries(nota.pontos).map(([f, texto]) => [f, inteiro(`localizacao.pontos.${f}`, texto)]),
      ),
    },
  }
  return { config, erros }
}

export function Configuracoes({ api, esperaMs = 300 }: Props) {
  const [form, setForm] = useState<Configuracao | null>(null)
  const [nota, setNota] = useState<NotaEmTexto>({ limite: "", pontos: {} })
  const [erroCarga, setErroCarga] = useState<unknown>(null)
  const [simulacao, setSimulacao] = useState<Simulacao | null>(null)
  const [falhaSimulacao, setFalhaSimulacao] = useState("")
  const [errosSimulacao, setErrosSimulacao] = useState<ErroCampo[]>([])
  const [errosSalvar, setErrosSalvar] = useState<ErroCampo[]>([])
  const [aviso, setAviso] = useState("")
  const rodada = useRef(0)

  function carregar(c: Configuracao) {
    setForm(paraEditar(c))
    setNota(notaEmTexto(c))
  }

  useEffect(() => {
    api.lerConfiguracao().then(carregar, setErroCarga)
  }, [api])

  const leitura =
    form === null
      ? null
      : paraApi(form, nota)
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

  function mudarNota(mudar: (n: NotaEmTexto) => NotaEmTexto) {
    setErrosSalvar([])
    setAviso("")
    setNota(mudar)
  }

  /** Campo inteiro da nota: o limite ou os pontos de uma faixa. */
  function campoInteiro(caminho: string, rotulo: string, valor: string, aoMudar: (v: string) => void, dica?: string) {
    const id = caminho.replaceAll(".", "-")
    const doCampo = errosDoCampo(erros, caminho)
    return (
      <div key={caminho} className="space-y-1">
        <Label htmlFor={id}>{rotulo}</Label>
        <Input
          id={id}
          inputMode="numeric"
          className="max-w-24"
          value={valor}
          aria-invalid={doCampo.length > 0 || undefined}
          aria-describedby={doCampo.length ? `${id}-erro` : undefined}
          onChange={(e) => aoMudar(e.target.value)}
        />
        {dica && <p className="text-xs text-muted-foreground">{dica}</p>}
        <MensagensDoCampo id={`${id}-erro`} erros={doCampo} />
      </div>
    )
  }

  // As faixas vêm da API, na ordem, com o rótulo do sinal: um grupo por sinal.
  const sinais = [...new Set(form.localizacao.faixas.map((f) => f.rotulo_sinal))]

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

  const errosEstados = errosDoCampo(erros, "preferencias.estados")
  const estados = Object.keys(form.preferencias.estados).sort()
  const itbi = form.custos.itbi_por_municipio

  function marcarEstado(uf: string, marcado: boolean) {
    if (form === null) return
    const outros = Object.fromEntries(Object.entries(form.preferencias.estados).filter(([u]) => u !== uf))
    mudar("preferencias", "estados", marcado ? { ...outros, [uf]: [] } : outros)
    // O ITBI de uma cidade só vale com o estado dela escolhido.
    if (!marcado) mudar("custos", "itbi_por_municipio", itbi.filter((m) => m.uf !== uf))
  }

  function escolherCidades(uf: string, cidades: Municipio[]) {
    mudar("preferencias", "estados", { ...form?.preferencias.estados, [uf]: cidades })
  }

  /** As cidades com ITBI de um estado: troca só as dele, guardando o percentual das que continuam. */
  function escolherItbi(uf: string, cidades: Municipio[]) {
    const atuais = new Map(itbi.filter((m) => m.uf === uf).map((m) => [m.codigo, m.percentual]))
    const novas: ItbiMunicipio[] = cidades.map((m) => ({ ...m, uf, percentual: atuais.get(m.codigo) ?? "" }))
    mudar("custos", "itbi_por_municipio", [...itbi.filter((m) => m.uf !== uf), ...novas])
  }

  function mudarPercentual(codigo: string, percentual: string) {
    mudar("custos", "itbi_por_municipio", itbi.map((m) => (m.codigo === codigo ? { ...m, percentual } : m)))
  }

  const errosLigadas = errosDoCampo(erros, "regras.ligadas")

  return (
    <div className="max-w-3xl space-y-6 p-6">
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
          <div className="space-y-3 sm:col-span-2">
            <div
              role="group"
              aria-label="Estados"
              aria-describedby={errosEstados.length ? "preferencias-estados-erro" : undefined}
              className="flex flex-wrap items-center gap-x-4 gap-y-2"
            >
              {form.preferencias.ufs_disponiveis.map((uf) => (
                <div key={uf} className="flex items-center gap-1">
                  <input
                    id={`estado-${uf}`}
                    type="checkbox"
                    checked={uf in form.preferencias.estados}
                    onChange={(e) => marcarEstado(uf, e.target.checked)}
                  />
                  <Label htmlFor={`estado-${uf}`}>{uf}</Label>
                </div>
              ))}
            </div>
            <MensagensDoCampo id="preferencias-estados-erro" erros={errosEstados} />
            {estados.map((uf) => (
              <EscolhaDeCidades
                key={uf}
                uf={uf}
                api={api}
                escolhidas={form.preferencias.estados[uf] ?? []}
                onMudar={(c) => escolherCidades(uf, c)}
              />
            ))}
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
          <div className="space-y-3 sm:col-span-2">
            {estados.map((uf) => (
              <EscolhaDeCidades
                key={uf}
                uf={uf}
                api={api}
                rotulo={`ITBI por cidade de ${uf}`}
                vazio="(só o ITBI padrão)"
                escolhidas={itbi.filter((m) => m.uf === uf)}
                onMudar={(c) => escolherItbi(uf, c)}
              />
            ))}
            {itbi
              .filter((m) => m.uf in form.preferencias.estados)
              .map((m) => {
                const id = `itbi-${m.codigo}`
                const doCampo = errosDoCampo(erros, `custos.itbi_por_municipio.${m.codigo}`)
                const rotulo = `ITBI de ${formatarCidade(m.nome, m.uf)} (%)`
                return (
                  <div key={m.codigo} className="space-y-1">
                    <Label htmlFor={id}>{rotulo}</Label>
                    <Input
                      id={id}
                      inputMode="decimal"
                      className="max-w-32"
                      value={m.percentual}
                      aria-invalid={doCampo.length > 0 || undefined}
                      aria-describedby={doCampo.length ? `${id}-erro` : undefined}
                      onChange={(e) => mudarPercentual(m.codigo, e.target.value)}
                    />
                    <MensagensDoCampo id={`${id}-erro`} erros={doCampo} />
                  </div>
                )
              })}
            <MensagensDoCampo
              id="custos-itbi-erro"
              erros={errosDoCampo(erros, "custos.itbi_por_municipio").filter((e) => e.campo === "custos.itbi_por_municipio")}
            />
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

      <LugaresEvitados api={api} />

      <Secao titulo="Nota de localização">
        <div className="space-y-4">
          <p className="text-sm text-muted-foreground">
            A nota soma os pontos de cada sinal medido nos mapas públicos. Os pontos dizem quanto cada coisa importa
            para você; as faixas são medida e não mudam aqui. Números inteiros, de -5 a 5.
          </p>
          {campoInteiro(
            "localizacao.limite",
            "Limite da nota",
            nota.limite,
            (v) => mudarNota((n) => ({ ...n, limite: v })),
            "nota igual ou abaixo disto é localização fraca",
          )}
          <MensagensDoCampo
            id="localizacao-erro"
            erros={erros.filter((e) => CAMINHOS_DA_NOTA.has(e.campo))}
          />
          {sinais.map((sinal) => (
            <fieldset key={sinal} className="space-y-2">
              <legend className="text-sm font-medium">{sinal}</legend>
              <div className="grid gap-4 sm:grid-cols-3">
                {form.localizacao.faixas
                  .filter((f) => f.rotulo_sinal === sinal)
                  .map((f) =>
                    campoInteiro(
                      `localizacao.pontos.${f.faixa}`,
                      `${f.rotulo_sinal}: ${f.rotulo}`,
                      nota.pontos[f.faixa] ?? "",
                      (v) => mudarNota((n) => ({ ...n, pontos: { ...n.pontos, [f.faixa]: v } })),
                      `padrão: ${formatarPontos(f.padrao)}`,
                    ),
                  )}
              </div>
            </fieldset>
          ))}
        </div>
      </Secao>
    </div>
  )
}
