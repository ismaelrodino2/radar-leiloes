# Plano 10: IA II — LangGraph, checagem de confiança e avaliação — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A leitura da matrícula vira um fluxo LangGraph: texto do OCR → extração com o modelo local → checagem de confiança determinística → modelo mais forte (API) só quando a confiança é baixa e o uso externo está liberado. Um comando de avaliação compara Ollama e API em acerto, tempo e custo, sobre matrículas rotuladas à mão, com resultados no LangSmith (só com texto anonimizado). O README do repositório ganha o problema, a arquitetura e as decisões, para servir de portfólio.

**Architecture:** O `core` ganha `confianca.py`, uma função pura que dá uma nota de 0 a 1 para uma análise a partir do texto e da qualidade do OCR, e `avaliacao_ia.py`, a comparação entre a análise e o rótulo, com as métricas. `adapters/ia/fluxo.py` monta o grafo LangGraph e expõe `FluxoAnaliseMatricula`, que também implementa `DocumentAnalyzer`; por isso o serviço do plano 9 não muda. `adapters/ia/langsmith.py` envia datasets e resultados. `servicos/avaliacao_ia.py` roda a comparação.

**Tech Stack:** o do plano 9 mais `langgraph` e `langsmith`.

**Spec:** `docs/superpowers/specs/2026-12-12-radar-leiloes-design.md` (seções 2 "Objetivos" e "Critérios de sucesso", 12 "Fluxo com LangGraph", "Modelos", "Avaliação" e "Dados pessoais"). **Depende do plano 9.**

## Decisões deste plano (o usuário confirma ao revisar)

1. **A confiança é calculada pelo código, não pelo modelo.** O modelo não dá nota a si mesmo. A nota começa em 1,0 e perde pontos assim: −0,4 por ônus que não pode ser verificado contra o texto (os mesmos motivos que o tornam "não verificado" nos achados do plano 9: trecho não encontrado, cancelamento não encontrado ou não ligado ao ato, trecho sem a palavra do tipo, "outro" ou alienação com palavra de ônus que pesa); −0,4 se a análise diz algo da fração ideal (`fracao_ideal` não nulo) sem um trecho que confira, com a mesma conferência dos achados (motivo "trecho da fração ideal não encontrado"); −0,3 se a confiança média do OCR for menor que 60 (o motivo mostra uma casa decimal, sem arredondar para cima: 59,5 nunca aparece como "60"); −0,2 (uma vez só) se a data da certidão estiver no futuro, antes de 1970 ou não aparecer no texto; nota 0 com texto de menos de 500 caracteres. O mínimo é 0. Análise anonimizada é conferida contra o texto anonimizado.
2. **Limiar 0,7** (`RADAR_IA_CONFIANCA_MINIMA`). Abaixo dele, com `RADAR_IA_PERMITE_EXTERNO=true`, o fluxo chama o modelo forte (`RADAR_MODELO_IA_FORTE`, sugestão `anthropic:claude-haiku-5-5`) uma única vez, com texto anonimizado, e fica com a análise de nota maior. Sem permissão, fica a análise local, com a nota registrada, e o detalhe mostra "confiança baixa: confira no PDF".
3. **Rótulos à mão em `dados/avaliacao/`**, fora do git: o usuário escolhe de 5 a 10 matrículas reais e preenche um `rotulos.json` (formato na Tarefa 3). O CI usa só os exemplos sintéticos do plano 9.
4. **Custo por preço configurado pelo usuário** em `backend/precos_modelos.toml` (dólares por milhão de tokens de entrada e de saída). Os tokens vêm do `usage_metadata` do LangChain. Ollama custa zero. Os preços são parâmetros do usuário, conferidos na página do provedor no dia da execução.
5. **LangSmith opcional:** só com `LANGSMITH_API_KEY` definida e `radar ia avaliar --langsmith`. Nesse modo, **todo** texto (inclusive o que vai para o Ollama) é anonimizado antes, porque o tracing envia os prompts para fora.

## Global Constraints

