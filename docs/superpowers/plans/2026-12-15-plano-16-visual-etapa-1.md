# Plano 16: visual do Radar, etapa 1 (oportunidade em destaque)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ao abrir o Radar aparecem os 3 melhores (pela sobra) e as novidades desde a abertura anterior, e o ícone da extensão mostra quantas oportunidades novas há.

**Architecture:** As regras de "novidade", "melhores" e "oportunidade nova" são funções puras em `core/inicio.py`. O servidor guarda as marcas de abertura numa tabela de uma linha (`aberturas_radar`) e expõe `POST /inicio` (registra a abertura e devolve o topo) e `GET /inicio/contagem` (só lê, para o ícone). A página só mostra o que vem da API, com os tokens verdes novos no `index.css`. O worker da extensão consulta a contagem por `chrome.alarms` e põe o número no badge sem apagar o "!" do desafio.

**Tech Stack:** Python 3 / FastAPI / SQLAlchemy / Alembic / pytest (backend). TypeScript / React 19 / Tailwind v4 / shadcn / Vitest / Playwright (extensão).

**Spec:** `docs/superpowers/specs/2026-12-14-visual-design.md` (seções 5 e 6; a seção 7 é a etapa 2, com plano próprio).

**Branch:** `feat/opportunity-home`, a partir de `development`.

## Global Constraints

- Vermelho (`destructive`) só para risco (red flag, alertas, "cabe só pela folga", localização fraca) e erros de validação. Oportunidade é verde, nunca vermelha.
- A página não calcula regra de negócio: quem é novo, quem é melhor e quantas oportunidades há vêm da API. Dinheiro chega como texto e só é formatado.
- Nunca inventar dado: sem foto, nada no lugar; sem novidade, "Nada novo desde [data]."
- O aviso "Estudo e triagem, não assessoria jurídica nem financeira." continua no rodapé de toda página do Radar.
- `core` não importa framework, banco nem HTTP.
- A tabela nova **não** se chama "visitas": esse nome já é das visitas da extensão às páginas da Caixa.
- Nenhuma biblioteca visual nova; letra do sistema; nada baixado da internet.
- TDD: o teste primeiro, visto falhando.
- Backend em `backend/`: `uv run python -m pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run python -m mypy src tests`. Extensão em `extension/`: `npm test`, `npm run typecheck`, `npm run lint`, `npm run test:e2e`. O CI está desligado: tudo roda localmente.
- Commits em inglês, sem `Co-Authored-By`.

## Review Focus

1. Recarregar a página menos de 30 minutos depois de abrir: as novidades continuam na tela, e o número do ícone zera mesmo assim (Tasks 1 e 3).
2. Imóvel que caiu de preço e depois voltou a subir até o preço de antes: não é novidade "caiu" (Task 1).
3. Imóvel que entrou mas não passa na etapa 1, ou que saiu da lista: não é novidade (Task 1).
4. Servidor sem configuração, fora do ar ou sem token: `POST /inicio` dá 409 como as outras rotas de imóveis; o badge fica vazio sem erro (Tasks 3 e 6).
5. Rodada terminou em desafio ("!") e o alarme dispara: o "!" continua; o número só volta quando a próxima rodada começa (Task 6).

---

### Task 1: regras puras do início (`core/inicio.py`)

**Files:**
- Create: `backend/src/radar/core/inicio.py`
- Test: `backend/tests/core/test_inicio.py`

**Interfaces:**
- Consumes: `ImovelAvaliado` (`core/avaliado.py`), `EstadoImovel` (`core/estado.py`), `QuedaPreco` (`core/historico.py`).
- Produces:
  - `class TipoNovidade(StrEnum)`: `NOVO = "novo"`, `VOLTOU = "voltou"`, `CAIU = "caiu"`.
  - `@dataclass(frozen=True) class Novidade`: `tipo: TipoNovidade`, `queda_percentual: Decimal | None` (só em `CAIU`).
  - `def novidades(avaliados: Sequence[ImovelAvaliado], entraram: AbstractSet[str], voltaram: AbstractSet[str], quedas: Sequence[QuedaPreco]) -> dict[str, Novidade]`
  - `def elegivel_a_melhor(a: ImovelAvaliado) -> bool`
  - `def melhores(avaliados: Sequence[ImovelAvaliado], quantos: int = QUANTOS_MELHORES) -> list[ImovelAvaliado]`, com `QUANTOS_MELHORES = 3`
  - `def oportunidades_novas(avaliados: Sequence[ImovelAvaliado], novas: Mapping[str, Novidade]) -> list[ImovelAvaliado]`
  - `@dataclass(frozen=True) class MarcasAbertura`: `ultima: datetime` (última abertura de qualquer tipo), `marca: datetime` (última abertura que contou), `desde: datetime` (a marca anterior: o começo da janela das novidades).
  - `def registrar_abertura(atual: MarcasAbertura | None, agora: datetime) -> MarcasAbertura`, com `INTERVALO_ABERTURA = timedelta(minutes=30)` e `JANELA_PRIMEIRA_ABERTURA = timedelta(hours=24)`.

