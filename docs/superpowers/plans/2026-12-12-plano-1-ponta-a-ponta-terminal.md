# Plano 1: ponta a ponta no terminal — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `uv run radar funil` baixa o CSV da Caixa do RS, lê, aplica a etapa 1 do funil com preferências fixas num arquivo TOML e lista no terminal os imóveis que passam, com o caixa necessário de cada um.

**Architecture:** Primeiro código do repositório: cria `backend/` como pacote Python `radar` (layout `src/`). O `core` tem as regras puras (imóvel, caixa necessário, etapa 1) e só usa a biblioteca padrão. Os `adapters` fazem o I/O (download com `httpx`, leitura do CSV, leitura do TOML). A `cli` (Typer) liga tudo e imprime com `rich`. Sem banco, sem extensão, sem e-mail.

**Tech Stack:** Python ≥ 3.13 (máquina tem 3.14), `uv`, Typer (traz `rich`), `httpx`, Pydantic v2 (só no adapter de configuração), `tomllib`, `pytest`, `ruff`, `mypy --strict`.

**Spec:** `docs/superpowers/specs/2026-12-12-radar-leiloes-design.md` (seções 3, 4, 8.1, 8.2, 14 e 15). Detalhes da fonte: `docs/produto/recon-caixa-2026-12-12.md`.

## Global Constraints

- TDD em toda tarefa: o teste primeiro, visto falhando, depois o código mínimo.
- `radar.core` importa só a biblioteca padrão: nada de Typer, httpx, Pydantic, rich ou IA. `adapters` e `cli` podem importar o `core`; o `core` nunca importa os dois.
- Dinheiro e percentuais sempre em `Decimal`, nunca `float`. Cada parcela do caixa é arredondada para centavos com `ROUND_HALF_UP`.
- Percentuais em "pontos percentuais" em todo lugar (config, `core`, CSV): `80` quer dizer 80%. O desconto do CSV já vem assim (`47.72`).
- Nomes do domínio em português (`Imovel`, `caixa_disponivel`), como no spec.
- CSV: ISO-8859-1, separador `;`, título na 1ª linha (com a data de geração na 4ª coluna), cabeçalho na 2ª, dados a partir da 4ª; números em formato brasileiro (`316.368,95`), exceto o desconto (`47.72`); textos com espaços sobrando; 12 colunas.
- URL do CSV: `https://venda-imoveis.caixa.gov.br/listaweb/Lista_imoveis_RS.csv`. Uma requisição por execução. Nunca acessar `detalhe-imovel.asp` (bloqueada pelo Radware; política do projeto).
- User-Agent identificável e só ASCII: `radar-leiloes/0.1 (projeto pessoal de estudo; triagem de imoveis)`. Timeout de 30 s.
- O CSV baixado fica em `dados/caixa/Lista_imoveis_RS.csv` na raiz do repositório (`dados/` já é ignorado pelo git). Nunca forçar a adição.
- Testes não usam rede nem arquivos reais: linhas de CSV escritas à mão, com ids fictícios (`1000000000001`…), endereços tipo `RUA EXEMPLO`, sem nome nem CPF (spec, seção 14).
- Reserva para dívidas: 10% da avaliação, sempre (decisão do autor; constante no `core`, não configurável). Manutenção: valor mensal × 12.
- Comissão do leiloeiro: zero em Venda Online e Venda Direta Online; percentual configurável em Leilão SFI e Licitação Aberta.
- Toda listagem no terminal termina com: "Estudo e triagem, não assessoria jurídica nem financeira." e "Desconto sobre a avaliação do banco; confira o valor de mercado."
- Sem segredos neste plano, então nenhum `.env` novo.

## Review Focus

1. **A Caixa devolve uma página HTML (anti-robô, manutenção) em vez do CSV:** erro claro, e o último CSV bom em `dados/` continua intacto. Teste na Tarefa 6.
2. **Uma linha do CSV fora do formato** (colunas a menos, preço que não é número): a linha é pulada e contada, e o resto é processado. Teste na Tarefa 4.
3. **Cidade escrita diferente na configuração** (`porto alegre`, `Porto Alegre `, com ou sem acento): casa com `PORTO ALEGRE` do CSV, tanto no filtro quanto na alíquota de ITBI. Testes nas Tarefas 2 e 3.
4. **Modalidade com texto novo ou variante** (`Leilão SFI - Edital Único`, ou uma que não existe hoje): variantes casam pelo começo do texto; a desconhecida vira `DESCONHECIDA` e paga comissão (lado conservador). Testes nas Tarefas 2 e 4.
5. **Erro de digitação ou valor impossível no TOML** (chave errada, preço mínimo maior que o máximo, 120% financiado): mensagem que nomeia o campo, saída com código 1, sem traceback. Testes nas Tarefas 5 e 7.

---

## Estrutura de arquivos