- Tudo do plano 9 continua valendo (LangChain e LangGraph só em `adapters/ia/`, IA só sobre quem passa na etapa 1, anonimização antes de sair da máquina, tracing desligado fora do `--langsmith`).
- A checagem de confiança é determinística e testada no `core`, sem modelo.
- No máximo **uma** chamada ao modelo forte por documento. Ela nunca acontece sem `RADAR_IA_PERMITE_EXTERNO=true`.
- Rótulos e relatórios de avaliação ficam em `dados/avaliacao/`. Nenhuma matrícula real, rótulo real ou relatório com texto real entra no git.
- Métricas fixadas aqui: ônus, com precisão e revocação sobre pares `(tipo, cancelado)`; fração ideal, com acerto (ignorando rótulo `null`); data da certidão, com acerto exato (ignorando rótulo `null`); tempo médio por documento em segundos; custo total em dólares; e quantos documentos escalaram para o modelo forte.
- O README do repositório é escrito com palavras próprias, sem material do curso, e repete o aviso de estudo e triagem.

## Review Focus

1. **Os dois modelos falham no mesmo documento** (Ollama desligado e API sem crédito): a análise fica como erro, com as duas mensagens, e a leva segue. Teste na Tarefa 2.
2. **O modelo forte devolve uma análise pior (nota menor) que a local:** fica a local, e o registro guarda as duas notas. Teste na Tarefa 2.
3. **Rótulo com campo `null`** (o usuário não soube dizer a data da certidão): a métrica daquele campo ignora o documento, em vez de contar como erro. Teste na Tarefa 3.
4. **`--langsmith` sem `LANGSMITH_API_KEY`, ou sem internet:** a avaliação roda localmente e grava o relatório, com o aviso "LangSmith indisponível; resultados só locais". Teste na Tarefa 4.
5. **Um dado pessoal escapa da anonimização no modo `--langsmith`:** antes de enviar, uma última checagem procura padrões de CPF e CNPJ no que vai sair e recusa o envio daquele documento. Teste na Tarefa 4.

---

## Estrutura de arquivos

```
backend/
  precos_modelos.toml                   # preços por milhão de tokens (parâmetros do usuário)
  migrations/versions/0010_confianca.py
  src/radar/
    core/confianca.py                   # Confianca, avaliar_confianca
    core/avaliacao_ia.py                # Rotulo, MetricasModelo, comparar, resumir
    core/anonimizar.py                  # (muda) contem_dado_pessoal
    adapters/ia/fluxo.py                # FluxoAnaliseMatricula (LangGraph)
    adapters/ia/langsmith.py            # enviar_avaliacao
    adapters/ia/langchain_analyzer.py   # (muda) devolve uso de tokens e duração
    adapters/rotulos.py                 # carregar_rotulos
    servicos/analise.py                 # (muda) grava confiança e escalada
    servicos/avaliacao_ia.py            # avaliar_modelos
    cli/main.py                         # (muda) ia avaliar
  tests/core/{test_confianca.py, test_avaliacao_ia.py}
  tests/adapters/{test_fluxo.py, test_rotulos.py, test_langsmith.py}
  tests/servicos/test_avaliacao_ia.py
README.md                               # (muda) README de portfólio
```

---

### Task 1: Checagem de confiança (core)

**Files:**
- Create: `backend/src/radar/core/confianca.py`
- Test: `backend/tests/core/test_confianca.py`

**Interfaces:**
- Consumes: `AnaliseMatricula`, `problema_do_onus`, `data_confere`, `texto_conferido` (plano 9; as notas `NOTA_*` de `achados_ia` agora são públicas)
- Produces:
  - `@dataclass(frozen=True) class Confianca`: `valor: Decimal` (2 casas, de 0 a 1), `motivos: tuple[str, ...]`
  - `avaliar_confianca(analise: AnaliseMatricula, texto_ocr: str, confianca_ocr: float | None, hoje: date) -> Confianca` — regras da decisão 1; motivos como `"trecho do R-9 não encontrado"`, `"cancelamento do R-4 não ligado ao ato"`, `"trecho da fração ideal não encontrado"`, `"OCR com confiança 52"` (ou `"59,5"`), `"data da certidão no futuro"`, `"data da certidão não encontrada no texto"`, `"texto do OCR curto demais"`

