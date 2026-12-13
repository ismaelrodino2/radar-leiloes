# Plano 2: banco, histórico e coleta agendada — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `radar coletar` baixa o CSV da Caixa (no máximo uma tentativa por hora), grava cada versão nova num Postgres local, mantém o histórico de cada imóvel (entrou, mudou, saiu, voltou) e registra toda tentativa de download; o Agendador do Windows roda isso 4 vezes por dia, e `radar funil` passa a ler do banco.

**Architecture:** O `core` ganha duas regras puras: comparar a lista nova com a do banco (`comparar_listas`) e decidir se já pode baixar de novo (`proximo_download_liberado`). Os `adapters` ganham o banco (SQLAlchemy 2.0 + Alembic + pg8000) e a leitura do `.env` (pydantic-settings). Uma camada nova, `servicos`, orquestra uma coleta: obter o CSV, calcular o hash, comparar, gravar e registrar a tentativa. A `cli` só chama o serviço e imprime. O Postgres roda no Docker Compose, na raiz do repositório.

**Tech Stack:** o do plano 1 mais SQLAlchemy 2.0, Alembic, `pg8000`, `pydantic-settings`, PostgreSQL 18 em Docker Compose, Agendador de Tarefas do Windows.

**Spec:** `docs/superpowers/specs/2026-12-12-radar-leiloes-design.md` (seções 6, 7 "Etapa 1", 8.5 "Saiu da lista", 13 e 15, item 2).

## Decisões deste plano (o usuário confirma ao revisar)

1. **Postgres no Docker Compose**, como diz a spec (seção 6). Um banco `radar` para uso e um `radar_teste` para os testes, no mesmo container.
2. **Agendador do Windows**, não um processo que fica rodando (spec, seção 17, deixa a escolha para quem constrói). 4 horários fixos: 00:00, 06:00, 12:00 e 18:00. O usuário roda o script que cria a tarefa; o implementador só escreve o script.
3. **Intervalo mínimo de 60 minutos entre tentativas de download**, contando também as que falharam. Motivo: a segunda tentativa seguida voltou com 302. `--arquivo` importa um CSV salvo e não conta para esse limite.
4. **Toda tentativa vira uma linha na tabela `coletas`**, com o status HTTP. `radar coletas` mostra as últimas e conta quantos downloads dos últimos 7 dias foram bloqueados (3xx), para ver se o bloqueio volta com 4 downloads por dia.
5. **Só o `coletar` acessa a rede.** `radar funil` sem `--arquivo` lê os imóveis ativos do banco em vez de baixar.
6. **`radar/__main__.py`**, porque neste PC o Windows bloqueia o `radar.exe`. Os comandos passam a ser `uv run python -m radar ...`.

## Global Constraints

- TDD em toda tarefa: o teste primeiro, visto falhando, depois o código mínimo.
- `radar.core` importa só a biblioteca padrão. SQLAlchemy, Alembic, pg8000 e pydantic-settings ficam em `radar.adapters`; `radar.servicos` pode importar `core` e `adapters`; a `cli` pode importar tudo. Nada importa a `cli`.
- Dinheiro e percentuais em `Decimal`. No banco, colunas `Numeric` **sem precisão nem escala** (o `numeric` livre do Postgres), para o valor voltar idêntico ao do CSV.
- Horários sempre com fuso: grave em UTC (`datetime.now(UTC)`) em colunas `DateTime(timezone=True)`; mostre no terminal no horário local (`.astimezone()`), formato `12/12/2026 15:04`.
- Nomes de tabelas, colunas e funções em português. Branch e commits em inglês.
- Senhas só no `.env` da raiz do repositório (ignorado pelo git), documentadas em `.env.example`. Variáveis: `RADAR_DB_SENHA` (lida pelo Docker Compose), `RADAR_DATABASE_URL`, `RADAR_DATABASE_URL_TESTE` e `RADAR_INTERVALO_MINIMO_MINUTOS` (padrão 60, mínimo 1).
- O Postgres só escuta em `127.0.0.1`.
- Os testes de banco usam só o banco cujo nome termina em `_teste`. O fixture recusa qualquer outro antes de apagar algo.
- Sem `RADAR_DATABASE_URL_TESTE` configurada, os testes de banco são pulados (skip) com a razão escrita. Com ela configurada e o banco fora do ar, eles falham com a mensagem "rode `docker compose up -d`".
- Testes não acessam a rede: download sempre com `httpx.MockTransport`, como no plano 1.
- A URL, o User-Agent, o timeout de 30 s e a validação do CSV do plano 1 não mudam.
- Cópias de cada versão do CSV ficam em `dados/caixa/versoes/<sha256>.csv`; o banco guarda o caminho relativo a `dados/` (`caixa/versoes/<sha256>.csv`). Nunca force a adição de `dados/`.
- Comandos neste PC (rodar em `backend/`): `uv run python -m pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run python -m mypy src tests`, `uv run python -m alembic ...`, `uv run python -m radar ...`. Docker Compose roda na raiz do repositório.
- Toda saída que lista imóveis continua terminando com os avisos do plano 1 ("Estudo e triagem, não assessoria jurídica nem financeira." e "Desconto sobre a avaliação do banco; confira o valor de mercado.").

## Review Focus

1. **A Caixa responde 302 ou uma página HTML:** a coleta fica registrada como `falha` com o status HTTP, nenhum imóvel muda, o comando sai com código 1, e outra tentativa antes de 60 minutos é adiada sem acessar a rede. Testes nas Tarefas 5 e 6.
2. **CSV válido, mas sem nenhuma linha de imóvel** (falha da Caixa ao gerar o arquivo): registra `falha` "nenhum imóvel no CSV" e ninguém é marcado como "saiu da lista". Teste na Tarefa 5.
3. **Só a data de geração mudou** (a Caixa regera o arquivo todo dia): o hash muda, vira versão nova, mas com 0 entraram, 0 saíram e 0 alterados, e nenhuma linha nova no histórico. Teste na Tarefa 5; a igualdade de `Decimal` com casas diferentes (`20.0` e `20.00`) é testada na Tarefa 2 e a volta exata do banco (`47.725`), na Tarefa 4.
4. **O mesmo número de imóvel aparece duas vezes no CSV:** fica a primeira linha, a repetição é contada e mostrada, e o banco não quebra com chave duplicada. Testes nas Tarefas 2 e 5.
5. **Docker desligado, `.env` faltando ou tabelas não criadas:** mensagem que diz o que rodar (`docker compose up -d`, copiar `.env.example`, `alembic upgrade head`), código 1, sem traceback. A tarefa agendada grava a saída em `dados/logs/coleta.log` com UTF-8, para o erro não sumir. Testes nas Tarefas 1 e 6.

---

## Estrutura de arquivos