```
backend/
  pyproject.toml            # projeto uv, dependências, config de ruff/mypy/pytest, script `radar`
  .python-version           # 3.14
  preferencias.toml         # preferências e parâmetros de custo de exemplo (versionado)
  src/radar/
    __init__.py
    core/
      __init__.py
      texto.py              # normalizar_texto
      imovel.py             # Modalidade, Imovel
      preferencias.py       # Preferencias, ParametrosCusto
      caixa.py              # CaixaNecessario, calcular_caixa_necessario
      funil.py              # MotivoReprovacao, ResultadoEtapa1, aplicar_etapa1
    adapters/
      __init__.py
      csv_caixa.py          # ler_numero_br, modalidade_de_texto, LeituraCsv, ler_csv_caixa, CsvInvalido
      download_caixa.py     # URL_CSV_RS, USER_AGENT, criar_cliente, baixar_csv_caixa, ErroDownload
      configuracao.py       # carregar_configuracao, ConfiguracaoInvalida
    cli/
      __init__.py
      main.py               # app Typer, comando `funil`
      formato.py            # formatar_reais, formatar_percentual
  tests/
    __init__.py
    fabricas.py             # imovel(), preferencias(), custos(), montar_csv(), LINHA_OK, TOML_VALIDO
    core/{__init__.py, test_caixa.py, test_funil.py}
    adapters/{__init__.py, test_csv_caixa.py, test_download_caixa.py, test_configuracao.py}
    cli/{__init__.py, test_main.py, test_formato.py}
```

Os comandos `uv` rodam dentro de `backend/`; os de `git`, na raiz do repositório.

---

### Task 1: Esqueleto do backend

**Files:**
- Create: `backend/pyproject.toml`, `backend/.python-version`, `backend/src/radar/__init__.py`, `backend/src/radar/{core,adapters,cli}/__init__.py`, `backend/src/radar/cli/main.py`
- Test: `backend/tests/__init__.py`, `backend/tests/cli/__init__.py`, `backend/tests/cli/test_main.py`

**Interfaces:**
- Produces: `radar.cli.main.app: typer.Typer`, com um `@app.callback()` (para `funil` continuar sendo subcomando) e o comando `funil`; script `radar = "radar.cli.main:app"` no `pyproject.toml`.

- [ ] **Step 1: Criar o projeto com uv**

```powershell
mkdir backend; cd backend   # volte para a raiz antes dos comandos git
uv init --package --name radar --python 3.14 .
uv add typer httpx pydantic
uv add --dev pytest ruff mypy
```

Ajustar o `pyproject.toml`: `requires-python = ">=3.13"`; `[project.scripts] radar = "radar.cli.main:app"`; e a configuração das ferramentas:

```toml
[tool.ruff]
line-length = 100
[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B", "SIM"]

[tool.mypy]
strict = true
plugins = ["pydantic.mypy"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
```

Apagar a função `main` que o `uv init` coloca em `src/radar/__init__.py`.

- [ ] **Step 2: Escrever o teste que falha**

```python
# tests/cli/test_main.py
from typer.testing import CliRunner
from radar.cli.main import app

runner = CliRunner()

def test_help_lista_comando_funil() -> None:
    resultado = runner.invoke(app, ["--help"])
    assert resultado.exit_code == 0
    assert "funil" in resultado.output
```

- [ ] **Step 3: Rodar e ver falhar**

Run: `uv run pytest tests/cli/test_main.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'radar.cli'`.

- [ ] **Step 4: Criar `radar/cli/main.py`**

`app = typer.Typer(no_args_is_help=True)`, um callback vazio com docstring "Radar de imóveis da Caixa (RS)." e `funil() -> None` com docstring "Baixa o CSV da Caixa (RS), aplica a etapa 1 do funil e lista quem passa." e corpo `raise NotImplementedError` (a Tarefa 7 preenche).

- [ ] **Step 5: Rodar tudo e ver passar**

Run: `uv run pytest -v; uv run ruff check .; uv run ruff format --check .; uv run mypy src tests`
Expected: 1 passed; ruff e mypy sem erros. `uv run radar --help` mostra `funil`.

- [ ] **Step 6: Commit**

```powershell
git add backend
git commit -m "chore: cria backend com uv, ruff, mypy, pytest e Typer"
```

Conferir antes que `git status` não mostra `.venv/` nem caches (o `.gitignore` da raiz já cobre).

---

### Task 2: Imóvel, preferências e caixa necessário (core)

**Files:**
- Create: `backend/src/radar/core/texto.py`, `imovel.py`, `preferencias.py`, `caixa.py`
- Test: `backend/tests/fabricas.py`, `backend/tests/core/__init__.py`, `backend/tests/core/test_caixa.py`