- [ ] **Step 1: Escrever os testes que falham** (em `tests/core/test_confianca.py`, com `MATRICULA_COM_CERTIDAO`, que traz a data 28/08/2026, e `HOJE = date(2026, 12, 12)`)

```python
def test_analise_boa_tem_nota_cheia():
    analise = AnaliseMatricula((Onus(TipoOnus.PENHORA, "R-4", False, TRECHO_PENHORA),), False, date(2026, 8, 28), "x")
    assert avaliar_confianca(analise, MATRICULA_COM_CERTIDAO, 85.0, HOJE) == Confianca(Decimal("1.00"), ())

def test_cada_problema_tira_pontos():
    onus = Onus(TipoOnus.PENHORA, "R-9", False, "R-9 PENHORA INVENTADA AQUI")
    c = avaliar_confianca(AnaliseMatricula((onus,), None, date(2030, 1, 1), "x"), MATRICULA_COM_CERTIDAO, 52.0, HOJE)
    assert c.valor == Decimal("0.10")
    assert c.motivos == ("trecho do R-9 não encontrado", "OCR com confiança 52", "data da certidão no futuro")

def test_texto_curto_zera():
    c = avaliar_confianca(AnaliseMatricula((), None, None, "x"), "pouco", 90.0, HOJE)
    assert c == Confianca(Decimal("0.00"), ("texto do OCR curto demais",))
```

Mais testes: nunca negativa; OCR sem confiança não perde; data antes de 1970; data fora do texto (−0,2 uma vez só); cancelamento não encontrado e não ligado ao ato; trecho sem a palavra do tipo; "outro" com palavra de penhora; análise anonimizada conferida contra o texto anonimizado.

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/core/test_confianca.py -v` → FAIL
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git add backend/src/radar/core/confianca.py backend/tests/core/test_confianca.py
git commit -m "feat(core): deterministic confidence score for AI registry analyses"
```

---

### Task 2: Fluxo LangGraph com escalada

**Files:**
- Create: `backend/src/radar/adapters/ia/fluxo.py`, `backend/migrations/versions/0010_confianca.py`
- Modify: `backend/src/radar/adapters/ia/langchain_analyzer.py`, `backend/src/radar/adapters/ambiente.py`, `backend/src/radar/servicos/analise.py`, `backend/src/radar/adapters/banco/{modelos.py, repositorio.py}`, `backend/src/radar/api/app.py`, `extension/src/radar/telas/Detalhe.tsx`, `.env.example`, `backend/pyproject.toml` (via `uv add langgraph`)
- Test: `backend/tests/adapters/test_fluxo.py`, `backend/tests/servicos/test_analise.py`