- [ ] **Step 1: Write the failing tests** (use `tests.fabricas.avaliado`/`imovel`; `AGORA`, `HORA` e `DIA` são constantes locais do teste, e `queda(a, antes, quando)` é um ajudante local que monta `QuedaPreco(imovel=a.resultado.imovel, preco_antes=Decimal(antes), quando=quando)`)

```python
def test_novo_vence_voltou_e_caiu() -> None:
    a = avaliado(numero="1")
    q = QuedaPreco(imovel=a.resultado.imovel, preco_antes=Decimal("200000"), quando=AGORA)
    assert novidades([a], {"1"}, {"1"}, [q])["1"] == Novidade(TipoNovidade.NOVO, None)

def test_caiu_traz_o_percentual_contra_o_primeiro_preco_da_janela() -> None:
    a = avaliado(numero="1", preco=Decimal("150000"))
    quedas = [queda(a, antes="200000", quando=AGORA), queda(a, antes="160000", quando=AGORA + HORA)]
    assert novidades([a], set(), set(), quedas)["1"] == Novidade(TipoNovidade.CAIU, Decimal("25.00"))

def test_quem_voltou_a_subir_ate_o_preco_de_antes_nao_caiu() -> None:
    a = avaliado(numero="1", preco=Decimal("200000"))
    assert novidades([a], set(), set(), [queda(a, antes="200000", quando=AGORA)]) == {}

def test_quem_nao_passa_na_etapa1_ou_saiu_nao_e_novidade() -> None:
    fora = avaliado(numero="1", passou=False)
    saiu = avaliado(numero="2", estado=EstadoImovel.SAIU_DA_LISTA)
    assert novidades([fora, saiu], {"1", "2"}, set(), []) == {}

def test_red_flag_pode_ser_novidade() -> None:
    a = avaliado(numero="1", estado=EstadoImovel.RED_FLAG)
    assert novidades([a], {"1"}, set(), [])["1"].tipo is TipoNovidade.NOVO

def test_melhores_so_verificado_ou_cabe_sem_folga_nem_localizacao_fraca() -> None:
    # red_flag, nao_verificado, so_pela_folga e localizacao fraca ficam de fora
    ...  # um avaliado de cada; assert [a.resultado.imovel.numero for a in melhores(todos)] == ["ok"]

def test_melhores_pela_sobra_depois_nota_depois_desconto_depois_numero() -> None:
    # quatro elegíveis: maior sobra primeiro; empate de sobra → maior nota (None por último);
    # empate de nota → maior desconto; empate total → número crescente; corta em 3
    ...

def test_oportunidades_novas_sao_novidades_elegiveis_na_ordem_dos_melhores() -> None:
    ...  # red flag nova não conta; duas elegíveis voltam na ordem de melhores()

def test_primeira_abertura_cobre_24_horas() -> None:
    assert registrar_abertura(None, AGORA) == MarcasAbertura(AGORA, AGORA, AGORA - timedelta(hours=24))

def test_abertura_antes_de_30_minutos_so_move_a_ultima() -> None:
    m = MarcasAbertura(AGORA, AGORA, AGORA - DIA)
    assert registrar_abertura(m, AGORA + timedelta(minutes=29)) == MarcasAbertura(AGORA + timedelta(minutes=29), AGORA, AGORA - DIA)

def test_abertura_depois_de_30_minutos_vira_a_marca() -> None:
    m = MarcasAbertura(AGORA, AGORA, AGORA - DIA)
    depois = AGORA + timedelta(minutes=30)
    assert registrar_abertura(m, depois) == MarcasAbertura(depois, depois, AGORA)
```

