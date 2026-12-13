# Plano 3: caixa necessário completo, perfis e switches — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A etapa 1 passa a ter perfis (Conservador, Equilibrado e Agressivo), um switch por regra, a folga do Agressivo e os achados só informativos. As preferências saem do TOML e vão para o banco, e o CI roda lint, tipos e testes a cada push.

**Architecture:** O `core` ganha `regras.py` (regras, perfis e a configuração delas), `achados.py` (resultado de cada regra e de onde veio), `descricao.py` (lê áreas, vagas e fração ideal da descrição do CSV) e `estado.py` (estados do imóvel na etapa 1). `aplicar_etapa1` passa a receber a configuração das regras. Uma tabela de uma linha só, `configuracao`, guarda preferências, custos e regras. `servicos/avaliacao.py` junta "ler os ativos do banco" com "aplicar a etapa 1", e é o que a CLI usa (e mais tarde o MCP e a API).

**Tech Stack:** o dos planos 1 e 2, mais GitHub Actions e `pre-commit`.

**Spec:** `docs/superpowers/specs/2026-12-12-radar-leiloes-design.md` (seções 8.1, 8.2, 8.3, 8.5, 13 "GitHub Actions" e 15, item 3). **Depende do plano 2** (banco, `imoveis_ativos`, `ultima_versao`, fixture `fabrica`).

## Decisões deste plano (o usuário confirma ao revisar)

1. **O perfil é um ponto de partida.** Escolher um perfil grava o conjunto de regras ligadas e a folga daquele perfil. Mexer num switch depois não troca o nome do perfil gravado; a tela só mostra "(alterado)" quando as regras não batem mais com o perfil.
2. **A folga é um número próprio** (`folga_caixa_percentual`): 10 no Agressivo e 0 nos outros. Assim a regra do caixa não precisa saber o nome do perfil.
3. **Regras da etapa 2 já existem nos switches** (gravame, condomínio e tributos, ocupado), mas só são avaliadas a partir dos planos 5 e 6. A regra "matrícula indisponível" também espera o plano 6. Até lá elas não eliminam ninguém.
4. **Estados calculados na hora da leitura, nunca gravados.** Mudar preferências, perfil ou switch recalcula tudo sem nova coleta (spec 8.5). A lista do RS tem cerca de 1.300 imóveis, então isso é barato.
5. **`preferencias.toml` vira só um arquivo de importação:** `radar configurar` (em `backend/`; `--arquivo` é opcional e o padrão é `preferencias.toml`) grava preferências e custos no banco. `radar funil --config` continua aceitando o TOML para testar sem mexer no banco.
6. **CI no GitHub Actions entra aqui** (spec, seção 13), com um Postgres de serviço para os testes de banco do plano 2.

## Global Constraints

- Tudo do plano 2 continua valendo (TDD, `Decimal`, UTC, nomes em português, comandos `uv run python -m ...`, banco de teste `*_teste`).
- Valores das regras copiados da spec 8.3:

| Regra (`Regra`) | Conservador | Equilibrado | Agressivo |
|---|---|---|---|
| `nao_aceita_financiamento` | ligada | desligada | desligada |
| `gravame` | ligada | ligada | desligada |
| `condominio_tributos` | ligada | desligada | desligada |
| `fracao_ideal` | ligada | ligada | desligada |
| `matricula_indisponivel` | ligada | ligada | desligada |
| `ocupado` | ligada | ligada | desligada |

- Folga do caixa: Agressivo 10%, os outros 0%. O que só cabe por causa da folga aparece em vermelho, com "cabe só pela folga".
- Regra ligada que acha algo tira o imóvel do funil. Regra desligada que acha algo continua visível como **alerta**, em vermelho.
- `nao_aceita_financiamento` só acha algo quando `preferencias.financiar` é verdadeiro e o imóvel não aceita financiamento.
- Achados só informativos nunca eliminam: modalidade Venda Online ("modalidade com disputa"), área privativa menor que `area_minima_m2` (padrão 30) e vaga não informada ("vaga não informada: confirme se existe e se tem matrícula própria").
- Leilão SFI: o preço aparece rotulado "lance mínimo", com o aviso de que o lance final pode ser maior (o plano 1 já mostra o aviso; agora o rótulo também vai na coluna).
- Parâmetros configuráveis aparecem como "parâmetro seu", nunca como dado do imóvel.
- `radar.core` continua só com a biblioteca padrão.