**Interfaces:**
- Consumes: Task 1; `LangChainAnalyzer`, `DocumentAnalyzer`, `AnaliseFalhou` (plano 9)
- Produces:
  - `Ambiente` ganha `modelo_ia_forte: str | None = None` e `ia_confianca_minima: Decimal = Decimal("0.7")`
  - `@dataclass(frozen=True) class UsoModelo` (no `core/analise.py`): `modelo: str`, `tokens_entrada: int`, `tokens_saida: int`, `duracao_s: float`
  - `AnaliseMatricula` ganha `confianca: Decimal | None = None`, `motivos_confianca: tuple[str, ...] = ()`, `escalou: bool = False` e `usos: tuple[UsoModelo, ...] = ()`
  - `LangChainAnalyzer` preenche `usos` com o `usage_metadata` da resposta (`include_raw=True` no `with_structured_output`) e a duração medida
  - `FluxoAnaliseMatricula(local: DocumentAnalyzer, forte: DocumentAnalyzer | None, limiar: Decimal, hoje: Callable[[], date], aviso: str | None = None)` implementa `DocumentAnalyzer`. O grafo `StateGraph` tem os nós `extrair_local` → `checar` → (`extrair_forte` → `checar_forte`)? → `escolher`. A aresta condicional vai para `extrair_forte` só com nota menor que `limiar` e `forte` presente. `escolher` fica com a de maior nota (no empate, a local), marca `escalou` e soma os `usos`. Falha no local com `forte` presente → tenta o forte; falha nos dois → `AnaliseFalhou` com as duas mensagens. `analisar_edital` repassa para o local. A confiança do OCR chega por `analisar_matricula(texto, confianca_ocr=None)`, parâmetro novo do protocolo `DocumentAnalyzer` (no lugar do `Callable` do desenho original). Se o forte falha depois de um local que funcionou, fica o local com `escalou=False`, `falhou_forte=True` (chave `falhou_forte` no JSON `resultado`, padrão `false`, sem migração) e o motivo "modelo forte falhou: ..."; se o local falhou e o forte respondeu, o motivo "modelo local falhou: ..." (curto e anonimizado); se o forte perde, o motivo guarda as duas notas.
  - `analises` ganha `confianca` Numeric nula, `escalou` Boolean (padrão `false`) e `motivos_confianca` JSON nula. O detalhe da API ganha `matricula.confianca` e `matricula.motivos_confianca`, e a tela mostra "confiança baixa: confira no PDF" abaixo do limiar.
  - `criar_analisador(ambiente) -> FluxoAnaliseMatricula`, em `adapters/ia/fluxo.py`, monta o fluxo (a CLI o usa). O forte só existe com `RADAR_MODELO_IA_FORTE` e passa pela mesma conferência de privacidade do local: forte externo sem `RADAR_IA_PERMITE_EXTERNO` não é montado e o `aviso` do fluxo ("modelo forte externo desligado: RADAR_IA_PERMITE_EXTERNO=false") sai uma vez no `ia analisar`; forte externo (não Ollama) sem a chave do provedor (anthropic → `ANTHROPIC_API_KEY`) também não, com o aviso "modelo forte desligado: falta ANTHROPIC_API_KEY". `analisar_pendentes(..., reler_abaixo_de=limiar)`: a CLI só passa o limiar com forte montado; matrícula cuja última análise `ok` não escalou e tem nota abaixo do limiar (ou nenhuma) volta à fila, depois dos nunca analisados; após escalar, nunca mais. Se o forte falhou (`falhou_forte`), ela volta enquanto menos de 2 análises `ok` dela registram `falhou_forte` (no máximo 2 tentativas a mais, sem laço). O detalhe da API traz também `matricula.confianca_baixa` (nota abaixo do limiar de `criar_app(..., confianca_minima=...)`), que a tela usa. Carregar o texto uma vez por avaliação ficou fora desta tarefa.
  - Da revisão final do plano 9: hoje um documento com análise `ok` sai da fila mesmo quando os achados dela ficaram "não verificado"; a escalada deve poder reler esses documentos (e o texto do documento é carregado de novo a cada avaliação: vale carregar uma vez só)

- [ ] **Step 1: Escrever os testes que falham**