```
compose.yaml                         # serviço `banco` (postgres:18)
.env.example                         # variáveis documentadas, sem senha real
docker/postgres/init/01-banco-teste.sql   # CREATE DATABASE radar_teste;
backend/
  alembic.ini
  migrations/{env.py, script.py.mako, versions/0001_tabelas_iniciais.py}
  scripts/agendar-coleta.ps1         # o usuário roda; cria a tarefa no Agendador
  src/radar/
    __main__.py                      # python -m radar
    core/coleta.py                   # OrigemColeta, ResultadoColeta, VersaoCsv, RegistroColeta, proximo_download_liberado
    core/historico.py                # EventoHistorico, RegistroHistorico, Diferencas, comparar_listas
    adapters/ambiente.py             # Ambiente, AmbienteInvalido, carregar_ambiente
    adapters/download_caixa.py       # (muda) ErroDownload ganha status_http
    adapters/banco/__init__.py
    adapters/banco/modelos.py        # Base e as 4 tabelas
    adapters/banco/conexao.py        # criar_engine, criar_fabrica
    adapters/banco/repositorio.py    # consultas e gravações; nunca dá commit
    servicos/__init__.py
    servicos/coleta.py               # executar_coleta, RelatorioColeta, ColetaAdiada
    cli/main.py                      # (muda) coletar, coletas, historico; funil lê do banco
    cli/formato.py                   # (muda) formatar_horario, rótulos de resultado e evento
  tests/
    conftest.py                      # url_teste, engine, fabrica
    test_modulo.py                   # python -m radar --help
    core/{test_coleta.py, test_historico.py}
    adapters/test_ambiente.py
    adapters/banco/{__init__.py, test_migracao.py, test_repositorio.py}
    servicos/{__init__.py, test_coleta.py}
    cli/{test_coletar.py, test_consultas.py}
```

---

### Task 1: Banco local, `.env` e `python -m radar`

**Files:**
- Create: `compose.yaml`, `.env.example`, `docker/postgres/init/01-banco-teste.sql`, `backend/src/radar/__main__.py`, `backend/src/radar/adapters/ambiente.py`
- Modify: `backend/pyproject.toml` (via `uv add`)
- Test: `backend/tests/adapters/test_ambiente.py`, `backend/tests/test_modulo.py`

**Interfaces:**
- Produces:
  - `ARQUIVO_ENV_PADRAO: Path` (o `.env` na raiz do repositório)
  - `class Ambiente(BaseSettings)` com prefixo `RADAR_`: `database_url: str` (obrigatória), `database_url_teste: str | None = None`, `intervalo_minimo_minutos: int = 60` (`ge=1`)
  - `class AmbienteInvalido(Exception)`, mensagem pronta para o usuário, nomeando a variável (ex.: `RADAR_DATABASE_URL`) e mandando copiar `.env.example`
  - `carregar_ambiente(arquivo_env: Path | None = ARQUIVO_ENV_PADRAO) -> Ambiente`

- [ ] **Step 1: Adicionar as dependências**

Run (em `backend/`): `uv add sqlalchemy alembic pg8000 pydantic-settings`
Expected: `uv.lock` atualizado e `uv run python -c "import pg8000, sqlalchemy, alembic, pydantic_settings"` sem erro. Usamos o driver pg8000 (Python puro) porque a DLL binária do psycopg é bloqueada pelo Controle de Aplicativo do Windows neste PC.

- [ ] **Step 2: Escrever os testes que falham**

```python
# tests/adapters/test_ambiente.py
VARS = ("RADAR_DATABASE_URL", "RADAR_DATABASE_URL_TESTE", "RADAR_INTERVALO_MINIMO_MINUTOS")

@pytest.fixture(autouse=True)
def _limpa_ambiente(monkeypatch):
    for nome in VARS:
        monkeypatch.delenv(nome, raising=False)

def test_le_o_arquivo_env(tmp_path):
    env = tmp_path / ".env"
    env.write_text("RADAR_DATABASE_URL=postgresql+pg8000://u:s@127.0.0.1:5432/radar\n", encoding="utf-8")
    amb = carregar_ambiente(env)
    assert amb.database_url == "postgresql+pg8000://u:s@127.0.0.1:5432/radar"
    assert amb.database_url_teste is None
    assert amb.intervalo_minimo_minutos == 60

def test_variavel_de_ambiente_vence_o_arquivo(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("RADAR_DATABASE_URL=do-arquivo\n", encoding="utf-8")
    monkeypatch.setenv("RADAR_DATABASE_URL", "do-ambiente")
    assert carregar_ambiente(env).database_url == "do-ambiente"

def test_sem_url_do_banco_explica_o_que_fazer(tmp_path):
    with pytest.raises(AmbienteInvalido, match="RADAR_DATABASE_URL.*\\.env\\.example"):
        carregar_ambiente(tmp_path / "nao-existe.env")

def test_intervalo_zero_e_invalido(tmp_path, monkeypatch):
    monkeypatch.setenv("RADAR_DATABASE_URL", "x")
    monkeypatch.setenv("RADAR_INTERVALO_MINIMO_MINUTOS", "0")
    with pytest.raises(AmbienteInvalido, match="RADAR_INTERVALO_MINIMO_MINUTOS"):
        carregar_ambiente(tmp_path / "nao-existe.env")

# tests/test_modulo.py
def test_python_m_radar_mostra_a_ajuda():
    r = subprocess.run([sys.executable, "-m", "radar", "--help"], capture_output=True,
                       text=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"})
    assert r.returncode == 0, r.stderr
    assert "funil" in r.stdout
```

- [ ] **Step 3: Rodar e ver falhar**

Run: `uv run python -m pytest tests/adapters/test_ambiente.py tests/test_modulo.py -v`
Expected: FAIL (`ModuleNotFoundError: radar.adapters.ambiente`; `No module named radar.__main__`).

- [ ] **Step 4: Implementar**

- `ambiente.py`: `SettingsConfigDict(env_prefix="RADAR_", extra="ignore")`; `carregar_ambiente` passa `_env_file=arquivo_env` e converte `ValidationError` em `AmbienteInvalido`, uma linha por campo com o nome da variável em maiúsculas.
- `__main__.py`: `from radar.cli.main import app` e `app(prog_name="radar")`.
- `compose.yaml`: serviço `banco`, `image: postgres:18`, `POSTGRES_USER: radar`, `POSTGRES_DB: radar`, `POSTGRES_PASSWORD: ${RADAR_DB_SENHA:?defina RADAR_DB_SENHA no .env}`, `ports: ["127.0.0.1:5432:5432"]`, volume nomeado `radar-pg` em `/var/lib/postgresql` (caminho do Postgres 18), `./docker/postgres/init` em `/docker-entrypoint-initdb.d:ro`, `restart: unless-stopped`, healthcheck com `pg_isready -U radar`.
- `01-banco-teste.sql`: `CREATE DATABASE radar_teste;`
- `.env.example`: as quatro variáveis, com a senha `troque-esta-senha` repetida nas duas URLs, apontando para `127.0.0.1:5432/radar` e `127.0.0.1:5432/radar_teste`, e um comentário dizendo que a senha do Compose e a das URLs precisam ser iguais.