Os `...` são testes cujo arranjo o implementador monta com `avaliado(...)` e `dataclasses.replace` (para `so_pela_folga`, `sobra` e `localizacao` em `resultado`); as asserções estão descritas no comentário. Para "localização fraca", use uma `AvaliacaoLocalizacao` com `fraca=True` (ver `tests/core/test_localizacao.py`).

- [ ] **Step 2: Run** `uv run python -m pytest tests/core/test_inicio.py -v` → FAIL (módulo não existe).

- [ ] **Step 3: Implement** `core/inicio.py`. Regras:
  - `novidades`: só para estado fora de `{FORA_DO_FUNIL, SAIU_DA_LISTA}`. Ordem `NOVO` (em `entraram`), `VOLTOU` (em `voltaram`), `CAIU`. Para `CAIU`, pegue a queda mais antiga do número (por `quando`); vale se o preço atual < `preco_antes`; percentual = `(antes − atual) / antes × 100`, `quantize(Decimal("0.01"), ROUND_HALF_UP)` (mesma conta de `QuedaPreco.queda_percentual`).
  - `elegivel_a_melhor`: estado em `{VERIFICADO, CABE_NO_CAIXA}`, `not resultado.so_pela_folga`, e não (`resultado.localizacao` existe e `.fraca`).
  - `melhores`: filtra elegíveis e ordena pela chave `(-sobra, nota is None, -(nota or 0), -desconto, numero)`.
  - `oportunidades_novas`: `melhores([a for a in avaliados if numero in novas], quantos=len(avaliados))`.
  - `registrar_abertura`: sem `atual` → `(agora, agora, agora − 24 h)`; `agora − atual.marca < 30 min` → só troca `ultima`; senão → `(agora, agora, atual.marca)`.

- [ ] **Step 4: Run** o mesmo comando → PASS. Rode também `ruff check`, `ruff format --check` e `mypy`.

- [ ] **Step 5: Commit** `feat: pure rules for news, best picks and radar openings`

---

### Task 2: marcas de abertura e eventos no banco

**Files:**
- Create: `backend/migrations/versions/0017_aberturas_radar.py`
- Modify: `backend/src/radar/adapters/banco/modelos.py`, `backend/src/radar/adapters/banco/repositorio.py`
- Test: `backend/tests/adapters/banco/test_aberturas.py` (testes de banco: pulam sem `RADAR_DATABASE_URL_TESTE`)

**Interfaces:**
- Consumes: `MarcasAbertura` (Task 1), `EventoHistorico`.
- Produces:
  - Tabela `aberturas_radar` (uma linha, `id = 1`): `ultima`, `marca`, `desde`, todas `DateTime(timezone=True)`, não nulas. Modelo `AberturaRadarModelo`.
  - `def ler_marcas_abertura(sessao: Session) -> MarcasAbertura | None`
  - `def gravar_marcas_abertura(sessao: Session, marcas: MarcasAbertura) -> None` (upsert da linha 1)
  - `def numeros_com_evento_desde(sessao: Session, desde: datetime, evento: EventoHistorico) -> set[str]`
  - `def fotos_das_ultimas_visitas(sessao: Session) -> dict[str, tuple[str, ...]]`: por número, as fotos da última visita `ok` que as leu (a mesma regra de `fotos_da_ultima_visita`, numa consulta só).

- [ ] **Step 1: Write the failing tests:** `test_sem_abertura_le_none`; `test_grava_e_le_as_marcas` (gravar duas vezes deixa uma linha só, com os valores da segunda); `test_numeros_com_evento_desde_separa_entrou_de_voltou` (coleta com `_coletar_arquivo` de `tests/fabricas.py`: um entra; numa segunda coleta um sai; na terceira volta; `ENTROU` e `VOLTOU` devolvem conjuntos diferentes, e o filtro `desde` corta o que veio antes); `test_fotos_das_ultimas_visitas_bate_com_a_de_um_imovel` (duas visitas `ok` com fotos diferentes: vale a mais nova, igual a `fotos_da_ultima_visita`).
- [ ] **Step 2: Run** `uv run python -m pytest tests/adapters/banco/test_aberturas.py -v` → FAIL.
- [ ] **Step 3: Implement** a migração `0017` (`down_revision = "0016"`), o modelo e as funções.
- [ ] **Step 4: Run** → PASS; `uv run python -m alembic upgrade head` no banco de desenvolvimento sem erro.
- [ ] **Step 5: Commit** `feat: store radar openings and read history events by type`