```python
class Fixo:
    def __init__(self, analise=None, erro=None): self.analise, self.erro, self.chamadas = analise, erro, 0
    def analisar_matricula(self, texto):
        self.chamadas += 1
        if self.erro: raise self.erro
        return self.analise
    def analisar_edital(self, texto): raise NotImplementedError

BOA = AnaliseMatricula((Onus(TipoOnus.PENHORA, "R-4", False, TRECHO_PENHORA),), False, None, "forte")
RUIM = AnaliseMatricula((Onus(TipoOnus.PENHORA, "R-9", False, "TRECHO INVENTADO NO R-9"),), None, None, "local")

def _fluxo(local, forte):
    return FluxoAnaliseMatricula(local, forte, Decimal("0.7"), lambda: 85.0, lambda: date(2026, 12, 12))

def test_confianca_alta_nao_escala():
    forte = Fixo(BOA)
    a = _fluxo(Fixo(replace(BOA, modelo="local")), forte).analisar_matricula(MATRICULA_COM_PENHORA)
    assert a.modelo == "local" and not a.escalou and forte.chamadas == 0

def test_confianca_baixa_escala_uma_vez():
    forte = Fixo(BOA)
    a = _fluxo(Fixo(RUIM), forte).analisar_matricula(MATRICULA_COM_PENHORA)
    assert a.modelo == "forte" and a.escalou and forte.chamadas == 1 and a.confianca == Decimal("1.00")

def test_forte_pior_fica_a_local():
    pior = replace(RUIM, onus=RUIM.onus * 2, modelo="forte")
    a = _fluxo(Fixo(RUIM), Fixo(pior)).analisar_matricula(MATRICULA_COM_PENHORA)
    assert a.modelo == "local" and a.escalou

def test_sem_forte_fica_a_local_com_nota_baixa():
    a = _fluxo(Fixo(RUIM), None).analisar_matricula(MATRICULA_COM_PENHORA)
    assert a.modelo == "local" and a.confianca == Decimal("0.60") and not a.escalou

def test_os_dois_falham():
    with pytest.raises(AnaliseFalhou, match="Ollama fora do ar.*sem crédito"):
        _fluxo(Fixo(erro=AnaliseFalhou("Ollama fora do ar")), Fixo(erro=AnaliseFalhou("sem crédito"))).analisar_matricula("x" * 600)
```

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/adapters/test_fluxo.py -v` → FAIL
- [ ] **Step 3: Implementar (migração nova `0010_confianca`, sobre a `0009`; a 0009 não muda)**
- [ ] **Step 4: Rodar tudo e ver passar; commit**

```bash
git add backend/migrations backend/src/radar backend/tests extension .env.example backend/pyproject.toml backend/uv.lock
git commit -m "feat(adapters): LangGraph registry analysis with confidence check and single escalation"
```

---

### Task 3: Rótulos e métricas (core)

**Files:**
- Create: `backend/src/radar/core/avaliacao_ia.py`, `backend/src/radar/adapters/rotulos.py`, `backend/precos_modelos.toml`
- Test: `backend/tests/core/test_avaliacao_ia.py`, `backend/tests/adapters/test_rotulos.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Rotulo`: `arquivo: str` (PDF relativo a `dados/avaliacao/`), `onus: tuple[tuple[TipoOnus, bool], ...]` (tipo e cancelado, em ordem; repetidos ficam: duas penhoras iguais são dois ônus, e a métrica usa `Counter(r.rotulo.onus)`), `fracao_ideal: bool | None`, `data_certidao: date | None`
  - `@dataclass(frozen=True) class ResultadoDocumento`: `rotulo: Rotulo`, `analise: AnaliseMatricula | None`, `erro: str | None`, `duracao_s: float`, `custo_usd: Decimal`
  - `@dataclass(frozen=True) class MetricasModelo`: `modelo`, `documentos`, `erros`, `precisao_onus: Decimal | None`, `revocacao_onus: Decimal | None`, `acerto_fracao: Decimal | None`, `acerto_data: Decimal | None`, `tempo_medio_s: Decimal`, `custo_total_usd: Decimal`, `escaladas: int`
  - `resumir(modelo: str, resultados: Sequence[ResultadoDocumento]) -> MetricasModelo` — precisão e revocação somando os pares de todos os documentos; campos com rótulo `None` fora do denominador; métrica sem nenhum documento válido (ou com denominador zero) → `None`. Os pares `(tipo, cancelado)` contam com multiplicidade por documento; documentos com `erro` ficam fora de precisão, revocação e acertos, mas entram em `erros`, tempo e custo; `escaladas` conta análises com `escalou`; métricas arredondadas a 2 casas
  - `custo(uso: UsoModelo, precos: Mapping[str, tuple[Decimal, Decimal]]) -> Decimal` (preços por milhão; modelo sem preço e não Ollama → `ErroPreco("sem preço para <modelo> em precos_modelos.toml")`)
  - `carregar_rotulos(caminho: Path) -> list[Rotulo]` e `carregar_precos(caminho: Path) -> dict[str, tuple[Decimal, Decimal]]`, com mensagens que nomeiam o item e o campo inválidos. `ErroPreco` e `custo` ficam em `core/avaliacao_ia.py` (puros); `RotulosInvalidos`, `carregar_rotulos` e `carregar_precos` ficam em `adapters/rotulos.py` (leem arquivos); preço do arquivo inválido levanta `ErroPreco`

Formato de `dados/avaliacao/rotulos.json`:
```json
[{"arquivo": "matriculas/1000000000001.pdf",
  "onus": [{"tipo": "penhora", "cancelado": false}, {"tipo": "alienacao_fiduciaria", "cancelado": true}],
  "fracao_ideal": false, "data_certidao": "2026-08-28"}]