- [ ] **Step 5: Rodar e ver passar**

Run: `uv run python -m pytest tests/adapters/test_ambiente.py tests/test_modulo.py -v`
Expected: PASS (5 testes).

- [ ] **Step 6: Subir o banco** (precisa de um `.env`; se não existir, peça ao usuário para copiar `.env.example` para `.env` e trocar a senha)

Run (na raiz): `docker compose up -d`, depois `docker compose exec banco psql -U radar -lqt`
Expected: a lista mostra `radar` e `radar_teste`.

- [ ] **Step 7: Lint, tipos e commit**

Run: `uv run ruff check . && uv run ruff format --check . && uv run python -m mypy src tests`
```bash
git add compose.yaml .env.example docker backend/pyproject.toml backend/uv.lock backend/src/radar/__main__.py backend/src/radar/adapters/ambiente.py backend/tests/adapters/test_ambiente.py backend/tests/test_modulo.py
git commit -m "feat: local Postgres via Docker Compose, .env settings and python -m radar"
```

---

### Task 2: Diferenças entre listas e regra do intervalo (core)

**Files:**
- Create: `backend/src/radar/core/coleta.py`, `backend/src/radar/core/historico.py`
- Test: `backend/tests/core/test_coleta.py`, `backend/tests/core/test_historico.py`

**Interfaces:**
- Consumes: `Imovel` (`radar.core.imovel`), `tests.fabricas.imovel`
- Produces (`core/coleta.py`):
  - `class OrigemColeta(StrEnum)`: `DOWNLOAD = "download"`, `ARQUIVO = "arquivo"`
  - `class ResultadoColeta(StrEnum)`: `NOVA_VERSAO = "nova_versao"`, `SEM_MUDANCA = "sem_mudanca"`, `FALHA = "falha"`
  - `@dataclass(frozen=True) class VersaoCsv`: `hash: str`, `data_geracao: str | None`, `arquivo: str`, `criada_em: datetime`
  - `@dataclass(frozen=True) class RegistroColeta`: `iniciada_em: datetime`, `origem: OrigemColeta`, `resultado: ResultadoColeta`, `status_http: int | None = None`, `hash_csv: str | None = None`, `entraram: int | None = None`, `sairam: int | None = None`, `alterados: int | None = None`, `erro: str | None = None`
  - `proximo_download_liberado(ultima_tentativa: datetime | None, agora: datetime, intervalo: timedelta) -> datetime | None` — `None` quer dizer "pode baixar agora"
- Produces (`core/historico.py`):
  - `class EventoHistorico(StrEnum)`: `ENTROU = "entrou"`, `MUDOU = "mudou"`, `SAIU = "saiu"`, `VOLTOU = "voltou"`
  - `@dataclass(frozen=True) class RegistroHistorico`: `registrado_em: datetime`, `evento: EventoHistorico`, `imovel: Imovel` (o estado naquele momento)
  - `@dataclass(frozen=True) class Diferencas`: `novos: tuple[Imovel, ...]`, `voltaram: tuple[Imovel, ...]`, `alterados: tuple[Imovel, ...]` (estado novo), `sairam: tuple[str, ...]` (números, em ordem crescente), `duplicados: int`; propriedade `entraram -> int` = novos + voltaram
  - `comparar_listas(ativos: Mapping[str, Imovel], fora_da_lista: AbstractSet[str], atuais: Sequence[Imovel]) -> Diferencas`

- [ ] **Step 1: Escrever os testes que falham**

```python
# tests/core/test_historico.py
def test_novo_alterado_e_saiu():
    a, b, c, d = (imovel(numero=n) for n in ("1", "2", "3", "4"))
    b2 = replace(b, preco=Decimal("140000.00"))
    dif = comparar_listas({"1": a, "2": b, "3": c}, set(), [a, b2, d])
    assert (dif.novos, dif.alterados, dif.sairam, dif.voltaram) == ((d,), (b2,), ("3",), ())
    assert dif.entraram == 1 and dif.duplicados == 0

def test_quem_estava_fora_da_lista_volta():
    a = imovel(numero="1")
    dif = comparar_listas({}, {"1"}, [a])
    assert dif.voltaram == (a,) and dif.novos == ()

def test_numero_repetido_fica_a_primeira_linha():
    a = imovel(numero="1"); a2 = replace(a, preco=Decimal("1.00"))
    dif = comparar_listas({}, set(), [a, a2])
    assert dif.novos == (a,) and dif.duplicados == 1

def test_casas_decimais_diferentes_nao_sao_alteracao():
    a = imovel(numero="1", desconto=Decimal("20.00"))
    dif = comparar_listas({"1": a}, set(), [replace(a, desconto=Decimal("20.0"))])
    assert dif.alterados == ()

# tests/core/test_coleta.py
AGORA = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
HORA = timedelta(minutes=60)

def test_sem_tentativa_anterior_libera():
    assert proximo_download_liberado(None, AGORA, HORA) is None

def test_tentativa_recente_adia():
    ultima = AGORA - timedelta(minutes=59)
    assert proximo_download_liberado(ultima, AGORA, HORA) == ultima + HORA

def test_intervalo_cumprido_libera():
    assert proximo_download_liberado(AGORA - HORA, AGORA, HORA) is None
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run python -m pytest tests/core/test_historico.py tests/core/test_coleta.py -v`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implementar os tipos e as duas funções**