---

### Task 3: serviço e rotas do início

**Files:**
- Create: `backend/src/radar/servicos/inicio.py`
- Modify: `backend/src/radar/api/esquemas.py`, `backend/src/radar/api/montagem.py`, `backend/src/radar/api/app.py`
- Test: `backend/tests/api/test_inicio_api.py`, mais um caso em `backend/tests/api/test_imoveis.py`

**Interfaces:**
- Consumes: Task 1 e Task 2; `avaliar_com_estado`, `quedas_de_preco`, `_exigir_configuracao` (padrão do `app.py`).
- Produces:
  - `servicos/inicio.py`:
    - `@dataclass(frozen=True) class Inicio`: `desde: datetime`, `melhores: list[ImovelAvaliado]`, `novidades: list[ImovelAvaliado]` (fora os que estão em `melhores`, na ordem de `melhores()` para elegíveis e depois os outros por número), `marcas: dict[str, Novidade]`, `fotos: dict[str, tuple[str, ...]]`.
    - `def abrir_radar(sessao: Session, configuracao: Configuracao, agora: datetime) -> Inicio`: registra a abertura (`registrar_abertura` + `gravar_marcas_abertura`) e calcula contra `marcas.desde`.
    - `def novidades_atuais(sessao: Session, avaliados: Sequence[ImovelAvaliado], agora: datetime) -> dict[str, Novidade]`: contra o `desde` gravado, **sem** registrar (sem marcas: últimas 24 h).
    - `def contar_oportunidades(sessao: Session, configuracao: Configuracao, agora: datetime) -> list[ImovelAvaliado]`: oportunidades novas contra `marcas.ultima` (sem marcas: últimas 24 h).
  - `esquemas.py`: `ImovelSaida` ganha `novidade: TipoNovidade | None = None`, `queda_percentual: str | None = None`, `fotos: list[str] = []`. Novos: `InicioSaida(desde: datetime, melhores: list[ImovelSaida], novidades: list[ImovelSaida])`, `MelhorOportunidadeSaida(cidade: str, uf: str, sobra: str)`, `ContagemSaida(oportunidades_novas: int, melhor: MelhorOportunidadeSaida | None)`.
  - `montagem.py`: `montar_item(item, regras, novidade: Novidade | None = None, fotos: Sequence[str] = ())`. `montar_detalhe` passa a pôr `fotos` e `novidade` pelo `montar_item` e tira o seu próprio `fotos=` (senão o argumento repete).
  - Rotas: `POST /inicio` → `InicioSaida`; `GET /inicio/contagem` → `ContagemSaida`. As duas exigem token e dão 409 sem configuração (mesmo texto das rotas de imóveis). `GET /imoveis` e `GET /imoveis/{numero}` passam a preencher `novidade` e `queda_percentual` com `novidades_atuais`, e a lista também preenche `fotos`.

- [ ] **Step 1: Write the failing tests** (padrão de `test_imoveis.py`: `_preparar`, `_cliente`, `AUTH`; o `agora` das rotas vem de `datetime.now(UTC)`, então grave as marcas direto com `gravar_marcas_abertura` quando o teste precisar de uma janela conhecida):
  - `test_inicio_exige_token_e_configuracao` (401 sem token; 409 sem configuração, nas duas rotas).
  - `test_inicio_traz_os_melhores_pela_sobra_e_as_novidades` (duas linhas no CSV com sobras diferentes; `melhores` na ordem certa; quem entrou aparece com `novidade == "novo"`; quem está em `melhores` não se repete em `novidades`).
  - `test_reabrir_antes_de_30_minutos_mantem_as_novidades` (dois `POST /inicio` seguidos devolvem as mesmas `novidades` e o mesmo `desde`).
  - `test_contagem_zera_depois_de_abrir` (`GET /inicio/contagem` antes: `oportunidades_novas >= 1` e `melhor` com cidade, UF e sobra; depois de `POST /inicio`: `0` e `melhor is None`).
  - `test_contagem_nao_registra_abertura` (dois `GET` seguidos dão o mesmo número).
  - Em `test_imoveis.py`: `test_lista_traz_novidade_e_fotos` (item novo com `novidade == "novo"`; item visitado com fotos traz `fotos`; o detalhe continua com as mesmas `fotos` de antes).