## Review Focus

1. **Descrição do CSV sem área ou com área zerada** (`0.00 de área privativa`, comum em terreno e casa): área desconhecida não vira "área pequena"; zero é tratado como "não informado". Teste na Tarefa 2.
2. **Usuário que não financia:** `nao_aceita_financiamento` nunca acha nada, mesmo ligada, e o caixa usa o preço à vista. Teste na Tarefa 3.
3. **Imóvel que cabe só pela folga no Agressivo, e o mesmo imóvel no Conservador:** no Agressivo passa e fica marcado `so_pela_folga`; no Conservador sai pelo motivo `caixa`. Teste na Tarefa 3.
4. **Banco sem configuração** (primeira execução depois do plano 3): `funil` e `configuracao` dizem para rodar `uv run python -m radar configurar` (em `backend/`), com código 1 e sem traceback. Teste na Tarefa 5.
5. **Nome de perfil ou de regra digitado errado** (`radar perfil agresivo`, `radar regra gravames --ligar`): erro que lista os nomes válidos, com código 1. Teste na Tarefa 5.

---

## Estrutura de arquivos

```
.github/workflows/backend.yml        # ruff, format, mypy e pytest com Postgres de serviço
.pre-commit-config.yaml              # ruff e ruff-format
backend/
  migrations/versions/0002_configuracao.py
  src/radar/
    core/regras.py                   # Regra, Perfil, ConfiguracaoRegras, REGRAS_POR_PERFIL, FOLGA_POR_PERFIL, aplicar_perfil
    core/achados.py                  # ResultadoRegra, Fonte, Achado, Informativo, combinar
    core/descricao.py                # Descricao, ler_descricao
    core/estado.py                   # EstadoImovel, estado_etapa1
    core/configuracao.py             # Configuracao
    core/funil.py                    # (muda) aplicar_etapa1 com regras, achados e folga
    adapters/banco/modelos.py        # (muda) ConfiguracaoModelo
    adapters/banco/repositorio.py    # (muda) ler_configuracao, gravar_configuracao
    servicos/avaliacao.py            # avaliar_ativos
    cli/main.py                      # (muda) configurar, perfil, regra, configuracao; funil com regras
  tests/core/{test_regras.py, test_descricao.py, test_achados.py, test_funil.py (muda), test_estado.py}
  tests/adapters/banco/test_configuracao_banco.py
  tests/servicos/test_avaliacao.py
  tests/cli/test_configuracao_cli.py
```

---

### Task 1: CI e pre-commit

**Files:**
- Create: `.github/workflows/backend.yml`, `.pre-commit-config.yaml`
- Modify: `backend/pyproject.toml` (grupo dev: `pre-commit`), `AGENTS.md`

- [ ] **Step 1: Escrever o workflow**

`backend.yml`: dispara em `push` e `pull_request`; `runs-on: ubuntu-latest`; `defaults.run.working-directory: backend`; serviço `postgres:18` com `POSTGRES_USER: radar`, `POSTGRES_PASSWORD: radar-ci`, `POSTGRES_DB: radar_teste`, porta 5432 e health check `pg_isready`; `astral-sh/setup-uv` com cache; passos `uv sync --locked`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src tests`, `uv run pytest`. Variáveis do job: `RADAR_DATABASE_URL` e `RADAR_DATABASE_URL_TESTE`, as duas `postgresql+pg8000://radar:radar-ci@localhost:5432/radar_teste` (driver pg8000, ver plano 2) (a senha do CI não é segredo: o banco só existe dentro do job).

- [ ] **Step 2: Escrever o pre-commit**

`.pre-commit-config.yaml` com o repositório `astral-sh/ruff-pre-commit` (hooks `ruff` com `--fix` e `ruff-format`, `files: ^backend/`). Rode `uv add --dev pre-commit` e `uv run pre-commit install` (este último na raiz).

- [ ] **Step 3: Verificar**