`comparar_listas` compara com a igualdade do dataclass `Imovel` (todos os campos; `Decimal` já ignora zeros à direita). Novos, voltaram e alterados saem na ordem do CSV.

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run python -m pytest tests/core -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/src/radar/core/coleta.py backend/src/radar/core/historico.py backend/tests/core/test_coleta.py backend/tests/core/test_historico.py
git commit -m "feat(core): list diff between CSV versions and download interval rule"
```

---

### Task 3: Tabelas, migração e banco de teste

**Files:**
- Create: `backend/src/radar/adapters/banco/{__init__.py, modelos.py, conexao.py}`, `backend/alembic.ini`, `backend/migrations/` (env.py, script.py.mako, `versions/0001_tabelas_iniciais.py`), `backend/tests/conftest.py`
- Test: `backend/tests/adapters/banco/{__init__.py, test_migracao.py}`

**Interfaces:**
- Consumes: `carregar_ambiente`, `AmbienteInvalido` (Task 1)
- Produces:
  - `criar_engine(url: str) -> Engine` (`pool_pre_ping=True`, `connect_args={"timeout": 5}`)
  - `criar_fabrica(engine: Engine) -> sessionmaker[Session]` (`expire_on_commit=False`)
  - `class Base(DeclarativeBase)` e os modelos `VersaoCsvModelo` (`versoes_csv`), `ColetaModelo` (`coletas`), `ImovelModelo` (`imoveis`), `HistoricoImovelModelo` (`historico_imoveis`)
  - Fixtures em `tests/conftest.py`: `url_teste -> str` (sessão), `engine -> Engine` (sessão), `fabrica -> sessionmaker[Session]` (por teste)

Colunas (todas `nullable=False`, exceto onde diz "nula"):

| Tabela | Colunas |
|---|---|
| `versoes_csv` | `id` PK; `hash` String(64), com índice, **não único** (um arquivo antigo pode voltar); `data_geracao` String(20) nula; `arquivo` String(255); `criada_em` timestamptz |
| `coletas` | `id` PK; `iniciada_em` timestamptz, com índice; `origem` String(20); `resultado` String(20); `status_http` Integer nula; `hash_csv` String(64) nula; `entraram`, `sairam`, `alterados` Integer nulas; `erro` Text nula |
| `imoveis` | `numero` String(20) PK; os demais campos de `Imovel` (`uf` String(2); textos em Text; `preco`, `avaliacao`, `desconto` Numeric livre; `aceita_financiamento` Boolean; `modalidade` String(40) com o `.value`); `primeiro_visto_em` timestamptz; `atualizado_em` timestamptz; `saiu_em` timestamptz nula |
| `historico_imoveis` | `id` PK; `numero` FK `imoveis.numero`, com índice; `versao_id` FK `versoes_csv.id`; `registrado_em` timestamptz; `evento` String(10); os mesmos campos de `Imovel` que `imoveis` (uma cópia do estado) |

Os campos de `Imovel` podem vir de um mixin compartilhado pelas duas últimas tabelas.

- [ ] **Step 1: Escrever o `conftest.py` e o teste que falha**

`tests/conftest.py`:
- `url_teste`: `carregar_ambiente()`; se der `AmbienteInvalido` ou `database_url_teste` for `None`, `pytest.skip("RADAR_DATABASE_URL_TESTE não configurada (veja .env.example)")`. Se `make_url(url).database` não terminar em `_teste`, `pytest.fail("RADAR_DATABASE_URL_TESTE precisa apontar para um banco *_teste")`.
- `engine`: `criar_engine(url_teste)`; executa `DROP SCHEMA public CASCADE; CREATE SCHEMA public`; roda `alembic upgrade head` por código (`Config(<backend>/alembic.ini)` com `cfg.attributes["url"] = url_teste`). `sqlalchemy.exc.DBAPIError` (o pg8000 reporta conexão recusada como InterfaceError) vira `pytest.fail("Banco de teste fora do ar. Rode `docker compose up -d` na raiz do repositório.")`.
- `fabrica`: `TRUNCATE historico_imoveis, imoveis, versoes_csv, coletas RESTART IDENTITY CASCADE` e devolve `criar_fabrica(engine)`.

```python
# tests/adapters/banco/test_migracao.py
def test_migracao_bate_com_os_modelos(engine):
    with engine.connect() as conexao:
        assert compare_metadata(MigrationContext.configure(conexao), Base.metadata) == []

def test_tabelas_existem(engine):
    assert {"versoes_csv", "coletas", "imoveis", "historico_imoveis"} <= set(inspect(engine).get_table_names())
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run python -m pytest tests/adapters/banco/test_migracao.py -v`
Expected: FAIL (`ModuleNotFoundError: radar.adapters.banco`).

- [ ] **Step 3: Implementar modelos e conexão; configurar o Alembic**

Run: `uv run python -m alembic init migrations`. Deixe `sqlalchemy.url` vazio no `alembic.ini`. Em `env.py`: `target_metadata = Base.metadata`; a URL vem de `config.attributes.get("url")` ou, sem ela, de `carregar_ambiente().database_url` (por atributo, não por `set_main_option`, porque a senha pode ter `%`).

- [ ] **Step 4: Gerar e revisar a migração**

Run: `uv run python -m alembic revision --autogenerate -m "tabelas iniciais" --rev-id 0001`
Expected: `migrations/versions/0001_tabelas_iniciais.py` cria as 4 tabelas, os índices e as FKs. Leia o arquivo e confira contra a tabela acima.

- [ ] **Step 5: Rodar e ver passar; aplicar no banco de uso**

Run: `uv run python -m pytest tests/adapters/banco -v` e depois `uv run python -m alembic upgrade head`
Expected: PASS (2 testes); o upgrade termina em `0001`.

- [ ] **Step 6: Lint, tipos e commit**

```bash
git add backend/alembic.ini backend/migrations backend/src/radar/adapters/banco backend/tests/conftest.py backend/tests/adapters/banco
git commit -m "feat(adapters): database tables, first Alembic migration and test database fixtures"
```

---

### Task 4: Repositório

**Files:**
- Create: `backend/src/radar/adapters/banco/repositorio.py`
- Test: `backend/tests/adapters/banco/test_repositorio.py`

**Interfaces:**
- Consumes: modelos e `fabrica` (Task 3); `VersaoCsv`, `RegistroColeta`, `OrigemColeta`, `ResultadoColeta`, `Diferencas`, `comparar_listas`, `RegistroHistorico`, `EventoHistorico` (Task 2)
- Produces (todas recebem `sessao: Session`, **nunca dão commit**; quem chama controla a transação):
  - `ultima_versao(sessao) -> VersaoCsv | None` (a de maior `criada_em`)
  - `imoveis_ativos(sessao) -> dict[str, Imovel]` (sem `saiu_em`)
  - `numeros_fora_da_lista(sessao) -> set[str]` (com `saiu_em`)
  - `gravar_nova_versao(sessao, versao: VersaoCsv, diferencas: Diferencas) -> None` — insere a versão; novos: insere o imóvel e o evento `entrou`; voltaram: atualiza, limpa `saiu_em`, evento `voltou`; alterados: atualiza, evento `mudou`; sairam: preenche `saiu_em`, evento `saiu` com o último estado. Horário de tudo = `versao.criada_em`.
  - `registrar_coleta(sessao, registro: RegistroColeta) -> None`
  - `ultima_tentativa_download(sessao) -> datetime | None` (qualquer resultado, só `origem = download`)
  - `ultimas_coletas(sessao, limite: int = 20) -> list[RegistroColeta]` (mais recente primeiro)
  - `historico_do_imovel(sessao, numero: str) -> list[RegistroHistorico]` (mais antigo primeiro; vazio se não existir)

- [ ] **Step 1: Escrever os testes que falham**

```python
T1 = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)

def _versao(letra: str, quando: datetime) -> VersaoCsv:
    return VersaoCsv(hash=letra * 64, data_geracao="11/12/2026",
                     arquivo=f"caixa/versoes/{letra * 64}.csv", criada_em=quando)