**Interfaces:**
- Produces:
  - `normalizar_texto(texto: str) -> str`: tira espaços das pontas, remove acentos (`unicodedata`, NFKD) e aplica `casefold`. `"  São Leopoldo "` → `"sao leopoldo"`.
  - `class Modalidade(StrEnum)`: `VENDA_DIRETA_ONLINE = "Venda Direta Online"`, `VENDA_ONLINE = "Venda Online"`, `LICITACAO_ABERTA = "Licitação Aberta"`, `LEILAO_SFI = "Leilão SFI"`, `DESCONHECIDA = "Desconhecida"`; propriedade `cobra_comissao -> bool` (verdadeira para `LICITACAO_ABERTA`, `LEILAO_SFI` e `DESCONHECIDA`).
  - `@dataclass(frozen=True) class Imovel`: `numero: str`, `uf: str`, `cidade: str`, `bairro: str`, `endereco: str`, `preco: Decimal`, `avaliacao: Decimal`, `desconto: Decimal`, `aceita_financiamento: bool`, `descricao: str`, `modalidade: Modalidade`, `link: str`.
  - `@dataclass(frozen=True) class Preferencias`: `caixa_disponivel: Decimal`, `cidades: frozenset[str]` (vazio = todas), `preco_minimo: Decimal`, `preco_maximo: Decimal`, `desconto_minimo: Decimal`, `financiar: bool`, `percentual_financiado: Decimal`.
  - `@dataclass(frozen=True) class ParametrosCusto`: `itbi_percentual_padrao: Decimal`, `itbi_por_cidade: Mapping[str, Decimal]`, `registro_percentual: Decimal`, `comissao_leiloeiro_percentual: Decimal`, `manutencao_mensal: Decimal`; método `itbi_percentual(cidade: str) -> Decimal` que procura a cidade com `normalizar_texto` dos dois lados e cai no padrão.
  - Em `caixa.py`: `RESERVA_DIVIDAS_PERCENTUAL = Decimal("10")`, `MESES_MANUTENCAO = 12`; `@dataclass(frozen=True) class CaixaNecessario` com `entrada`, `itbi`, `registro`, `comissao`, `reserva_dividas`, `manutencao` (todos `Decimal`) e propriedade `total`; `calcular_caixa_necessario(imovel: Imovel, preferencias: Preferencias, custos: ParametrosCusto) -> CaixaNecessario`.
  - `tests/fabricas.py`: `imovel(**campos) -> Imovel`, `preferencias(**campos) -> Preferencias`, `custos(**campos) -> ParametrosCusto` (com `dataclasses.replace` sobre os padrões abaixo).

Padrões das fábricas (fictícios):
- `imovel`: numero `"1000000000001"`, uf `"RS"`, cidade `"PORTO ALEGRE"`, bairro `"CENTRO"`, endereco `"RUA EXEMPLO, N. 10"`, preco `150000.00`, avaliacao `187500.00`, desconto `20.00`, aceita_financiamento `True`, descricao `"Apartamento, 50.00 de área total, 45.00 de área privativa, 0.00 de área do terreno, 2 qto(s)."`, modalidade `VENDA_DIRETA_ONLINE`, link `"https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel=1000000000001"`.
- `preferencias`: caixa `61000`, cidades `{"Porto Alegre"}`, preço `100000` a `200000`, desconto mínimo `10`, financiar `True`, percentual financiado `80`.
- `custos`: ITBI padrão `2`, ITBI por cidade `{"Porto Alegre": 3}`, registro `1.5`, comissão `5`, manutenção mensal `400`.

- [ ] **Step 1: Escrever os testes que falham** (`tests/core/test_caixa.py`)

```python
def test_caixa_imovel_financiado_em_venda_direta() -> None:
    c = calcular_caixa_necessario(imovel(), preferencias(), custos())
    assert (c.entrada, c.itbi, c.registro, c.comissao, c.reserva_dividas, c.manutencao) == (
        Decimal("30000.00"), Decimal("4500.00"), Decimal("2250.00"),
        Decimal("0.00"), Decimal("18750.00"), Decimal("4800.00"))
    assert c.total == Decimal("60300.00")

def test_leilao_sfi_sem_financiamento_paga_a_vista_e_comissao() -> None:
    i = imovel(cidade="CANOAS", preco=Decimal("100000"), avaliacao=Decimal("120000"),
               aceita_financiamento=False, modalidade=Modalidade.LEILAO_SFI)
    c = calcular_caixa_necessario(i, preferencias(), custos())
    assert c.entrada == Decimal("100000.00")
    assert c.itbi == Decimal("2000.00")          # cidade sem alíquota própria: padrão 2%
    assert c.comissao == Decimal("5000.00")
    assert c.total == Decimal("125300.00")

def test_usuario_que_nao_financia_paga_a_vista() -> None:
    c = calcular_caixa_necessario(imovel(), preferencias(financiar=False), custos())
    assert c.entrada == Decimal("150000.00")

def test_modalidade_desconhecida_paga_comissao() -> None:
    c = calcular_caixa_necessario(imovel(modalidade=Modalidade.DESCONHECIDA), preferencias(), custos())
    assert c.comissao == Decimal("7500.00")

def test_parcelas_arredondadas_para_centavos() -> None:
    c = calcular_caixa_necessario(imovel(preco=Decimal("123456.78")), preferencias(), custos())
    assert c.entrada == Decimal("24691.36")
    assert c.itbi == Decimal("3703.70")

def test_itbi_por_cidade_ignora_caixa_acento_e_espacos() -> None:
    p = custos(itbi_por_cidade={" são leopoldo ": Decimal("2.5")})
    assert p.itbi_percentual("SAO LEOPOLDO") == Decimal("2.5")
    assert p.itbi_percentual("CANOAS") == Decimal("2")
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/core/test_caixa.py -v`
Expected: FAIL com `ModuleNotFoundError` (módulos do `core` ainda não existem).

- [ ] **Step 3: Implementar `texto.py`, `imovel.py`, `preferencias.py` e `caixa.py` com as assinaturas acima**