```

`precos_modelos.toml` (valores de exemplo; o usuário confere na página do provedor):
```toml
# Dólares por milhão de tokens. Parâmetros seus: confira os preços no dia em que rodar a avaliação.
["anthropic:claude-haiku-5-5"]
entrada = 1.00
saida = 5.00
```

- [ ] **Step 1: Escrever os testes que falham**

```python
def _r(onus, fracao=None, data=None): return Rotulo("a.pdf", tuple(sorted(onus)), fracao, data)
def _a(onus, fracao=None, data=None): return AnaliseMatricula(tuple(Onus(t, None, c, "x" * 20) for t, c in onus), fracao, data, "m")

def test_precisao_e_revocacao():
    docs = [ResultadoDocumento(_r({(TipoOnus.PENHORA, False), (TipoOnus.HIPOTECA, True)}),
                               _a([(TipoOnus.PENHORA, False), (TipoOnus.USUFRUTO, False)]), None, 2.0, Decimal(0))]
    m = resumir("m", docs)
    assert (m.precisao_onus, m.revocacao_onus) == (Decimal("0.50"), Decimal("0.50"))

def test_rotulo_nulo_fica_fora_da_metrica():
    docs = [ResultadoDocumento(_r(set(), None, None), _a([], True, date(2026, 1, 1)), None, 1.0, Decimal(0))]
    m = resumir("m", docs)
    assert m.acerto_fracao is None and m.acerto_data is None

def test_erro_conta_separado():
    docs = [ResultadoDocumento(_r(set()), None, "Ollama fora do ar", 0.1, Decimal(0))]
    assert resumir("m", docs).erros == 1

def test_custo():
    uso = UsoModelo("anthropic:claude-haiku-5-5", 4_000, 500, 3.0)
    assert custo(uso, {"anthropic:claude-haiku-5-5": (Decimal("1"), Decimal("5"))}) == Decimal("0.0065")
    assert custo(replace(uso, modelo="ollama:qwen3:8b"), {}) == Decimal(0)

def test_rotulo_invalido_nomeia_o_item(tmp_path):
    (tmp_path / "r.json").write_text('[{"arquivo": "a.pdf", "onus": [{"tipo": "assombracao", "cancelado": false}]}]', encoding="utf-8")
    with pytest.raises(RotulosInvalidos, match=r"item 1.*onus.*assombracao"):
        carregar_rotulos(tmp_path / "r.json")