def _gravar(fabrica, letra, quando, atuais):
    with fabrica.begin() as s:
        dif = comparar_listas(imoveis_ativos(s), numeros_fora_da_lista(s), atuais)
        gravar_nova_versao(s, _versao(letra, quando), dif)

def test_imovel_volta_do_banco_identico(fabrica):
    im = imovel(desconto=Decimal("47.725"))
    _gravar(fabrica, "a", T1, [im])
    with fabrica() as s:
        assert imoveis_ativos(s) == {im.numero: im}
        assert ultima_versao(s) == _versao("a", T1)

def test_mudou_saiu_e_voltou_no_historico(fabrica):
    im = imovel(); barato = replace(im, preco=Decimal("140000.00"))
    _gravar(fabrica, "a", T1, [im])
    _gravar(fabrica, "b", T1 + timedelta(hours=6), [barato])
    _gravar(fabrica, "c", T1 + timedelta(hours=12), [])
    with fabrica() as s:
        assert numeros_fora_da_lista(s) == {im.numero} and imoveis_ativos(s) == {}
    _gravar(fabrica, "d", T1 + timedelta(hours=18), [barato])
    with fabrica() as s:
        hist = historico_do_imovel(s, im.numero)
        assert [h.evento for h in hist] == ["entrou", "mudou", "saiu", "voltou"]
        assert hist[1].imovel.preco == Decimal("140000.00")
        assert hist[2].imovel == barato
        assert imoveis_ativos(s) == {im.numero: barato}

def test_coletas_mais_recentes_primeiro(fabrica):
    falha = RegistroColeta(T1, OrigemColeta.DOWNLOAD, ResultadoColeta.FALHA, status_http=302, erro="302")
    ok = RegistroColeta(T1 + timedelta(hours=1), OrigemColeta.DOWNLOAD, ResultadoColeta.NOVA_VERSAO,
                        status_http=200, hash_csv="a" * 64, entraram=1, sairam=0, alterados=0)
    arquivo = RegistroColeta(T1 + timedelta(hours=2), OrigemColeta.ARQUIVO, ResultadoColeta.SEM_MUDANCA)
    with fabrica.begin() as s:
        for r in (falha, ok, arquivo):
            registrar_coleta(s, r)
    with fabrica() as s:
        assert ultima_tentativa_download(s) == ok.iniciada_em
        assert ultimas_coletas(s, limite=2) == [arquivo, ok]

def test_banco_vazio(fabrica):
    with fabrica() as s:
        assert ultima_versao(s) is None
        assert ultima_tentativa_download(s) is None
        assert historico_do_imovel(s, "999") == []
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run python -m pytest tests/adapters/banco/test_repositorio.py -v`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implementar as funções em `repositorio.py`**

A conversão modelo ↔ `Imovel` fica num par de funções privadas, com `Modalidade(valor)` na volta.

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run python -m pytest tests/adapters/banco -v`
Expected: PASS.

- [ ] **Step 5: Lint, tipos e commit**

```bash
git add backend/src/radar/adapters/banco/repositorio.py backend/tests/adapters/banco/test_repositorio.py
git commit -m "feat(adapters): repository for CSV versions, property history and collection log"
```

---

### Task 5: Serviço de coleta

**Files:**
- Create: `backend/src/radar/servicos/__init__.py`, `backend/src/radar/servicos/coleta.py`
- Modify: `backend/src/radar/adapters/download_caixa.py`
- Test: `backend/tests/servicos/{__init__.py, test_coleta.py}`, `backend/tests/adapters/test_download_caixa.py`

**Interfaces:**
- Consumes: repositório (Task 4), `ler_csv_caixa`, `CsvInvalido`, `comparar_listas`, `proximo_download_liberado`
- Produces:
  - `ErroDownload(mensagem: str, status_http: int | None = None)` com o atributo `status_http` (status da resposta; `None` em erro de rede)
  - `class ColetaAdiada(Exception)` com o atributo `liberada_em: datetime`
  - `@dataclass(frozen=True) class RelatorioColeta`: `registro: RegistroColeta`, `ignoradas: int`, `duplicados: int`
  - `executar_coleta(fabrica: sessionmaker[Session], obter_csv: Callable[[], bytes], origem: OrigemColeta, dados_dir: Path, agora: datetime, intervalo_minimo: timedelta) -> RelatorioColeta`
  - `servicos/coleta.py` importa as funções do repositório pelo nome (`from radar.adapters.banco.repositorio import gravar_nova_versao, ...`): o último teste troca `radar.servicos.coleta.gravar_nova_versao`.

Fluxo de `executar_coleta` (cada caso de falha grava um `RegistroColeta` com `resultado = falha` e `erro = str(exceção)`, e devolve o relatório sem levantar exceção):
1. Só se `origem` for `download`: `proximo_download_liberado(ultima_tentativa_download(...), agora, intervalo_minimo)`; se não for `None`, levanta `ColetaAdiada` sem gravar nada.
2. `obter_csv()`; `ErroDownload` → falha com o `status_http` dela; `OSError` → falha. Download que deu certo grava `status_http = 200`.
3. `hash = sha256(conteudo).hexdigest()`. Igual ao hash de `ultima_versao` → `sem_mudanca`, com o hash.
4. `ler_csv_caixa`; `CsvInvalido` → falha. Zero imóveis lidos → falha `"nenhum imóvel no CSV; nada foi alterado"`.
5. Grava a cópia em `dados_dir/caixa/versoes/<hash>.csv` (arquivo temporário + `replace`, como no plano 1).
6. Numa transação: `comparar_listas` + `gravar_nova_versao` (`criada_em = agora`) + `registrar_coleta` com `nova_versao`, `entraram`, `sairam` e `alterados`. Se der `SQLAlchemyError`, a transação é desfeita e a falha é registrada numa transação nova; se essa também falhar, a exceção original sobe.

- [ ] **Step 1: Escrever os testes que falham**