Run: `uv run pre-commit run --all-files`
Expected: `Passed` nos dois hooks.
O workflow só roda depois do push; o push fica para quando o usuário pedir. Escreva no resumo da tarefa que o CI ainda não foi visto rodando.

- [ ] **Step 4: Commit**

Em `AGENTS.md`, tire `pre-commit` e CI do TODO e descreva os dois em uma linha cada.
```bash
git add .github .pre-commit-config.yaml backend/pyproject.toml backend/uv.lock AGENTS.md
git commit -m "ci: backend lint, types and tests on GitHub Actions; pre-commit with ruff"
```

---

### Task 2: Regras, perfis, achados e leitura da descrição (core)

**Files:**
- Create: `backend/src/radar/core/{regras.py, achados.py, descricao.py}`
- Test: `backend/tests/core/{test_regras.py, test_achados.py, test_descricao.py}`

**Interfaces:**
- Produces (`regras.py`):
  - `class Regra(StrEnum)`: `NAO_ACEITA_FINANCIAMENTO = "nao_aceita_financiamento"`, `GRAVAME = "gravame"`, `CONDOMINIO_TRIBUTOS = "condominio_tributos"`, `FRACAO_IDEAL = "fracao_ideal"`, `MATRICULA_INDISPONIVEL = "matricula_indisponivel"`, `OCUPADO = "ocupado"`
  - `class Perfil(StrEnum)`: `CONSERVADOR = "conservador"`, `EQUILIBRADO = "equilibrado"`, `AGRESSIVO = "agressivo"`
  - `REGRAS_POR_PERFIL: Mapping[Perfil, frozenset[Regra]]` e `FOLGA_POR_PERFIL: Mapping[Perfil, Decimal]` (tabela das Global Constraints)
  - `@dataclass(frozen=True) class ConfiguracaoRegras`: `perfil: Perfil`, `ligadas: frozenset[Regra]`, `folga_caixa_percentual: Decimal`, `area_minima_m2: Decimal`; propriedade `alterado -> bool` (as ligadas ou a folga diferem do perfil)
  - `aplicar_perfil(perfil: Perfil, area_minima_m2: Decimal = Decimal(30)) -> ConfiguracaoRegras`
- Produces (`achados.py`):
  - `class ResultadoRegra(StrEnum)`: `PASSOU = "passou"`, `NAO_VERIFICADO = "nao_verificado"`, `ACHOU = "achou"` (nessa ordem de gravidade)
  - `class Fonte(StrEnum)`: `CSV = "descrição do CSV"`, `PAGINA = "página da Caixa"`, `DOWNLOAD = "download da matrícula"`, `MATRICULA_IA = "matrícula, lida por IA"`, `EDITAL_IA = "edital, lido por IA"`, `ANOTACAO = "anotação sua"`
  - `@dataclass(frozen=True) class Achado`: `regra: Regra`, `resultado: ResultadoRegra`, `fonte: Fonte`, `nota: str | None = None`
  - `class Informativo(StrEnum)`: `DISPUTA = "modalidade com disputa"`, `AREA_PEQUENA = "área pequena"`, `VAGA_NAO_INFORMADA = "vaga não informada: confirme se existe e se tem matrícula própria"`
  - `combinar(achados: Iterable[Achado]) -> dict[Regra, Achado]` — por regra, fica o mais grave (achou > não verificado > passou); no empate, o primeiro
- Produces (`descricao.py`):
  - `@dataclass(frozen=True) class Descricao`: `tipo: str | None`, `area_total: Decimal | None`, `area_privativa: Decimal | None`, `quartos: int | None`, `vagas: int | None`, `menciona_fracao: bool`
  - `ler_descricao(texto: str) -> Descricao`

- [ ] **Step 1: Escrever os testes que falham**