```

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/core/test_avaliacao_ia.py tests/adapters/test_rotulos.py -v` → FAIL
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git add backend/src/radar backend/tests backend/precos_modelos.toml
git commit -m "feat: hand-labeled registry evaluation metrics, labels and price parameters"
```

---

### Task 4: `radar ia avaliar` e LangSmith

**Files:**
- Create: `backend/src/radar/servicos/avaliacao_ia.py`, `backend/src/radar/adapters/ia/langsmith.py`
- Modify: `backend/src/radar/core/anonimizar.py`, `backend/src/radar/cli/main.py`, `backend/pyproject.toml` (via `uv add langsmith`)
- Test: `backend/tests/servicos/test_avaliacao_ia.py`, `backend/tests/adapters/test_langsmith.py`, `backend/tests/core/test_anonimizar.py`

**Interfaces:**
- Consumes: Tasks 1 a 3; `Ocr`, `criar_analisador` (planos 9 e 10)
- Produces:
  - `contem_dado_pessoal(texto: str, manter: str | None = None) -> bool` — independente das regras de `anonimizar` e mais folgada: uma sequência de 11 a 14 dígitos com até 3 separadores soltos entre eles (`(?<!\d)\d(?:[\s.,/\-]{0,3}\d){10,13}(?!\d)`), menos o número do imóvel `manter`, ou dígitos logo depois da palavra CPF ou CNPJ (`(?i)\b(c\.?p\.?f|c\.?n\.?p\.?j)\b\W{0,5}\d`). Da revisão final: `anonimizar(texto, manter=None)` ganhou uma última passada que troca por `[NUMERO]` toda sequência de 11 ou mais dígitos com esses separadores (inteira, para não deixar pedaços) e os dígitos logo depois de CPF/CNPJ, então o texto anonimizado passa na checagem por construção (datas, atos como R-4 e números curtos ficam; número longo de processo vira `[NUMERO]`). `manter` é o número do imóvel: o edital anonimizado o mantém, e a conferência do edital (`texto_conferido(..., numero)`) também. O `LangChainAnalyzer` recusa o envio externo ("texto anonimizado ainda parece ter CPF/CNPJ: documento não enviado") se a checagem ainda acusar algo.
  - `avaliar_modelos(rotulos: Sequence[Rotulo], pasta: Path, ocr: Ocr, analisadores: Mapping[str, DocumentAnalyzer], precos: Mapping[str, tuple[Decimal, Decimal]], anonimizar_tudo: bool) -> list[MetricasModelo]` — faz o OCR de cada PDF uma vez, roda cada analisador em cada documento e resume por modelo; com `anonimizar_tudo`, todo analisador recebe o texto anonimizado, e um documento cujo texto anonimizado ainda tem dado pessoal sai da avaliação, com o aviso (que nomeia só o `arquivo`). `avaliar(...)` faz o mesmo e devolve também as entradas (texto anonimizado + rótulo) e os avisos; `avaliar_modelos` devolve só as métricas. Erro de OCR ou arquivo fora da pasta tira o documento, com aviso
  - `enviar_avaliacao(nome: str, entradas: Sequence[tuple[str, Rotulo]], metricas: Sequence[MetricasModelo], cliente: Any | None = None, api_key: SecretStr | None = None, avisar: Callable[[str], None] | None = None) -> str | None` — cria o dataset (texto anonimizado + rótulo, via `create_examples(dataset_id=..., examples=[{inputs, reference_outputs}])`, API do langsmith 0.16) e guarda as métricas nos metadados dele; a chave (`LANGSMITH_API_KEY`, lida pelo `Ambiente`) vai explícita ao `Client`; devolve a URL ou `None` se o LangSmith estiver indisponível. Antes de enviar, `contem_dado_pessoal` em cada entrada; se der verdadeiro, aquela entrada não vai.
  - Comando `ia avaliar --modelos "ollama:qwen3:8b,anthropic:claude-haiku-5-5" [--rotulos dados/avaliacao/rotulos.json] [--langsmith]` — imprime uma tabela (modelo, documentos, erros, precisão, revocação, acerto da fração, acerto da data, tempo médio, custo, escaladas), grava `dados/avaliacao/relatorios/<AAAAMMDD-HHMMSS>.csv` (o mesmo carimbo, com segundos, dá o nome do dataset `radar-matriculas-<AAAAMMDD-HHMMSS>`) e, com `--langsmith`, a URL ou o aviso "LangSmith indisponível; resultados só locais". Sem `--langsmith`, `LANGSMITH_TRACING` ligado é erro (como no plano 9). Modelo externo na lista sem `RADAR_IA_PERMITE_EXTERNO=true` → erro antes de começar. Preço em `precos_modelos.toml` só é exigido para modelo que não é `ollama:` (o Ollama, mesmo remoto, custa zero). Entrada recusada pelo `contem_dado_pessoal` gera um aviso local com o `rotulo.arquivo`.

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_compara_dois_modelos_com_um_ocr_por_documento(tmp_path):
    ocr = OcrFalso(MATRICULA_COM_PENHORA)
    rotulo = Rotulo("m.pdf", ((TipoOnus.PENHORA, False),), False, None)
    analisadores = {"local": Fixo(replace(BOA, modelo="local")), "forte": Fixo(BOA)}
    ms = avaliar_modelos([rotulo], tmp_path, ocr, analisadores, {}, anonimizar_tudo=False)
    assert [m.modelo for m in ms] == ["local", "forte"] and ocr.chamadas == 1
    assert ms[0].revocacao_onus == Decimal("1.00")

def test_anonimizar_tudo_tira_documento_que_ainda_tem_cpf(tmp_path, monkeypatch):
    monkeypatch.setattr("radar.servicos.avaliacao_ia.anonimizar", lambda t: TextoAnonimo(t, 0))  # anonimização falhando
    ms = avaliar_modelos([Rotulo("m.pdf", (), None, None)], tmp_path, OcrFalso(MATRICULA_COM_PENHORA),
                         {"local": Fixo(BOA)}, {}, anonimizar_tudo=True)
    assert ms[0].documentos == 0

def test_langsmith_indisponivel_devolve_none():
    class ClienteQuebrado:
        def create_dataset(self, *a, **k): raise ConnectionError("sem internet")
    assert enviar_avaliacao("radar", [], [], cliente=ClienteQuebrado()) is None

def test_langsmith_nao_envia_entrada_com_cpf():
    enviados = []
    class Cliente:
        def create_dataset(self, nome, **k): return type("D", (), {"id": "1", "url": "https://smith/x"})()
        def create_examples(self, **k): enviados.extend(k["examples"])
    enviar_avaliacao("radar", [("CPF 000.000.000-00", Rotulo("a", (), None, None))], [], cliente=Cliente())
    assert enviados == []

def test_contem_dado_pessoal():
    assert contem_dado_pessoal("cpf 00000000000") and not contem_dado_pessoal("R-4 PENHORA")
```