Entrada = `preco × (100 − percentual_financiado) / 100` só se `preferencias.financiar` e `imovel.aceita_financiamento`; senão, o preço inteiro. ITBI e registro sobre o preço; comissão sobre o preço quando `modalidade.cobra_comissao`; reserva = 10% da avaliação; manutenção = mensal × 12. Cada parcela passa por `quantize(Decimal("0.01"), ROUND_HALF_UP)`.

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/core -v; uv run mypy src tests`
Expected: 6 passed; mypy sem erros.

- [ ] **Step 5: Commit**

```powershell
git add backend/src/radar/core backend/tests
git commit -m "feat(core): imovel, preferencias e caixa necessario"
```

---

### Task 3: Etapa 1 do funil (core)

**Files:**
- Create: `backend/src/radar/core/funil.py`
- Test: `backend/tests/core/test_funil.py`

**Interfaces:**
- Consumes: `Imovel`, `Preferencias`, `ParametrosCusto`, `calcular_caixa_necessario`, `CaixaNecessario`, `normalizar_texto` (Tarefa 2).
- Produces:
  - `class MotivoReprovacao(StrEnum)`: `CIDADE = "cidade"`, `PRECO = "preço"`, `DESCONTO = "desconto"`, `CAIXA = "caixa"`.
  - `@dataclass(frozen=True) class ResultadoEtapa1`: `imovel: Imovel`, `caixa: CaixaNecessario`, `sobra: Decimal` (caixa disponível − total), `motivos: tuple[MotivoReprovacao, ...]`; propriedade `passou -> bool` (sem motivos).
  - `aplicar_etapa1(imoveis: Iterable[Imovel], preferencias: Preferencias, custos: ParametrosCusto) -> list[ResultadoEtapa1]`: um resultado por imóvel, na ordem de entrada, com todos os motivos que se aplicam (não para no primeiro).

Regras: cidade fora de `preferencias.cidades` (comparação com `normalizar_texto`; conjunto vazio aceita todas); preço fora de `[preco_minimo, preco_maximo]` (limites incluídos); desconto abaixo de `desconto_minimo`; total do caixa acima de `caixa_disponivel` (igual passa).

- [ ] **Step 1: Escrever os testes que falham** (`tests/core/test_funil.py`; com as fábricas, o caixa do imóvel padrão é `60300.00`)

```python
def _um(i: Imovel, **prefs: Any) -> ResultadoEtapa1:
    return aplicar_etapa1([i], preferencias(**prefs), custos())[0]

def test_imovel_padrao_passa_com_sobra() -> None:
    r = _um(imovel())
    assert r.passou and r.motivos == ()
    assert r.sobra == Decimal("700.00")

def test_cidade_fora_da_lista() -> None:
    assert _um(imovel(cidade="CANOAS")).motivos == (MotivoReprovacao.CIDADE,)

def test_cidade_casa_sem_caixa_acento_ou_espacos() -> None:
    assert _um(imovel(), cidades=frozenset({" porto alegre "})).passou
    assert _um(imovel(cidade="SÃO LEOPOLDO"), cidades=frozenset({"Sao Leopoldo"})).passou

def test_lista_de_cidades_vazia_aceita_todas() -> None:
    assert _um(imovel(cidade="CANOAS"), cidades=frozenset()).passou

def test_limites_de_preco_incluidos() -> None:
    assert _um(imovel(), preco_minimo=Decimal("150000"), preco_maximo=Decimal("150000")).passou
    assert _um(imovel(), preco_maximo=Decimal("149999.99")).motivos == (MotivoReprovacao.PRECO,)

def test_desconto_abaixo_do_minimo() -> None:
    assert _um(imovel(desconto=Decimal("9.99"))).motivos == (MotivoReprovacao.DESCONTO,)

def test_caixa_igual_ao_disponivel_passa_e_um_centavo_a_menos_reprova() -> None:
    assert _um(imovel(), caixa_disponivel=Decimal("60300.00")).passou
    assert _um(imovel(), caixa_disponivel=Decimal("60299.99")).motivos == (MotivoReprovacao.CAIXA,)

def test_junta_todos_os_motivos() -> None:
    r = _um(imovel(cidade="CANOAS", desconto=Decimal("0")), caixa_disponivel=Decimal("1000"))
    assert set(r.motivos) == {MotivoReprovacao.CIDADE, MotivoReprovacao.DESCONTO, MotivoReprovacao.CAIXA}

def test_mantem_a_ordem_de_entrada() -> None:
    a, b = imovel(numero="1"), imovel(numero="2")
    assert [r.imovel.numero for r in aplicar_etapa1([b, a], preferencias(), custos())] == ["2", "1"]
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/core/test_funil.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'radar.core.funil'`.

- [ ] **Step 3: Implementar `funil.py` com as assinaturas e regras acima**

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/core -v; uv run mypy src tests`
Expected: 15 passed; mypy sem erros.

- [ ] **Step 5: Commit**

```powershell
git add backend/src/radar/core/funil.py backend/tests/core/test_funil.py
git commit -m "feat(core): etapa 1 do funil com motivos de reprovacao"
```

---

### Task 4: Leitura do CSV da Caixa (adapter)

**Files:**
- Create: `backend/src/radar/adapters/csv_caixa.py`
- Test: `backend/tests/adapters/__init__.py`, `backend/tests/adapters/test_csv_caixa.py`; modify `backend/tests/fabricas.py`