```python
# tests/adapters/test_download_caixa.py (acrescentar)
@pytest.mark.parametrize(("resposta", "status"), [
    (httpx.Response(302, headers={"Location": "/x"}), 302),
    (httpx.Response(500), 500),
    (httpx.Response(200, content=b"<html>humano?</html>"), 200),
])
def test_erro_guarda_o_status_http(tmp_path, resposta, status):
    cliente = criar_cliente(transport=httpx.MockTransport(lambda r: resposta))
    with pytest.raises(ErroDownload) as erro:
        baixar_csv_caixa(cliente, tmp_path / "a.csv")
    assert erro.value.status_http == status

def test_erro_de_rede_nao_tem_status(tmp_path):
    def falha(r): raise httpx.ConnectError("sem rede")
    with pytest.raises(ErroDownload) as erro:
        baixar_csv_caixa(criar_cliente(transport=httpx.MockTransport(falha)), tmp_path / "a.csv")
    assert erro.value.status_http is None

# tests/servicos/test_coleta.py
AGORA = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
HORA = timedelta(minutes=60)
CSV = montar_csv(LINHA_OK)

def _coletar(fabrica, dados, resposta, origem=OrigemColeta.DOWNLOAD, agora=AGORA):
    def obter() -> bytes:
        if isinstance(resposta, Exception):
            raise resposta
        return resposta
    return executar_coleta(fabrica, obter, origem, dados, agora, HORA)

def test_primeira_coleta_grava_versao_imoveis_e_copia(fabrica, tmp_path):
    rel = _coletar(fabrica, tmp_path, CSV)
    hash_ = hashlib.sha256(CSV).hexdigest()
    assert rel.registro.resultado == "nova_versao"
    assert (rel.registro.entraram, rel.registro.sairam, rel.registro.alterados) == (1, 0, 0)
    assert rel.registro.status_http == 200 and rel.registro.hash_csv == hash_
    assert (tmp_path / "caixa" / "versoes" / f"{hash_}.csv").read_bytes() == CSV

def test_mesmo_arquivo_nao_muda_nada(fabrica, tmp_path):
    _coletar(fabrica, tmp_path, CSV)
    rel = _coletar(fabrica, tmp_path, CSV, agora=AGORA + timedelta(hours=6))
    assert rel.registro.resultado == "sem_mudanca"
    with fabrica() as s:
        assert len(ultimas_coletas(s)) == 2
        assert len(historico_do_imovel(s, "1000000000001")) == 1

def test_so_a_data_de_geracao_mudou(fabrica, tmp_path):
    _coletar(fabrica, tmp_path, CSV)
    outro_dia = CSV.replace(b"11/12/2026", b"12/12/2026")
    rel = _coletar(fabrica, tmp_path, outro_dia, agora=AGORA + timedelta(hours=6))
    assert rel.registro.resultado == "nova_versao"
    assert (rel.registro.entraram, rel.registro.sairam, rel.registro.alterados) == (0, 0, 0)
    with fabrica() as s:
        assert len(historico_do_imovel(s, "1000000000001")) == 1

def test_redirecionamento_vira_falha_com_status(fabrica, tmp_path):
    _coletar(fabrica, tmp_path, CSV)
    rel = _coletar(fabrica, tmp_path, ErroDownload("status 302", status_http=302),
                   agora=AGORA + timedelta(hours=6))
    assert rel.registro.resultado == "falha" and rel.registro.status_http == 302
    with fabrica() as s:
        assert "1000000000001" in imoveis_ativos(s)

def test_download_cedo_demais_e_adiado(fabrica, tmp_path):
    _coletar(fabrica, tmp_path, ErroDownload("status 302", status_http=302))
    with pytest.raises(ColetaAdiada) as adiada:
        _coletar(fabrica, tmp_path, CSV, agora=AGORA + timedelta(minutes=30))
    assert adiada.value.liberada_em == AGORA + HORA
    with fabrica() as s:
        assert len(ultimas_coletas(s)) == 1

def test_arquivo_local_ignora_o_intervalo(fabrica, tmp_path):
    _coletar(fabrica, tmp_path, ErroDownload("status 302", status_http=302))
    rel = _coletar(fabrica, tmp_path, CSV, OrigemColeta.ARQUIVO, AGORA + timedelta(minutes=1))
    assert rel.registro.resultado == "nova_versao" and rel.registro.status_http is None

def test_csv_invalido_vira_falha(fabrica, tmp_path):
    rel = _coletar(fabrica, tmp_path, b"lixo", OrigemColeta.ARQUIVO)
    assert rel.registro.resultado == "falha" and "não parece o CSV" in (rel.registro.erro or "")

def test_lista_vazia_nao_tira_ninguem(fabrica, tmp_path):
    _coletar(fabrica, tmp_path, CSV)
    rel = _coletar(fabrica, tmp_path, montar_csv(), agora=AGORA + timedelta(hours=6))
    assert rel.registro.resultado == "falha" and "nenhum imóvel" in (rel.registro.erro or "")
    with fabrica() as s:
        assert "1000000000001" in imoveis_ativos(s)

def test_numero_repetido_e_contado(fabrica, tmp_path):
    rel = _coletar(fabrica, tmp_path, montar_csv(LINHA_OK, LINHA_OK))
    assert rel.registro.entraram == 1 and rel.duplicados == 1

def test_erro_do_banco_desfaz_a_versao(fabrica, tmp_path, monkeypatch):
    def quebra(*args, **kwargs): raise SQLAlchemyError("simulado")
    monkeypatch.setattr("radar.servicos.coleta.gravar_nova_versao", quebra)
    rel = _coletar(fabrica, tmp_path, CSV)
    assert rel.registro.resultado == "falha" and "simulado" in (rel.registro.erro or "")
    with fabrica() as s:
        assert ultima_versao(s) is None and len(ultimas_coletas(s)) == 1
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run python -m pytest tests/servicos tests/adapters/test_download_caixa.py -v`
Expected: FAIL (`ModuleNotFoundError: radar.servicos`; `status_http` inexistente).

- [ ] **Step 3: Implementar `status_http` em `ErroDownload` e `executar_coleta`**

As mensagens de erro do plano 1 não mudam; `baixar_csv_caixa` só passa a informar o status.

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run python -m pytest -v`
Expected: PASS em tudo, incluindo os testes antigos do download.

- [ ] **Step 5: Lint, tipos e commit**

```bash
git add backend/src/radar/servicos backend/src/radar/adapters/download_caixa.py backend/tests/servicos backend/tests/adapters/test_download_caixa.py
git commit -m "feat(servicos): collection run with hash check, download interval and attempt log"
```

---

### Task 6: `radar coletar`, e `radar funil` lendo do banco

**Files:**
- Modify: `backend/src/radar/cli/main.py`, `backend/src/radar/cli/formato.py`, `backend/tests/cli/test_main.py`
- Test: `backend/tests/cli/test_coletar.py`

**Interfaces:**
- Consumes: `carregar_ambiente`, `AmbienteInvalido`, `criar_engine`, `criar_fabrica`, `executar_coleta`, `ColetaAdiada`, `ultima_versao`, `imoveis_ativos`
- Produces:
  - `formatar_horario(momento: datetime) -> str` → horário local, `"12/12/2026 15:04"`
  - `ROTULO_RESULTADO: dict[ResultadoColeta, str]` = `{nova_versao: "nova versão", sem_mudanca: "sem mudança", falha: "falha"}`
  - Comando `coletar [--arquivo PATH] [--dados-dir PATH]` (padrão de `--dados-dir` = `DADOS_PADRAO`). O download grava em `dados_dir/caixa/Lista_imoveis_RS.csv`, como antes, e a coleta lê esses bytes.
  - `funil [--arquivo PATH] [--config PATH]`: sem `--arquivo`, lê `imoveis_ativos` e a `data_geracao` de `ultima_versao`. A opção `--dados-dir` sai do `funil`.

Saídas do `coletar` (sempre começam com o horário local, para servir de linha de log):
- `nova_versao`: `"12/12/2026 15:04 · nova versão · 3 entraram, 1 saíram, 2 mudaram"`, mais as linhas ignoradas e repetidas, quando houver. Código 0.
- `sem_mudanca`: `"... · sem mudança (mesmo arquivo da última coleta)"`. Código 0.
- `falha`: `"... · falha: <erro>"`. Código 1.
- `ColetaAdiada`: `"... · download adiado: a última tentativa foi há menos de N min; próximo liberado às 16:00."`. Código 0, sem acessar a rede.
- `AmbienteInvalido`: a mensagem dele. Qualquer `SQLAlchemyError`: `"Não consegui usar o banco. Confira se ele está no ar (`docker compose up -d`, na raiz do repositório) e se as tabelas existem (`uv run python -m alembic upgrade head`, em backend/)."`. Código 1 nos dois.

- [ ] **Step 1: Escrever os testes que falham**

Os testes que dependiam do download no `funil` (`test_funil_baixa_para_dados_dir`, `test_funil_erro_de_download`, `test_funil_dados_dir_e_um_arquivo`) saem de `test_main.py`; o que eles cobriam passa para os testes abaixo.

`runner`, `ENV`, `AVISO` e `_arquivos` já existem em `tests/cli/test_main.py`: mova-os para `tests/cli/__init__.py`, junto com o `_env` abaixo, porque a Tarefa 7 também usa todos eles.

```python
# tests/cli/test_coletar.py
def _env(url_teste): return {**ENV, "RADAR_DATABASE_URL": url_teste, "RADAR_INTERVALO_MINIMO_MINUTOS": "60"}