- [ ] **Step 2: Run** `uv run python -m pytest tests/api/test_inicio_api.py tests/api/test_imoveis.py -v` → os novos FAIL.
- [ ] **Step 3: Implement** serviço, esquemas, montagem e rotas.
- [ ] **Step 4: Run** a suíte inteira do backend com ruff, format e mypy → PASS.
- [ ] **Step 5: Commit** `feat: home endpoint with best picks, news and opportunity count`

---

### Task 4: tokens verdes, marca e tipos da página

**Files:**
- Modify: `extension/src/radar/index.css`, `extension/src/radar/App.tsx`, `extension/src/radar/api.ts`, `extension/src/radar/formato.ts`, `extension/tests/radar/apiFalsa.ts`, `extension/tests/radar/dados.ts`
- Test: `extension/tests/radar/formato.test.ts`, `extension/tests/radar/api.test.ts`, `extension/tests/radar/App.test.tsx`

**Interfaces:**
- Produces:
  - CSS: `--marca`, `--marca-forte`, `--marca-suave`, `--marca-texto` em `:root` (valores `oklch` próximos de `#059669`, `#064e3b`, `#d1fae5`, `#065f46`) e `--color-marca`, `--color-marca-forte`, `--color-marca-suave`, `--color-marca-texto` no `@theme inline` (classes `bg-marca`, `text-marca-texto` etc.). O comentário do topo passa a dizer que verde é marca e oportunidade, e vermelho só risco.
  - `api.ts`: `type TipoNovidade = "novo" | "voltou" | "caiu"`; `ItemImovel` ganha `novidade: TipoNovidade | null`, `queda_percentual: string | null`, `fotos: string[]` (o `DetalheImovel` já tinha `fotos`); `interface Inicio { desde: string; melhores: ItemImovel[]; novidades: ItemImovel[] }`; `ApiPagina.abrirInicio(): Promise<Inicio>` (faz `POST /inicio`).
  - `formato.ts`: `formatarReaisCurto(valor: string): string` (`Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", notation: "compact", maximumFractionDigits: 0 })`: `"38400.00"` → `"R$ 38 mil"`; abaixo de mil, igual a `formatarReais`) e `rotuloDesconto(desconto: string, descontoReal: string | null): string` (`"desconto real 52,00%"` com valor real; senão `"48,00% abaixo da avaliação"`).
  - `App.tsx` (`Moldura`): a marca vira "Radar" seguido de um ponto verde (`text-marca`); o nome acessível continua "Radar de Leilões" (`aria-label`), para o e2e e o leitor de tela.
  - `apiFalsa` aceita `inicio?: Inicio` (padrão: `{ desde: "2026-12-14T10:00:00Z", melhores: [], novidades: [] }`); `dados.ts` ganha os campos novos em `ITEM` (`novidade: null`, `queda_percentual: null`, `fotos: []`).

- [ ] **Step 1: Write the failing tests:** em `formato.test.ts`, `formatarReaisCurto("38400.00") === "R$ 38 mil"` (compare normalizando o espaço fino ` `), `formatarReaisCurto("700.00") === formatarReais("700.00")`, e `rotuloDesconto` nos dois casos. Em `api.test.ts`, `abrirInicio` faz `POST` em `/inicio` com o token. Em `App.test.tsx`, o cabeçalho tem a marca com nome acessível "Radar de Leilões".
- [ ] **Step 2: Run** `npm test` → os novos FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `npm test`, `npm run typecheck`, `npm run lint` → PASS.
- [ ] **Step 5: Commit** `feat: green brand tokens and home types in the Radar page`

---

### Task 5: tela inicial nova (melhores, novidades, todos os imóveis)

**Files:**
- Create: `extension/src/radar/inicio.tsx` (componentes `SeloNovidade`, `CartaoDestaque`, `CartaoNovidade`, `Destaques`)
- Modify: `extension/src/radar/telas/Lista.tsx`, `extension/src/radar/App.tsx` (avisar o worker)
- Test: `extension/tests/radar/Inicio.test.tsx`, `extension/tests/radar/Lista.test.tsx`