```python
# test_regras.py
def test_tabela_dos_perfis():
    assert REGRAS_POR_PERFIL[Perfil.CONSERVADOR] == frozenset(Regra)
    assert REGRAS_POR_PERFIL[Perfil.EQUILIBRADO] == {Regra.GRAVAME, Regra.FRACAO_IDEAL,
                                                     Regra.MATRICULA_INDISPONIVEL, Regra.OCUPADO}
    assert REGRAS_POR_PERFIL[Perfil.AGRESSIVO] == frozenset()
    assert FOLGA_POR_PERFIL == {Perfil.CONSERVADOR: 0, Perfil.EQUILIBRADO: 0, Perfil.AGRESSIVO: 10}

def test_mexer_num_switch_marca_alterado():
    cfg = aplicar_perfil(Perfil.EQUILIBRADO)
    assert not cfg.alterado
    assert replace(cfg, ligadas=cfg.ligadas - {Regra.GRAVAME}).alterado

# test_achados.py
def test_combinar_fica_o_mais_grave():
    passou = Achado(Regra.GRAVAME, ResultadoRegra.PASSOU, Fonte.PAGINA)
    achou = Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.MATRICULA_IA)
    nv = Achado(Regra.CONDOMINIO_TRIBUTOS, ResultadoRegra.NAO_VERIFICADO, Fonte.PAGINA)
    assert combinar([passou, achou, nv]) == {Regra.GRAVAME: achou, Regra.CONDOMINIO_TRIBUTOS: nv}

# test_descricao.py
def test_le_apartamento_completo():
    d = ler_descricao("Apartamento, 50.00 de área total, 45.00 de área privativa, "
                      "0.00 de área do terreno, 2 qto(s), 1 vaga(s) de garagem.")
    assert d == Descricao("Apartamento", Decimal("50.00"), Decimal("45.00"), 2, 1, False)

def test_area_zero_e_ausencias_viram_none():
    d = ler_descricao("Casa, 0.00 de área total, 0.00 de área privativa, 120.00 de área do terreno.")
    assert (d.area_total, d.area_privativa, d.quartos, d.vagas) == (None, None, None, None)

@pytest.mark.parametrize("trecho", ["Fração ideal de 50%", "NUA PROPRIEDADE", "venda de direitos aquisitivos"])
def test_menciona_fracao(trecho):
    assert ler_descricao(f"Apartamento, {trecho}.").menciona_fracao
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run python -m pytest tests/core/test_regras.py tests/core/test_achados.py tests/core/test_descricao.py -v`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implementar**

`ler_descricao` usa expressões regulares sobre `normalizar_texto(texto)`: `(\d+(?:\.\d+)?) de area total`, `... de area privativa`, `(\d+) qto`, `(\d+) vaga`. O tipo é o trecho antes da primeira vírgula, sem espaços nas pontas. `menciona_fracao` procura `fracao ideal`, `nua propriedade`, `venda de direitos`, `direitos aquisitivos` e `cessao de direitos`.

- [ ] **Step 4: Rodar e ver passar; commit**

Run: `uv run python -m pytest tests/core -v` → PASS.
```bash
git add backend/src/radar/core backend/tests/core
git commit -m "feat(core): rules, investor profiles, findings and CSV description parser"
```

---

### Task 3: Etapa 1 com switches, folga e informativos (core)

**Files:**
- Create: `backend/src/radar/core/estado.py`, `backend/src/radar/core/configuracao.py`
- Modify: `backend/src/radar/core/funil.py`, `backend/tests/fabricas.py` (fábrica `regras(**campos)`, padrão `aplicar_perfil(Perfil.CONSERVADOR)`), `backend/tests/core/test_funil.py`
- Test: `backend/tests/core/test_estado.py`

**Interfaces:**
- Consumes: Task 2
- Produces:
  - `Motivo = MotivoReprovacao | Regra` (alias em `funil.py`)
  - `ResultadoEtapa1` ganha `achados: tuple[Achado, ...]`, `informativos: tuple[Informativo, ...]` e `so_pela_folga: bool`; `motivos` passa a ser `tuple[Motivo, ...]`
  - `aplicar_etapa1(imoveis: Iterable[Imovel], preferencias: Preferencias, custos: ParametrosCusto, regras: ConfiguracaoRegras) -> list[ResultadoEtapa1]`
  - `@dataclass(frozen=True) class Configuracao`: `preferencias: Preferencias`, `custos: ParametrosCusto`, `regras: ConfiguracaoRegras`
  - `class EstadoImovel(StrEnum)`: `FORA_DO_FUNIL = "fora_do_funil"`, `CABE_NO_CAIXA = "cabe_no_caixa"`, `VERIFICADO = "verificado"`, `RED_FLAG = "red_flag"`, `NAO_VERIFICADO = "nao_verificado"`, `SAIU_DA_LISTA = "saiu_da_lista"` (os três do meio só passam a ser usados no plano 5)
  - `estado_etapa1(resultado: ResultadoEtapa1, saiu_da_lista: bool) -> EstadoImovel`