**Interfaces:**
- Consumes: `Imovel`, `Modalidade`, `normalizar_texto` (Tarefa 2).
- Produces:
  - `ler_numero_br(texto: str) -> Decimal`: `" 1.316.368,95 "` → `Decimal("1316368.95")`. Levanta `ValueError` se não for número.
  - `modalidade_de_texto(texto: str) -> Modalidade`: compara o começo de `normalizar_texto(texto)` com `"venda direta online"`, `"venda online"`, `"licitacao aberta"`, `"leilao sfi"`; nenhum casou → `DESCONHECIDA`.
  - `class CsvInvalido(Exception)`.
  - `@dataclass(frozen=True) class LeituraCsv`: `imoveis: list[Imovel]`, `ignoradas: int`, `data_geracao: str | None`.
  - `ler_csv_caixa(conteudo: bytes) -> LeituraCsv`.

Regras de `ler_csv_caixa`: decodifica com `iso-8859-1`; usa `csv.reader(..., delimiter=";")`; título na linha 1 (data de geração = 4ª coluna sem espaços, `None` se faltar); confere o cabeçalho na linha 2 (12 colunas e, sem espaços, a 2ª é `UF` e a 3ª é `Cidade`), senão `CsvInvalido("o arquivo não parece o CSV de imóveis da Caixa")`; dados a partir da linha 4. Linha vazia (ou só com `;` e espaços) é pulada sem contar. Linha com número de colunas diferente de 12, ou com preço/avaliação/desconto que não converte, é pulada e soma em `ignoradas`. Todo campo de texto sai com `strip()`. `Financiamento`: `"Sim"` → `True`, qualquer outro valor → `False`. O desconto usa ponto decimal: `Decimal(campo.strip())`.

- [ ] **Step 1: Escrever os testes que falham**

Ajudante em `tests/fabricas.py` (a Tarefa 7 também usa), que monta um CSV fictício no formato real e codifica em latin-1:

```python
TITULO = " Lista de Imóveis da Caixa;;Data de geração:;11/12/2026;;;;;;;"
CABECALHO = (" N° do imóvel;UF;Cidade;Bairro;Endereço;Preço;Valor de avaliação;Desconto;"
             "Financiamento;Descrição;Modalidade de venda;Link de acesso")
LINHA_OK = (" 1000000000001 ;RS ;PORTO ALEGRE ;SÃO JOÃO ; RUA EXEMPLO, N. 10 ;150.000,00;"
            "187.500,00;20.00;Sim;Apartamento, 50.00 de área total, 1 vaga(s) de garagem.;"
            "Venda Direta Online;https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel=1000000000001")

def montar_csv(*linhas: str) -> bytes:
    return "\n".join([TITULO, CABECALHO, "", *linhas, ""]).encode("iso-8859-1")
```

Testes (nomes e asserções):
- `test_le_imovel_com_campos_limpos`: com `montar_csv(LINHA_OK)`, um imóvel com `numero == "1000000000001"`, `cidade == "PORTO ALEGRE"`, `bairro == "SÃO JOÃO"` (acento decodificado), `preco == Decimal("150000.00")`, `avaliacao == Decimal("187500.00")`, `desconto == Decimal("20.00")`, `aceita_financiamento is True`, `modalidade is Modalidade.VENDA_DIRETA_ONLINE`; `ignoradas == 0`; `data_geracao == "11/12/2026"`.
- `test_numero_br`: `ler_numero_br(" 1.316.368,95 ") == Decimal("1316368.95")` e `ler_numero_br("0,00") == Decimal("0.00")`; `ler_numero_br("abc")` levanta `ValueError`.
- `test_modalidades` (parametrizado): `"Leilão SFI - Edital Único"` → `LEILAO_SFI`; `"Licitação Aberta"` → `LICITACAO_ABERTA`; `"Venda Online"` → `VENDA_ONLINE`; `" Venda Direta Online "` → `VENDA_DIRETA_ONLINE`; `"Leilão Judicial"` → `DESCONHECIDA`.
- `test_financiamento_nao`: `LINHA_OK` com `;Sim;` trocado por `;Não;` → `aceita_financiamento is False`.
- `test_linha_quebrada_e_pulada_e_contada`: `montar_csv(LINHA_OK, "1000000000002 ;RS ;CANOAS", LINHA_OK.replace("150.000,00", "abc"))` → 1 imóvel, `ignoradas == 2`.
- `test_linha_vazia_no_fim_nao_conta`: `montar_csv(LINHA_OK, " ;;;;;;;;;;;")` → `ignoradas == 0`.
- `test_arquivo_que_nao_e_o_csv_da_caixa`: `ler_csv_caixa(b"<html><body>Aguarde</body></html>")` levanta `CsvInvalido`.

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/adapters/test_csv_caixa.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'radar.adapters.csv_caixa'`.

- [ ] **Step 3: Implementar `csv_caixa.py` com as assinaturas e regras acima**

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/adapters -v; uv run mypy src tests`
Expected: todos passam; mypy sem erros.

- [ ] **Step 5: Commit**

```powershell
git add backend/src/radar/adapters/csv_caixa.py backend/tests/adapters backend/tests/fabricas.py
git commit -m "feat(adapters): leitura do CSV da Caixa"
```

---

### Task 5: Arquivo de preferências (adapter)

**Files:**
- Create: `backend/src/radar/adapters/configuracao.py`
- Test: `backend/tests/adapters/test_configuracao.py`; modify `backend/tests/fabricas.py`

**Interfaces:**
- Consumes: `Preferencias`, `ParametrosCusto` (Tarefa 2).
- Produces:
  - `class ConfiguracaoInvalida(Exception)`: a mensagem já vem pronta para mostrar ao usuário.
  - `carregar_configuracao(caminho: Path) -> tuple[Preferencias, ParametrosCusto]`.