**Interfaces:**
- Consumes: Task 4 (`abrirInicio`, `formatarReaisCurto`, `rotuloDesconto`, tokens).
- Produces:
  - `SeloNovidade({ item })`: "NOVO" (`bg-marca text-white`), "voltou" (verde suave) ou "▼ caiu 12,00%" (verde suave, com `formatarPercentual(queda_percentual)`); nada quando `novidade === null`.
  - `CartaoDestaque({ item, posicao, grande })`: gradiente `from-marca-forte to-marca`, texto branco; "Nº {posicao}"; **sobra em destaque** (`formatarReaisCurto(sobra)` e embaixo "de sobra no seu caixa"); `formatarCidade` e bairro; linha com preço (`formatarReais`), `rotuloDesconto` e nota (`formatarPontos`; "sem nota" quando `null`); `SeloNovidade`; a primeira foto (`linkSeguro`) como miniatura só quando existe. O cartão inteiro é um link para `hashDe({ tela: "imovel", numero })`. Entrada suave com `motion-safe:` (Tailwind), nada com `prefers-reduced-motion`.
  - `CartaoNovidade({ item })`: cartão branco menor, a mesma sobra em destaque, `SeloNovidade`, e o selo vermelho "red flag" quando `red_flags.length > 0`.
  - `Destaques({ inicio })`: seção "Os melhores agora" (o nº 1 com `grande`, ocupando duas linhas da grade, e o 2 e o 3 ao lado). Sem melhores: "Nenhum imóvel passou em tudo agora." Depois a seção "Novidades" com "desde a sua última visita, em {formatarData(desde)}", e sem novidade: "Nada novo desde {formatarData(desde)}."
  - `Lista`: na montagem chama `api.abrirInicio()` uma vez e, quando a promessa resolve, `avisarWorker()` (`chrome.runtime.sendMessage({ tipo: "contagem" })`, embrulhado em `try` e ignorado fora da extensão; injetável por prop `aoAbrir?: () => void` para os testes). Mostra `Destaques` só na aba "Todos" e com "só acompanhados" desligado. Abaixo, a seção "Todos os imóveis" com as abas, o switch e o botão de e-mail de hoje. A tabela vira linhas compactas mais apagadas, com o mesmo conteúdo de hoje (cidade – UF, bairro · modalidade, número, preço com aviso, caixa, sobra com "cabe só pela folga", desconto com aviso, nota, selo de estado, red flags, motivos, alertas, informativos). Os testes atuais que procuram `closest("tr")` e `columnheader` podem continuar com uma tabela ou passar a usar `role="row"` e `role="columnheader"`, desde que as mesmas informações e o vermelho só no risco continuem testados.
  - Se `abrirInicio` falhar, a lista de baixo continua funcionando e o topo mostra o erro de forma discreta, sem vermelho (não é risco).

- [ ] **Step 1: Write the failing tests** (`Inicio.test.tsx`):
  - `"os melhores mostram a sobra grande e o nº 1 primeiro"`: três itens; a ordem dos "Nº" é 1, 2, 3; o nº 1 mostra "R$ 38 mil" e "de sobra no seu caixa".
  - `"selo de novidade: novo, voltou e caiu com o percentual"`.
  - `"desconto real aparece quando há valor de mercado; senão, abaixo da avaliação"`.
  - `"sem foto não há imagem; com foto, a miniatura"`: `queryByRole("img")` nulo / presente.
  - `"sem melhores e sem novidades mostra as frases calmas"`.
  - `"novidade com red flag mostra o selo vermelho, e nada mais é vermelho no topo"`: só o selo de red flag tem `text-destructive` ou `border-destructive`.
  - Em `Lista.test.tsx`: `"abre o início uma vez e avisa o worker"` (`abrirInicio` chamado 1 vez; `aoAbrir` chamado depois); `"destaques somem nas outras abas e no só acompanhados"`; `"a lista de baixo continua quando o início falha"`.
- [ ] **Step 2: Run** `npm test` → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `npm test`, `npm run typecheck`, `npm run lint` → PASS.
- [ ] **Step 5: Commit** `feat: home screen with best picks and news`

---

### Task 6: número no ícone da extensão

**Files:**
- Create: `extension/src/contagem.ts`
- Modify: `extension/src/api.ts` (`ApiRadar.contarOportunidades`), `extension/src/worker.ts`, `extension/public/manifest.json`
- Test: `extension/tests/contagem.test.ts`, `extension/tests/manifesto.test.ts`, `extension/tests/api.test.ts`