Regras avaliadas aqui:
- `nao_aceita_financiamento`, fonte `CSV`: `ACHOU` se o usuário financia e o imóvel não aceita; senão `PASSOU`.
- `fracao_ideal`, fonte `CSV`: `ACHOU` se `menciona_fracao`; senão nenhum achado (o silêncio do CSV não prova nada; a página decide no plano 5).
- Regra ligada com `ACHOU` → a `Regra` entra em `motivos`. Desligada → só fica em `achados`.
- Caixa: com folga, o limite é `caixa_disponivel × (1 + folga/100)`. Passou no limite com folga, mas não no sem folga → `so_pela_folga = True`. `sobra` continua sendo calculada sobre o caixa sem folga (fica negativa, e é isso que a tela pinta de vermelho).

- [ ] **Step 1: Escrever os testes que falham** (acrescente a `test_funil.py`; os testes antigos ganham `regras()` como 4º argumento)

```python
def test_regra_ligada_tira_desligada_vira_alerta():
    im = imovel(aceita_financiamento=False, preco=Decimal("50000"), avaliacao=Decimal("60000"))
    ligada = aplicar_etapa1([im], preferencias(), custos(), regras())[0]
    desligada = aplicar_etapa1([im], preferencias(), custos(), regras(ligadas=frozenset()))[0]
    assert Regra.NAO_ACEITA_FINANCIAMENTO in ligada.motivos
    assert Regra.NAO_ACEITA_FINANCIAMENTO not in desligada.motivos
    assert Achado(Regra.NAO_ACEITA_FINANCIAMENTO, ResultadoRegra.ACHOU, Fonte.CSV) in desligada.achados

def test_quem_nao_financia_nunca_acha_financiamento():
    im = imovel(aceita_financiamento=False)
    r = aplicar_etapa1([im], preferencias(financiar=False, caixa_disponivel=Decimal("300000")), custos(), regras())[0]
    assert r.passou

def test_folga_do_agressivo():
    # caixa necessário do imóvel padrão = 60.300,00 (teste do plano 1); 56.000 × 1,10 = 61.600
    prefs = preferencias(caixa_disponivel=Decimal("56000"))
    agressivo = aplicar_etapa1([imovel()], prefs, custos(), aplicar_perfil(Perfil.AGRESSIVO))[0]
    conservador = aplicar_etapa1([imovel()], prefs, custos(), regras())[0]
    assert agressivo.passou and agressivo.so_pela_folga and agressivo.sobra == Decimal("-4300.00")
    assert conservador.motivos == (MotivoReprovacao.CAIXA,)

def test_informativos():
    im = imovel(modalidade=Modalidade.VENDA_ONLINE,
                descricao="Apartamento, 28.00 de área total, 25.00 de área privativa, 1 qto(s).")
    r = aplicar_etapa1([im], preferencias(), custos(), regras())[0]
    assert set(r.informativos) == {Informativo.DISPUTA, Informativo.AREA_PEQUENA, Informativo.VAGA_NAO_INFORMADA}

def test_fracao_ideal_da_descricao_tira_do_funil():
    im = imovel(descricao="Apartamento, fração ideal de 50%, 1 vaga(s) de garagem.")
    assert Regra.FRACAO_IDEAL in aplicar_etapa1([im], preferencias(), custos(), regras())[0].motivos

# test_estado.py
def test_estados_da_etapa1():
    passou = aplicar_etapa1([imovel()], preferencias(), custos(), regras())[0]
    fora = aplicar_etapa1([imovel(cidade="CANOAS")], preferencias(), custos(), regras())[0]
    assert estado_etapa1(passou, saiu_da_lista=False) == EstadoImovel.CABE_NO_CAIXA
    assert estado_etapa1(fora, saiu_da_lista=False) == EstadoImovel.FORA_DO_FUNIL
    assert estado_etapa1(passou, saiu_da_lista=True) == EstadoImovel.SAIU_DA_LISTA
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run python -m pytest tests/core -v`
Expected: FAIL (`aplicar_etapa1` com 3 argumentos; `estado` não existe).