Formato do TOML: duas tabelas, `[preferencias]` (campos de `Preferencias`, com `cidades` como lista) e `[custos]` (campos de `ParametrosCusto`, com a subtabela `[custos.itbi_por_cidade]`). Ler com `tomllib.loads(texto, parse_float=Decimal)`. Validar com dois modelos Pydantic privados ao módulo, `extra="forbid"`: valores ≥ 0; `percentual_financiado` e todos os percentuais entre 0 e 100; `preco_minimo <= preco_maximo`. Converter os modelos para as dataclasses do `core`. Arquivo ausente, TOML malformado e `ValidationError` viram `ConfiguracaoInvalida`, com o caminho do arquivo e o nome do campo na mensagem (para o Pydantic, montar a partir de `erro["loc"]` e `erro["msg"]` de cada item de `e.errors()`).

- [ ] **Step 1: Escrever os testes que falham**

Os testes escrevem o TOML em `tmp_path`. O TOML válido de base fica em `tests/fabricas.py` como `TOML_VALIDO` (a Tarefa 7 também usa):

```toml
[preferencias]
caixa_disponivel = 61000
cidades = ["Porto Alegre"]
preco_minimo = 100000
preco_maximo = 200000
desconto_minimo = 10
financiar = true
percentual_financiado = 80

[custos]
itbi_percentual_padrao = 2
registro_percentual = 1.5
comissao_leiloeiro_percentual = 5
manutencao_mensal = 400

[custos.itbi_por_cidade]
"Porto Alegre" = 3
```

Testes:
- `test_carrega_arquivo_valido`: o resultado é igual a `(preferencias(), custos())` das fábricas (`registro_percentual == Decimal("1.5")`, sem `float`).
- `test_arquivo_ausente`: `ConfiguracaoInvalida` com o caminho na mensagem.
- `test_toml_malformado`: conteúdo `"[preferencias"` → `ConfiguracaoInvalida`.
- `test_chave_desconhecida`: `caixa_disponivel` trocado por `caixa_disponivle` → `ConfiguracaoInvalida` cuja mensagem contém `caixa_disponivle`.
- `test_preco_minimo_maior_que_maximo`: `preco_minimo = 300000` → `ConfiguracaoInvalida` com `preco_minimo` na mensagem.
- `test_percentual_fora_de_0_a_100`: `percentual_financiado = 120` → `ConfiguracaoInvalida` com `percentual_financiado` na mensagem.
- `test_caixa_negativo`: `caixa_disponivel = -1` → `ConfiguracaoInvalida`.

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/adapters/test_configuracao.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'radar.adapters.configuracao'`.

- [ ] **Step 3: Implementar `configuracao.py` com a assinatura e as regras acima**

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/adapters -v; uv run mypy src tests`
Expected: todos passam; mypy sem erros.

- [ ] **Step 5: Commit**

```powershell
git add backend/src/radar/adapters/configuracao.py backend/tests/adapters/test_configuracao.py backend/tests/fabricas.py
git commit -m "feat(adapters): preferencias e parametros de custo em TOML"
```

---

### Task 6: Download do CSV (adapter)

**Files:**
- Create: `backend/src/radar/adapters/download_caixa.py`
- Test: `backend/tests/adapters/test_download_caixa.py`

**Interfaces:**
- Produces:
  - `URL_CSV_RS = "https://venda-imoveis.caixa.gov.br/listaweb/Lista_imoveis_RS.csv"`
  - `USER_AGENT = "radar-leiloes/0.1 (projeto pessoal de estudo; triagem de imoveis)"`
  - `class ErroDownload(Exception)`: mensagem pronta para o usuário.
  - `criar_cliente(transport: httpx.BaseTransport | None = None) -> httpx.Client`: com o `User-Agent` acima, `timeout=30.0` e `follow_redirects=False` (um redirecionamento é tratado como erro, porque é o sinal do anti-robô).
  - `baixar_csv_caixa(cliente: httpx.Client, destino: Path, url: str = URL_CSV_RS) -> Path`: devolve `destino`.

Regras: cria as pastas de `destino`; qualquer `httpx.HTTPError`, status diferente de 200, ou corpo que, sem espaços no começo, começa com `<` (HTML) vira `ErroDownload` e não toca no arquivo que já existia. Gravação atômica: escreve em `destino.with_suffix(".csv.tmp")` e faz `replace` para `destino`.

- [ ] **Step 1: Escrever os testes que falham**

Os testes usam `httpx.MockTransport` com `criar_cliente(transport=...)`; nada vai para a rede.