Confira os nomes `create_dataset` e `create_examples` na versão instalada do `langsmith` e ajuste os dublês se a API tiver mudado.

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/servicos/test_avaliacao_ia.py tests/adapters/test_langsmith.py tests/core/test_anonimizar.py -v` → FAIL
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar tudo e ver passar; commit**

```bash
git add backend/src/radar backend/tests backend/pyproject.toml backend/uv.lock
git commit -m "feat(cli): radar ia avaliar compares local and API models; optional LangSmith upload"
```

- [ ] **Step 5: Avaliação real (com o usuário)**

1. O usuário escolhe de 5 a 10 matrículas baixadas, copia para `dados/avaliacao/matriculas/` e preenche `dados/avaliacao/rotulos.json`, lendo cada PDF.
2. `uv run python -m radar ia avaliar --modelos "ollama:qwen3:8b"` → tabela e CSV.
3. Se o usuário quiser comparar com a API: ele liga `RADAR_IA_PERMITE_EXTERNO`, põe a chave do provedor no `.env`, confere os preços em `precos_modelos.toml` e roda com os dois modelos (e `--langsmith`, se tiver a chave do LangSmith).
4. Escolham juntos o limiar (`RADAR_IA_CONFIANCA_MINIMA`) e o modelo padrão a partir da tabela, e registrem a escolha no README.

---

### Task 5: README de portfólio

**Files:**
- Modify: `README.md` (raiz), `AGENTS.md`

- [ ] **Step 1: Escrever o README**

Seções, com palavras próprias:
1. **O problema:** a garimpagem diária e a conta do caixa necessário, em 3 ou 4 frases.
2. **O que o radar faz:** o funil em duas etapas, o e-mail e a página do Radar, com um print da página do Radar (salvo em `docs/imagens/`, sem dados reais que identifiquem pessoas).
3. **Arquitetura:** o diagrama da spec (seção 6), as camadas (`core`, `adapters`, `servicos`, `api`, `cli`, `mcp`) e a regra "IA só no fim do funil".
4. **Decisões técnicas e por quê:** extensão com play em vez de navegador sem tela (respeitar o anti-robô); fila calculada; estados calculados na leitura; checagem de trecho contra alucinação; anonimização antes de sair da máquina; local primeiro, com API só quando a confiança é baixa.
5. **Resultados da avaliação de IA:** a tabela da Tarefa 4 (só números, sem texto de matrícula).
6. **Como rodar:** links para `backend/README.md` e `extension/README.md`.
7. **Limites e aviso:** estudo e triagem, não assessoria jurídica nem financeira; o que o radar nunca faz (spec, seção 2, anti-objetivos).

- [ ] **Step 2: Atualizar o `AGENTS.md` e commitar**

`AGENTS.md`: o comando `ia avaliar`, onde ficam os rótulos e a regra do tracing.
```bash
git add README.md docs/imagens AGENTS.md
git commit -m "docs: portfolio README with problem, architecture, decisions and AI evaluation"
```

---

## Fora deste plano

- RAG com pgvector e chat no painel; MCP que escreve; conectores de leiloeiros; deploy: spec, seção 16.