- [ ] **Step 3: Implementar e atualizar quem chama `aplicar_etapa1`** (a CLI passa `aplicar_perfil(Perfil.CONSERVADOR)` até a Tarefa 5)

- [ ] **Step 4: Rodar tudo e ver passar; commit**

Run: `uv run python -m pytest -v` → PASS.
```bash
git add backend/src/radar backend/tests
git commit -m "feat(core): stage 1 with rule switches, aggressive cash slack and informative findings"
```

---

### Task 4: Configuração no banco e avaliação dos ativos

**Files:**
- Create: `backend/migrations/versions/0002_configuracao.py`, `backend/src/radar/servicos/avaliacao.py`
- Modify: `backend/src/radar/adapters/banco/{modelos.py, repositorio.py}`
- Test: `backend/tests/adapters/banco/test_configuracao_banco.py`, `backend/tests/servicos/test_avaliacao.py`

**Interfaces:**
- Consumes: `Configuracao`, `aplicar_etapa1`, `imoveis_ativos`, `ultima_versao` (plano 2)
- Produces:
  - Tabela `configuracao`: `id` Integer PK (sempre 1, com `CHECK (id = 1)`); as colunas de `Preferencias` (`cidades` em JSON, lista ordenada); as de `ParametrosCusto` (`itbi_por_cidade` em JSON, com os valores como texto, para não perder casas do `Decimal`); `perfil` String(20); `regras_ligadas` JSON (lista ordenada de `Regra`); `folga_caixa_percentual` e `area_minima_m2` Numeric livre; `atualizada_em` timestamptz
  - `ler_configuracao(sessao: Session) -> Configuracao | None`
  - `gravar_configuracao(sessao: Session, configuracao: Configuracao, agora: datetime) -> None` (insere ou substitui a linha 1)
  - `@dataclass(frozen=True) class Avaliacao`: `resultados: list[ResultadoEtapa1]`, `data_geracao: str | None`
  - `avaliar_ativos(sessao: Session, configuracao: Configuracao) -> Avaliacao | None` (`None` se não houver nenhuma versão no banco)

- [ ] **Step 1: Escrever os testes que falham**

```python
# test_configuracao_banco.py
def test_configuracao_volta_identica(fabrica):
    cfg = Configuracao(preferencias(), custos(itbi_por_cidade={"Porto Alegre": Decimal("2.5")}),
                       replace(aplicar_perfil(Perfil.AGRESSIVO), ligadas=frozenset({Regra.GRAVAME})))
    with fabrica.begin() as s:
        gravar_configuracao(s, cfg, T1)
    with fabrica() as s:
        assert ler_configuracao(s) == cfg

def test_gravar_de_novo_substitui(fabrica):
    with fabrica.begin() as s:
        gravar_configuracao(s, Configuracao(preferencias(), custos(), regras()), T1)
        gravar_configuracao(s, Configuracao(preferencias(caixa_disponivel=Decimal("1")), custos(), regras()), T1)
    with fabrica() as s:
        assert ler_configuracao(s).preferencias.caixa_disponivel == Decimal("1")

def test_banco_sem_configuracao(fabrica):
    with fabrica() as s:
        assert ler_configuracao(s) is None

# test_avaliacao.py
def test_avalia_so_os_ativos(fabrica, tmp_path):
    executar_coleta(fabrica, lambda: montar_csv(LINHA_OK), OrigemColeta.ARQUIVO, tmp_path, AGORA, HORA)
    with fabrica() as s:
        av = avaliar_ativos(s, Configuracao(preferencias(), custos(), regras()))
    assert av is not None and av.data_geracao == "11/12/2026"
    assert [r.imovel.numero for r in av.resultados] == ["1000000000001"]

def test_sem_coleta_devolve_none(fabrica):
    with fabrica() as s:
        assert avaliar_ativos(s, Configuracao(preferencias(), custos(), regras())) is None
```