- `test_grava_o_csv_e_cria_pastas`: o transporte devolve 200 com `b"Lista;..."`; `baixar_csv_caixa(cliente, tmp_path / "caixa" / "Lista_imoveis_RS.csv")` grava exatamente esses bytes.
- `test_envia_user_agent_identificavel`: o transporte guarda a requisição; `request.headers["User-Agent"] == USER_AGENT` e `str(request.url) == URL_CSV_RS`.
- `test_status_de_erro_mantem_arquivo_anterior`: `destino` já contém `b"antigo"`; transporte devolve 500 → `ErroDownload`, e `destino.read_bytes() == b"antigo"`.
- `test_pagina_html_no_lugar_do_csv`: 200 com `b"  <html>Confirme que voce e humano</html>"` → `ErroDownload`; arquivo anterior intacto.
- `test_redirecionamento_e_erro`: 302 com `Location` para outro host → `ErroDownload`.
- `test_falha_de_rede`: o transporte levanta `httpx.ConnectError("sem rede")` → `ErroDownload`.

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/adapters/test_download_caixa.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'radar.adapters.download_caixa'`.

- [ ] **Step 3: Implementar `download_caixa.py` com as assinaturas e regras acima**

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/adapters -v; uv run mypy src tests`
Expected: todos passam; mypy sem erros.

- [ ] **Step 5: Commit**

```powershell
git add backend/src/radar/adapters/download_caixa.py backend/tests/adapters/test_download_caixa.py
git commit -m "feat(adapters): download do CSV da Caixa com User-Agent e gravacao atomica"
```

---

### Task 7: Comando `radar funil` (CLI) e verificação real

**Files:**
- Create: `backend/src/radar/cli/formato.py`, `backend/preferencias.toml`
- Modify: `backend/src/radar/cli/main.py`, `AGENTS.md` (seção "Rodando e verificando")
- Test: `backend/tests/cli/test_formato.py`, `backend/tests/cli/test_main.py`

**Interfaces:**
- Consumes: `carregar_configuracao`, `ConfiguracaoInvalida` (Tarefa 5); `ler_csv_caixa`, `LeituraCsv`, `CsvInvalido` (Tarefa 4); `criar_cliente`, `baixar_csv_caixa`, `ErroDownload` (Tarefa 6); `aplicar_etapa1`, `ResultadoEtapa1`, `MotivoReprovacao` (Tarefa 3); `Modalidade` (Tarefa 2).
- Produces:
  - `formatar_reais(valor: Decimal) -> str`: `Decimal("60300")` → `"R$ 60.300,00"`; `Decimal("1316368.95")` → `"R$ 1.316.368,95"`; `Decimal("-700")` → `"-R$ 700,00"`.
  - `formatar_percentual(valor: Decimal) -> str`: `Decimal("6.25")` → `"6,25%"`.
  - Em `main.py`: `RAIZ_BACKEND = Path(__file__).resolve().parents[3]`, `CONFIG_PADRAO = RAIZ_BACKEND / "preferencias.toml"`, `DADOS_PADRAO = RAIZ_BACKEND.parent / "dados"`.
  - `funil(arquivo: Path | None = None, config: Path = CONFIG_PADRAO, dados_dir: Path = DADOS_PADRAO) -> None`, opções `--arquivo`, `--config`, `--dados-dir`. Sem `--arquivo`, baixa para `dados_dir / "caixa" / "Lista_imoveis_RS.csv"` com `criar_cliente()` (chamado pelo nome do módulo, para o teste poder trocar) e lê esse arquivo; com `--arquivo`, lê o arquivo dado e não acessa a rede.

O que o comando imprime, nesta ordem (com `rich`):
1. Tabela "Imóveis que cabem no caixa (lista gerada em {data_geracao})", ordenada por caixa necessário crescente. Colunas: Nº (com `[link=URL]` para o link do imóvel), Cidade, Bairro, Modalidade, Preço (com ` *` no fim quando `LEILAO_SFI`), Desconto, Caixa necessário, Sobra. Colunas de valor com `no_wrap=True` e alinhadas à direita.
2. Se ninguém passa, no lugar da tabela: "Nenhum imóvel passa com as preferências atuais."
3. `"{passaram} de {total} imóveis passam na etapa 1."` e, se houver, `"{ignoradas} linhas do CSV ignoradas (formato inesperado)."`
4. `"Reprovados por motivo: cidade {n} · preço {n} · desconto {n} · caixa {n}"` (um imóvel conta em cada motivo que tiver).
5. Notas fixas: "* Leilão SFI: o preço é o lance mínimo do 2º leilão; o lance final pode ser maior." (só se houver SFI na tabela); "Caixa necessário = entrada + ITBI + registro + comissão + reserva de 10% da avaliação para dívidas + 12 meses de manutenção. ITBI, registro, comissão e manutenção são parâmetros seus, em {config}."; "Desconto sobre a avaliação do banco; confira o valor de mercado."; "Estudo e triagem, não assessoria jurídica nem financeira."

`ConfiguracaoInvalida`, `CsvInvalido`, `ErroDownload` e `FileNotFoundError` do `--arquivo` saem como `"Erro: {mensagem}"` no stderr e `typer.Exit(code=1)`, sem traceback.

Conteúdo de `backend/preferencias.toml` (perfil de exemplo do spec; os custos são estimativas marcadas como parâmetros do usuário):

```toml
# Preferências da etapa 1. Perfil de exemplo: troque pelos seus valores.
[preferencias]
caixa_disponivel = 20000
cidades = ["Porto Alegre"]     # lista vazia = todas as cidades do RS
preco_minimo = 100000
preco_maximo = 200000
desconto_minimo = 0            # em %, sobre a avaliação do banco
financiar = true
percentual_financiado = 80     # em %

# Parâmetros seus, não dados do imóvel. São estimativas: confira antes de usar.
[custos]
itbi_percentual_padrao = 3
registro_percentual = 1.5
comissao_leiloeiro_percentual = 5   # só Leilão SFI e Licitação Aberta
manutencao_mensal = 500             # condomínio, IPTU, luz etc. por mês, enquanto não vende ou aluga

[custos.itbi_por_cidade]
"Porto Alegre" = 3
```