**Interfaces:**
- Produces:
  - `api.ts`: `interface Contagem { oportunidades_novas: number; melhor: { cidade: string; uf: string; sobra: string } | null }`; `ApiRadar.contarOportunidades(): Promise<Contagem>` (`GET /inicio/contagem`).
  - `contagem.ts`:
    - `interface Badge { lerTexto(): Promise<string>; porTexto(t: string): Promise<void>; porCor(c: string): Promise<void> }` e `badgeDoChrome(): Badge` (`chrome.action.getBadgeText({})`, `setBadgeText`, `setBadgeBackgroundColor`).
    - `COR_BADGE = "#059669"`, `ALARME_CONTAGEM = "contagem"`, `MINUTOS_CONTAGEM = 30`.
    - `async function atualizarContagem(api: Pick<ApiRadar, "contarOportunidades">, badge: Badge): Promise<void>`: se o texto atual é `"!"`, não faz nada; senão consulta. Com `n > 0`: cor verde e texto `String(n)`. Com `0`: texto `""`. Erro (servidor fora, 401, 409): texto `""`, sem lançar.
  - `worker.ts`: no topo, `chrome.alarms.create(ALARME_CONTAGEM, { periodInMinutes: MINUTOS_CONTAGEM })` e um ouvinte de `chrome.alarms.onAlarm` para esse nome. O ouvinte de mensagens trata `{ tipo: "contagem" }`. Chama `atualizarContagem` ao subir, no alarme, na mensagem e no fim de uma rodada que **não** terminou em desafio. O `setBadgeText({ text: "" })` do começo da rodada continua: é ele que tira o "!".
  - `manifest.json`: `"alarms"` em `permissions`.

- [ ] **Step 1: Write the failing tests** (`contagem.test.ts`, com um `Badge` falso em memória):
  - `"põe o número em verde quando há oportunidades"` → texto `"3"`, cor `"#059669"`.
  - `"zero limpa o badge"` → texto `""`.
  - `"o ! do desafio vence: nem consulta a API"` → `contarOportunidades` não chamado, texto continua `"!"`.
  - `"servidor fora do ar deixa o badge vazio sem lançar"`.
  - Em `manifesto.test.ts`: `"pede a permissão de alarmes"`. Em `api.test.ts`: `contarOportunidades` faz `GET /inicio/contagem` com o token.
- [ ] **Step 2: Run** `npm test` → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `npm test`, `npm run typecheck`, `npm run lint` → PASS.
- [ ] **Step 5: Commit** `feat: opportunity count on the extension icon`

---

### Task 7: fechamento (docs, e2e e conferência)

**Files:**
- Modify: `AGENTS.md`, `.gitignore`, `extension/README.md` (se citar a tela da lista), `extension/e2e/extensao.spec.ts` (só se algum texto procurado mudou)

- [ ] **Step 1:** No `AGENTS.md`, troque "A página do Radar usa shadcn/ui no tema neutro. Vermelho só para risco…" por "A página do Radar usa shadcn/ui no tema neutro, com verde como cor da marca e da oportunidade (tokens `--marca*` no `index.css`). Vermelho só para risco…" (mantenha o resto da frase). Acrescente nos comandos `POST /inicio` (registra a abertura do Radar; novidades contra a abertura anterior, que só muda depois de 30 minutos) e `GET /inicio/contagem` (o número do ícone; só lê).
- [ ] **Step 2:** Acrescente `.superpowers/` ao `.gitignore`.
- [ ] **Step 3: Run** em `extension/`: `npm run test:e2e` → PASS (o Radar sem servidor continua avisando que ele está fora do ar; popup e Radar continuam com o aviso de triagem).
- [ ] **Step 4: Run** tudo de novo: backend (`pytest`, `ruff check`, `ruff format --check`, `mypy`) e extensão (`npm test`, `typecheck`, `lint`) → PASS.
- [ ] **Step 5: Conferência manual:** `docker compose up -d`, `uv run python -m radar api`, `npm run build`, recarregar a extensão no Chrome, abrir o Radar: os melhores e as novidades aparecem; recarregar não apaga as novidades; o ícone mostra o número e zera depois de abrir. Anote o que viu no PR.
- [ ] **Step 6: Commit** `docs: green brand and home endpoints in AGENTS`