O `ler_configuracao` monta `frozenset` e `Decimal` de volta; a igualdade de `Configuracao` compara os dataclasses, então `cidades` e `ligadas` precisam voltar como `frozenset`.

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run python -m pytest tests/adapters/banco/test_configuracao_banco.py tests/servicos/test_avaliacao.py -v`
Expected: FAIL (`ImportError`).

- [ ] **Step 3: Implementar modelo, migração (`--autogenerate --rev-id 0002`, revisada à mão para o `CHECK`), repositório e serviço**

- [ ] **Step 4: Rodar e ver passar; aplicar a migração; commit**

Run: `uv run python -m pytest -v` → PASS; `uv run python -m alembic upgrade head` → `0002`.
```bash
git add backend/migrations backend/src/radar backend/tests
git commit -m "feat: single-row configuration table and active-property evaluation service"
```

---

### Task 5: Comandos de configuração e `funil` com perfis

**Files:**
- Modify: `backend/src/radar/cli/main.py`, `backend/src/radar/cli/formato.py`, `backend/tests/cli/test_main.py`, `backend/README.md`, `AGENTS.md`
- Test: `backend/tests/cli/test_configuracao_cli.py`

**Interfaces:**
- Consumes: `carregar_configuracao` (TOML, plano 1), `ler_configuracao`, `gravar_configuracao`, `avaliar_ativos`, `aplicar_perfil`
- Produces (comandos):
  - `configurar --arquivo PATH`: lê o TOML e grava preferências e custos. As regras ficam como estão; na primeira vez, Conservador. Saída: `"Preferências e custos gravados no banco."`
  - `perfil NOME`: aplica o perfil (mantém `area_minima_m2`). Saída: `"Perfil agressivo aplicado: 0 regras ligadas, folga de 10%."`
  - `regra NOME (--ligar | --desligar)`: muda um switch. Saída: `"Regra gravame desligada (perfil equilibrado, alterado)."`
  - `configuracao`: mostra preferências, custos (rotulados "parâmetro seu"), perfil (com "(alterado)" quando for o caso), cada regra com "ligada"/"desligada", folga e área mínima.
  - `funil [--arquivo PATH] [--config PATH]`: sem `--arquivo`, lê os imóveis e a configuração do banco; com `--config`, troca só preferências e custos pelo TOML (as regras continuam as do banco, ou Conservador se o banco não tiver). Com `--arquivo`, não usa o banco nem a rede (como no plano 2): preferências e custos do TOML (`--config`, padrão `backend/preferencias.toml`) e regras do Conservador. Assim os testes com `--arquivo` não dependem do banco de uso. Novas colunas: "Alertas" (regras desligadas que acharam algo, em vermelho) e "Informativos". A sobra de quem `so_pela_folga` sai em vermelho com "cabe só pela folga". O preço de Leilão SFI sai como `"R$ 150.000,00 (lance mínimo)"`.

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_configurar_e_funil_usam_o_banco(fabrica, url_teste, tmp_path):
    arquivo, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    assert _invocar_banco(url_teste, "configurar", "--arquivo", config).exit_code == 0
    _invocar_banco(url_teste, "coletar", "--arquivo", arquivo, "--dados-dir", tmp_path)
    r = _invocar_banco(url_teste, "funil")
    assert r.exit_code == 0, r.output
    assert "1 de 1 imóveis passam" in r.output

def test_perfil_e_regra(fabrica, url_teste, tmp_path):
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    _invocar_banco(url_teste, "configurar", "--arquivo", config)
    assert "folga de 10%" in _invocar_banco(url_teste, "perfil", "agressivo").output
    r = _invocar_banco(url_teste, "regra", "gravame", "--ligar")
    assert r.exit_code == 0 and "alterado" in r.output
    assert "gravame: ligada" in _invocar_banco(url_teste, "configuracao").output

def test_nomes_errados_listam_os_validos(fabrica, url_teste, tmp_path):
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    _invocar_banco(url_teste, "configurar", "--arquivo", config)
    r = _invocar_banco(url_teste, "perfil", "agresivo")
    assert r.exit_code != 0 and "conservador" in r.output and "agressivo" in r.output
    r = _invocar_banco(url_teste, "regra", "gravames", "--ligar")
    assert r.exit_code != 0 and "condominio_tributos" in r.output

def test_sem_configuracao_explica(fabrica, url_teste):
    r = _invocar_banco(url_teste, "funil")
    assert r.exit_code == 1 and "radar configurar --arquivo" in r.output
```