- [ ] **Step 1: Escrever os testes de formato que falham** (`tests/cli/test_formato.py`) com os quatro exemplos de `formatar_reais`/`formatar_percentual` acima.

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run pytest tests/cli/test_formato.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'radar.cli.formato'`.

- [ ] **Step 3: Implementar `formato.py`** (formatar com `f"{valor:,.2f}"` e trocar os separadores; sem `locale`, que depende da máquina).

- [ ] **Step 4: Rodar e ver passar**

Run: `uv run pytest tests/cli/test_formato.py -v`
Expected: PASS.

- [ ] **Step 5: Escrever os testes do comando que falham** (em `tests/cli/test_main.py`)

Reusar `montar_csv`, `LINHA_OK` e `TOML_VALIDO` de `tests/fabricas.py`. Chamar sempre com `runner.invoke(app, [...], env={"COLUMNS": "200"})`, para o `rich` não quebrar as colunas. Com esse TOML, o imóvel de `LINHA_OK` tem caixa necessário `R$ 60.300,00` e sobra `R$ 700,00`.

- `test_funil_lista_quem_passa`: CSV com `LINHA_OK` e uma segunda linha igual em Canoas com número `1000000000002`; `--arquivo` e `--config` em `tmp_path`. Código 0; a saída contém `1000000000001`, `R$ 60.300,00`, `R$ 700,00`, `1 de 2 imóveis passam`, `cidade 1`, `Estudo e triagem, não assessoria jurídica nem financeira.`; não contém `1000000000002`.
- `test_funil_sem_ninguem_passando`: TOML com `caixa_disponivel = 1000` → código 0 e `Nenhum imóvel passa com as preferências atuais.`
- `test_funil_marca_leilao_sfi`: linha com `Leilão SFI - Edital Único`, `Financiamento` `Não` e TOML com `caixa_disponivel = 1000000` → a saída contém `lance mínimo do 2º leilão`.
- `test_funil_config_invalida_sai_com_erro`: TOML com `caixa_disponivle` → código 1, `Erro:` e `caixa_disponivle` na saída, e `Traceback` não aparece.
- `test_funil_arquivo_inexistente`: `--arquivo` apontando para um arquivo que não existe → código 1 e `Erro:`.
- `test_funil_baixa_para_dados_dir`: `monkeypatch.setattr("radar.cli.main.criar_cliente", lambda: criar_cliente(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=montar_csv(LINHA_OK)))))`; sem `--arquivo`, com `--dados-dir tmp_path` → código 0 e `tmp_path / "caixa" / "Lista_imoveis_RS.csv"` existe.
- `test_funil_erro_de_download`: o transporte devolve 500 → código 1 e `Erro:`.

- [ ] **Step 6: Rodar e ver falhar**

Run: `uv run pytest tests/cli/test_main.py -v`
Expected: os novos testes FALHAM com `NotImplementedError`; `test_help_lista_comando_funil` continua passando.

- [ ] **Step 7: Implementar `funil` em `main.py` e criar `backend/preferencias.toml`**, com o comportamento descrito acima.

- [ ] **Step 8: Rodar a suíte inteira e as ferramentas**

Run: `uv run pytest -v; uv run ruff check .; uv run ruff format --check .; uv run mypy src tests`
Expected: tudo passa; ruff e mypy sem erros.

- [ ] **Step 9: Verificação real (uma requisição à Caixa)**

Run: `uv run radar funil`
Expected: o arquivo `../dados/caixa/Lista_imoveis_RS.csv` é (re)gravado; a saída mostra `lista gerada em <data>`, `N de ~1.290 imóveis passam`, as contagens por motivo e os avisos. Com o perfil de exemplo (R$ 20 mil), é provável que ninguém passe: isso é resultado válido, não erro. Para ver a tabela, rodar uma vez com um TOML temporário fora do repositório, com `caixa_disponivel = 200000` e `cidades = []`, e conferir 2 ou 3 linhas contra o CSV aberto à mão (preço, desconto, modalidade, link).

Run: `uv run radar funil --arquivo ../dados/caixa/Lista_imoveis_RS.csv`
Expected: mesma saída, sem acessar a rede.

Conferir `git status`: nada de `dados/` aparece.

- [ ] **Step 10: Atualizar "Rodando e verificando" no `AGENTS.md`**

Trocar o TODO do backend pelos comandos reais (rodar em `backend/`): `uv sync`, `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src tests`, `uv run radar funil [--arquivo CAMINHO]`. Manter o TODO do frontend/extensão, do Postgres, do `pre-commit` e do CI.

- [ ] **Step 11: Commit**

```powershell
git add backend AGENTS.md
git commit -m "feat(cli): comando radar funil lista os imoveis que cabem no caixa"
```

---

## Fora deste plano (vem nos próximos)

- Banco, histórico por hash, coleta agendada (plano 2).
- Perfis, switches (financiamento obrigatório, fração ideal pela descrição), folga do perfil Agressivo, achados informativos e preferências no banco (plano 3).
- `pre-commit` e GitHub Actions: não estão na lista do plano 1; entram quando o CI for montado.