def _mock_caixa(monkeypatch, resposta):
    monkeypatch.setattr("radar.cli.main.criar_cliente",
                        lambda: criar_cliente(transport=httpx.MockTransport(lambda r: resposta)))

def test_coletar_arquivo_e_funil_do_banco(fabrica, url_teste, tmp_path):
    arquivo, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    r = runner.invoke(app, ["coletar", "--arquivo", str(arquivo), "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "nova versão · 1 entraram, 0 saíram, 0 mudaram" in r.output
    r = runner.invoke(app, ["funil", "--config", str(config)], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "1000000000001" in r.output and "1 de 1 imóveis passam" in r.output and AVISO in r.output

def test_coletar_baixa_para_dados_dir(fabrica, url_teste, tmp_path, monkeypatch):
    _mock_caixa(monkeypatch, httpx.Response(200, content=montar_csv(LINHA_OK)))
    r = runner.invoke(app, ["coletar", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert (tmp_path / "caixa" / "Lista_imoveis_RS.csv").exists()

def test_coletar_302_falha_e_depois_adia(fabrica, url_teste, tmp_path, monkeypatch):
    _mock_caixa(monkeypatch, httpx.Response(302, headers={"Location": "/x"}))
    r = runner.invoke(app, ["coletar", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 1 and "falha" in r.output and "302" in r.output
    r = runner.invoke(app, ["coletar", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 0 and "download adiado" in r.output

def test_funil_com_banco_vazio(fabrica, url_teste, tmp_path):
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    r = runner.invoke(app, ["funil", "--config", str(config)], env=_env(url_teste))
    assert r.exit_code == 1 and "radar coletar" in r.output

def test_banco_fora_do_ar_explica_o_que_fazer(tmp_path):
    env = {**ENV, "RADAR_DATABASE_URL": "postgresql+pg8000://radar:x@127.0.0.1:1/radar"}
    r = runner.invoke(app, ["coletar", "--arquivo", str(tmp_path / "a.csv")], env=env)
    assert r.exit_code == 1 and "docker compose up -d" in r.output and "Traceback" not in r.output
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run python -m pytest tests/cli -v`
Expected: FAIL (`No such command 'coletar'`).

- [ ] **Step 3: Implementar `coletar`, `formatar_horario` e a leitura do banco no `funil`**

Um helper `_abrir_banco() -> sessionmaker[Session]` carrega o ambiente e cria a fábrica; os comandos de banco capturam `AmbienteInvalido` e `SQLAlchemyError` num só lugar. Sem banco, `funil` diz: `"Nenhuma coleta no banco ainda. Rode `uv run python -m radar coletar` primeiro."`.

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run python -m pytest -v`
Expected: PASS em tudo.

- [ ] **Step 5: Lint, tipos e commit**

```bash
git add backend/src/radar/cli backend/tests/cli
git commit -m "feat(cli): radar coletar; radar funil reads active properties from the database"
```

---

### Task 7: `radar coletas` e `radar historico`

**Files:**
- Modify: `backend/src/radar/adapters/banco/repositorio.py`, `backend/src/radar/cli/main.py`, `backend/src/radar/cli/formato.py`
- Test: `backend/tests/adapters/banco/test_repositorio.py`, `backend/tests/cli/test_consultas.py`

**Interfaces:**
- Consumes: `ultimas_coletas`, `historico_do_imovel`, `_abrir_banco`, `formatar_horario`, `ROTULO_RESULTADO`, `formatar_reais`, `formatar_percentual`
- Produces:
  - `contar_downloads(sessao, desde: datetime) -> tuple[int, int]` → (tentativas de download desde então, quantas com `status_http` entre 300 e 399)
  - Comando `coletas [--limite N]` (padrão 20): tabela com horário, origem, resultado, HTTP, entraram/saíram/mudaram e erro (cortado em 80 caracteres); depois a linha `"Downloads nos últimos 7 dias: 4, bloqueados (3xx): 1"`.
  - Comando `historico NUMERO`: tabela com data, evento, preço, avaliação, desconto, modalidade e "aceita financiamento"; termina com os dois avisos do plano 1. Número desconhecido: `"Imóvel 999 não encontrado no banco."`, código 1.

- [ ] **Step 1: Escrever os testes que falham**

```python
# tests/adapters/banco/test_repositorio.py (acrescentar)
def test_conta_downloads_e_bloqueios(fabrica):
    with fabrica.begin() as s:
        for horas, status in ((1, 302), (2, 200), (200, 302)):  # o de 200 h fica fora da janela
            registrar_coleta(s, RegistroColeta(T1 - timedelta(hours=horas), OrigemColeta.DOWNLOAD,
                                               ResultadoColeta.FALHA, status_http=status))
        registrar_coleta(s, RegistroColeta(T1, OrigemColeta.ARQUIVO, ResultadoColeta.NOVA_VERSAO))
    with fabrica() as s:
        assert contar_downloads(s, T1 - timedelta(days=7)) == (2, 1)

# tests/cli/test_consultas.py
def test_coletas_mostra_tentativas(fabrica, url_teste):
    agora = datetime.now(UTC)
    with fabrica.begin() as s:
        registrar_coleta(s, RegistroColeta(agora - timedelta(hours=2), OrigemColeta.DOWNLOAD,
                                           ResultadoColeta.FALHA, status_http=302, erro="status 302"))
        registrar_coleta(s, RegistroColeta(agora - timedelta(hours=1), OrigemColeta.DOWNLOAD,
                                           ResultadoColeta.NOVA_VERSAO, status_http=200,
                                           entraram=3, sairam=1, alterados=2))
    r = runner.invoke(app, ["coletas"], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "302" in r.output and "nova versão" in r.output and "falha" in r.output
    assert "Downloads nos últimos 7 dias: 2, bloqueados (3xx): 1" in r.output

def test_historico_mostra_a_queda_de_preco(fabrica, url_teste, tmp_path):
    barato = LINHA_OK.replace("150.000,00", "140.000,00")
    for i, linha in enumerate((LINHA_OK, barato)):
        arquivo = tmp_path / f"v{i}.csv"
        arquivo.write_bytes(montar_csv(linha))
        runner.invoke(app, ["coletar", "--arquivo", str(arquivo), "--dados-dir", str(tmp_path)], env=_env(url_teste))
    r = runner.invoke(app, ["historico", "1000000000001"], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "entrou" in r.output and "mudou" in r.output
    assert "R$ 150.000,00" in r.output and "R$ 140.000,00" in r.output and AVISO in r.output

def test_historico_numero_desconhecido(fabrica, url_teste):
    r = runner.invoke(app, ["historico", "999"], env=_env(url_teste))
    assert r.exit_code == 1 and "não encontrado" in r.output
```

`runner`, `ENV`, `AVISO` e `_env` vêm de `tests/cli/__init__.py` (Tarefa 6).

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run python -m pytest tests/cli/test_consultas.py tests/adapters/banco/test_repositorio.py -v`
Expected: FAIL (`contar_downloads` não existe; `No such command 'coletas'`).

- [ ] **Step 3: Implementar `contar_downloads` e os dois comandos**

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run python -m pytest -v`
Expected: PASS em tudo.

- [ ] **Step 5: Lint, tipos e commit**

```bash
git add backend/src/radar backend/tests
git commit -m "feat(cli): radar coletas and radar historico"
```

---

### Task 8: Agendamento, documentação e verificação real

**Files:**
- Create: `backend/scripts/agendar-coleta.ps1`
- Modify: `backend/README.md` (hoje vazio), `AGENTS.md` (seção "Rodando e verificando")

**Interfaces:**
- Consumes: o comando `coletar` (Task 6)

- [ ] **Step 1: Escrever `agendar-coleta.ps1`** (não rode: criar uma tarefa no Agendador muda o sistema, então quem roda é o usuário)

O script:
- acha `backend/` por `$PSScriptRoot` e o `uv` com `(Get-Command uv -ErrorAction Stop).Source`;
- cria `dados\logs\` na raiz do repositório;
- a ação é `powershell.exe -NoProfile -WindowStyle Hidden -Command "<comando>"`, e o comando define `$env:PYTHONUTF8='1'`, entra em `backend/` e roda `& '<uv>' run python -m radar coletar *>> '<raiz>\dados\logs\coleta.log'`;
- tem 4 gatilhos diários, em `'00:00','06:00','12:00','18:00'` (`New-ScheduledTaskTrigger -Daily -At`);
- usa `New-ScheduledTaskSettingsSet -StartWhenAvailable`, para rodar quando o PC liga depois de um horário perdido (o intervalo de 60 min impede rodadas em sequência);
- registra com `Register-ScheduledTask -TaskName 'radar-leiloes coletar' -Force` e imprime como ver e remover a tarefa.

- [ ] **Step 2: Atualizar a documentação**

- `backend/README.md`: o que o backend faz em 2 linhas; a primeira vez (`copy .env.example .env` e trocar a senha, `docker compose up -d`, `uv sync`, `uv run python -m alembic upgrade head`); os comandos `coletar`, `funil`, `coletas`, `historico`; como agendar (`powershell -ExecutionPolicy Bypass -File backend\scripts\agendar-coleta.ps1`), como remover (`Unregister-ScheduledTask -TaskName 'radar-leiloes coletar'`) e o que precisa estar ligado (Docker Desktop iniciando com o Windows; a tarefa só roda com o usuário logado); onde fica o log.
- `AGENTS.md`, "Rodando e verificando": troque `uv run radar funil` por `uv run python -m radar ...`, liste `coletar`, `coletas` e `historico`, diga que os testes de banco precisam de `docker compose up -d` e de `RADAR_DATABASE_URL_TESTE`, e tire "Postgres via Docker Compose" do TODO. Em "Armadilhas conhecidas", registre que o download tem intervalo mínimo de 60 minutos e que, para testar, use `coletar --arquivo`.

- [ ] **Step 3: Verificação completa**

Run (em `backend/`): `uv run python -m pytest && uv run ruff check . && uv run ruff format --check . && uv run python -m mypy src tests`
Expected: tudo passa, sem testes de banco pulados (o `.env` local tem `RADAR_DATABASE_URL_TESTE`).

- [ ] **Step 4: Verificação real, com um único download**

Confira antes que `radar coletas` não mostra download na última hora. Depois:
1. `uv run python -m radar coletar` → `nova versão · N entraram, 0 saíram, 0 mudaram`, com N perto do total de imóveis do RS.
2. `uv run python -m radar coletar --arquivo ../dados/caixa/Lista_imoveis_RS.csv` → `sem mudança`.
3. `uv run python -m radar funil` → a mesma tabela que o `funil --arquivo` mostraria.
4. `uv run python -m radar coletas` → 2 linhas, e `Downloads nos últimos 7 dias: 1, bloqueados (3xx): 0`.
5. `uv run python -m radar historico <um número da tabela do funil>` → uma linha `entrou`.

Se o passo 1 voltar com 302, isso não é bug: registre no resumo da tarefa e siga com `--arquivo` usando um CSV que o usuário baixar no navegador.

- [ ] **Step 5: Commit**

```bash
git add backend/scripts/agendar-coleta.ps1 backend/README.md AGENTS.md
git commit -m "docs: scheduled collection script, backend README and run commands"
```

- [ ] **Step 6: Pedir ao usuário para agendar**

Mostre o comando do Step 2 que roda `agendar-coleta.ps1` e peça para o usuário rodar. Depois de um horário agendado, `radar coletas` deve mostrar a tentativa nova.

---

## Fora deste plano (vem nos próximos)

- Preferências, perfis e switches no banco; estados "fora do funil" e "cabe no caixa" gravados (plano 3).
- Fila de verificação e download da matrícula de quem passa na etapa 1 (planos 5 e 6).
- E-mail com novos, quedas de preço e saídas, lendo o histórico deste plano (plano 8).
- CI no GitHub Actions com um Postgres de serviço para os testes de banco, e `pre-commit` (ainda TODO no AGENTS.md).
- API no Docker Compose (plano 5).