`_invocar_banco(url_teste, *args)` vai para `tests/cli/__init__.py`: chama `runner.invoke(app, [str(a) for a in args], env=_env(url_teste))`. Use `Perfil` e `Regra` como tipo dos argumentos no Typer, para ele listar os valores válidos sozinho.

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run python -m pytest tests/cli -v`
Expected: FAIL (`No such command 'configurar'`).

- [ ] **Step 3: Implementar**

- [ ] **Step 4: Rodar tudo e ver passar**

Run: `uv run python -m pytest && uv run ruff check . && uv run ruff format --check . && uv run python -m mypy src tests` → tudo passa.

- [ ] **Step 5: Verificação real**

Run: `uv run python -m radar configurar --arquivo preferencias.toml`, `uv run python -m radar funil`, `uv run python -m radar perfil agressivo`, `uv run python -m radar funil`
Expected: o Agressivo lista o mesmo número de imóveis ou mais, e quem passa só pela folga aparece em vermelho.

- [ ] **Step 6: Documentar e commitar**

No `README.md` do backend e no `AGENTS.md`: `configurar`, `perfil`, `regra` e `configuracao`; o `preferencias.toml` agora serve só para importar.
```bash
git add backend/src/radar/cli backend/tests/cli backend/README.md AGENTS.md
git commit -m "feat(cli): configure, profile and rule commands; funnel shows alerts and informative findings"
```

---

### Task 6: CSV mais antigo que a última versão não reescreve o histórico

Achado da revisão final do plano 2: `coletar --arquivo` com um CSV mais antigo que a última versão gravada vira uma versão nova datada de agora e cria eventos falsos (`saiu`, `mudou`, `voltou`), que se desfazem no próximo download. O e-mail do plano 8 lê esse histórico, então isso precisa entrar antes dele.

**Files:**
- Modify: `backend/src/radar/core/coleta.py`, `backend/src/radar/servicos/coleta.py`
- Test: `backend/tests/core/test_coleta.py`, `backend/tests/servicos/test_coleta.py`

**Interfaces:**
- Produces: `data_geracao_anterior(nova: str | None, ultima: str | None) -> bool` em `core/coleta.py`: `True` só quando as duas datas são `dd/mm/aaaa` válidas e `nova` é anterior a `ultima`; data ausente ou num formato inesperado → `False` (na dúvida, não bloqueia).
- `executar_coleta`, depois de ler o CSV e antes de gravar a cópia: se `data_geracao_anterior(leitura.data_geracao, ultima.data_geracao)`, registra `falha` com o erro `"CSV gerado em <nova>, mais antigo que a última versão (<ultima>); nada foi alterado"` e não muda nenhum imóvel. Vale para download e para arquivo. A mesma data (arquivo regerado no mesmo dia) continua aceita.

- [ ] **Step 1: Testes que falham**: no core, datas anterior, igual, posterior, ausente e fora do formato; no serviço, coletar `montar_csv(LINHA_OK)` com a data `12/12/2026` e depois o mesmo CSV com `11/12/2026` e outro imóvel → `falha` com "mais antigo", e os ativos continuam os da primeira coleta.
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.**
- [ ] **Step 4: Rodar tudo (pytest, ruff, format, mypy) e commitar**

```bash
git add backend/src/radar/core/coleta.py backend/src/radar/servicos/coleta.py backend/tests/core/test_coleta.py backend/tests/servicos/test_coleta.py
git commit -m "fix(servicos): refuse a CSV older than the latest stored version"
```

---

## Fora deste plano

- Avaliação das regras da etapa 2 (gravame, condomínio, ocupado) a partir da página: plano 5.
- `matricula_indisponivel` (download da matrícula falhou): plano 6.
- Valor de mercado anotado e desconto real: plano 7.
- Simulação "e se eu tivesse R$ 30 mil?" com contador ao vivo: plano 7.
