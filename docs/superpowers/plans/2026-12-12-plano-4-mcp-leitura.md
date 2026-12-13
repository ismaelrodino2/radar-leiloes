# Plano 4: servidor MCP só de leitura — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `radar mcp` sobe um servidor MCP (stdio) com 5 ferramentas de consulta ao banco do radar, para um assistente de IA responder perguntas como "o que caiu de preço esta semana?". O servidor nunca escreve no banco e nunca aciona coleta.

**Architecture:** Camada nova `radar/mcp/`, ao lado da `cli` e da futura `api`. Ela usa o SDK oficial `mcp` (a classe `MCPServer`, em `mcp.server.mcpserver`; no SDK 2.x ela substitui o antigo `FastMCP`) e só chama funções de leitura do repositório e o serviço `avaliar_ativos` do plano 3. Três barreiras garantem a leitura: as ferramentas são funções fixas, sem SQL vindo de fora; a sessão do banco abre em modo só leitura (`SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY` a cada conexão nova); e um teste falha se `radar.mcp` importar qualquer coisa que grave ou baixe.

**Tech Stack:** o dos planos anteriores mais o pacote `mcp` (SDK Python oficial do Model Context Protocol).

**Spec:** `docs/superpowers/specs/2026-12-12-radar-leiloes-design.md` (seção 15, item 4; seção 16, "MCP que escreve fica para depois"). **Depende dos planos 2 e 3** (histórico, coletas, `ler_configuracao`, `avaliar_ativos`).

## Decisões deste plano (o usuário confirma ao revisar)

1. **5 ferramentas:** `imoveis_que_cabem`, `quedas_de_preco`, `historico_de_preco`, `imoveis_que_sairam`, `ultimas_coletas`.
2. **Transporte stdio**, o padrão para servidor local; o cliente (Claude Code ou Claude Desktop) inicia o processo.
3. **Sessão do banco em modo só leitura, sem criar um usuário novo no Postgres.** Um papel `radar_leitura` exigiria outra senha e scripts de permissão; a sessão só leitura, junto com ferramentas fixas, já resolve para uso local.
4. **`.mcp.json` versionado na raiz**, para o Claude Code achar o servidor neste projeto. Ele não tem segredo: o servidor lê o `.env`. O Claude Code pede aprovação do usuário na primeira vez.
5. **Valores em dinheiro saem como texto** (`"150000.00"`), para o JSON não arredondar o `Decimal`.

## Global Constraints

- Tudo dos planos 2 e 3 continua valendo.
- `radar.mcp` não importa `radar.servicos.coleta`, `radar.adapters.download_caixa`, `radar.cli` nem nenhuma função do repositório cujo nome comece com `gravar_` ou `registrar_`.
- Toda resposta de ferramenta tem o campo `aviso` = `"Estudo e triagem, não assessoria jurídica nem financeira. Desconto sobre a avaliação do banco; confira o valor de mercado."`
- Limites: `dias` de 1 a 90 (padrão 7); `limite` de 1 a 100 (padrão 20 em imóveis e 10 em coletas). Fora disso, a ferramenta devolve um erro que diz a faixa válida.
- Horários saem em ISO 8601 com fuso (`2026-12-12T15:04:00-03:00`), no horário local.
- Nada é escrito em `stdout` além do protocolo MCP: nada de `print` nem saída do `rich` dentro de `radar.mcp`.
- Dado de imóvel só vem do banco; a ferramenta nunca preenche campo que falta.

## Review Focus

1. **Banco vazio ou sem configuração:** cada ferramenta devolve uma lista vazia com `mensagem` explicando o que falta (`radar coletar`, `radar configurar`), em vez de erro de protocolo. Teste na Tarefa 2.
2. **Imóvel que caiu de preço, subiu e caiu de novo dentro da janela:** aparecem as duas quedas, cada uma comparada com o preço imediatamente anterior. Teste na Tarefa 1.
3. **Alguém tenta escrever pela sessão do MCP** (bug futuro, ou ferramenta nova mal feita): o Postgres recusa com erro de transação só leitura. Teste na Tarefa 1.
4. **Número de imóvel com espaços ou zeros à esquerda faltando** (`" 1000000000001 "`): os espaços nas pontas são removidos; número desconhecido devolve lista vazia com `mensagem`. Teste na Tarefa 2.
5. **Banco fora do ar quando o assistente chama a ferramenta:** erro da ferramenta com "rode `docker compose up -d`", sem derrubar o servidor. Teste na Tarefa 2.

---

## Estrutura de arquivos

```
.mcp.json                            # registra o servidor no Claude Code (projeto)
backend/src/radar/
  core/historico.py                  # (muda) QuedaPreco
  adapters/banco/conexao.py          # (muda) criar_engine(..., somente_leitura=False)
  adapters/banco/repositorio.py      # (muda) quedas_de_preco, sairam_desde
  mcp/__init__.py
  mcp/servidor.py                    # criar_servidor, as 5 ferramentas
  cli/main.py                        # (muda) comando mcp
backend/tests/
  adapters/banco/test_leitura.py
  mcp/{__init__.py, test_servidor.py, test_isolamento.py}
```

---

### Task 1: Consultas de queda de preço e saída, e sessão só leitura

**Files:**
- Modify: `backend/src/radar/core/historico.py`, `backend/src/radar/adapters/banco/{conexao.py, repositorio.py}`
- Test: `backend/tests/adapters/banco/test_leitura.py`

**Interfaces:**
- Consumes: `gravar_nova_versao`, `comparar_listas`, `historico_do_imovel` (plano 2)
- Produces:
  - `@dataclass(frozen=True) class QuedaPreco`: `imovel: Imovel` (estado depois da queda), `preco_antes: Decimal`, `quando: datetime`; propriedade `queda_percentual -> Decimal` = `(preco_antes − imovel.preco) / preco_antes × 100`, com 2 casas e `ROUND_HALF_UP`
  - `quedas_de_preco(sessao: Session, desde: datetime) -> list[QuedaPreco]` — eventos `mudou` e `voltou` desde `desde` cujo preço é menor que o do registro anterior do mesmo imóvel; mais recente primeiro
  - `sairam_desde(sessao: Session, desde: datetime) -> list[RegistroHistorico]` — eventos `saiu` desde `desde`, mais recente primeiro, só de imóveis que ainda estão fora da lista
  - `criar_engine(url: str, somente_leitura: bool = False) -> Engine` — com `True`, registra um evento `connect` que roda `SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY` em cada conexão nova (o pg8000 não aceita `options` na conexão)

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_quedas_comparam_com_o_preco_anterior(fabrica):
    im = imovel()
    precos = ["150000.00", "140000.00", "145000.00", "130000.00"]
    for i, p in enumerate(precos):
        _gravar(fabrica, "abcd"[i], T1 + timedelta(hours=6 * i), [replace(im, preco=Decimal(p))])
    with fabrica() as s:
        quedas = quedas_de_preco(s, T1)
    assert [(q.preco_antes, q.imovel.preco) for q in quedas] == [
        (Decimal("145000.00"), Decimal("130000.00")),
        (Decimal("150000.00"), Decimal("140000.00")),
    ]
    assert quedas[1].queda_percentual == Decimal("6.67")

def test_queda_fora_da_janela_nao_aparece(fabrica):
    im = imovel()
    _gravar(fabrica, "a", T1, [im])
    _gravar(fabrica, "b", T1 + timedelta(hours=1), [replace(im, preco=Decimal("1.00"))])
    with fabrica() as s:
        assert quedas_de_preco(s, T1 + timedelta(hours=2)) == []

def test_sairam_so_quem_continua_fora(fabrica):
    a, b = imovel(numero="1"), imovel(numero="2")
    _gravar(fabrica, "a", T1, [a, b])
    _gravar(fabrica, "b", T1 + timedelta(hours=6), [])
    _gravar(fabrica, "c", T1 + timedelta(hours=12), [b])
    with fabrica() as s:
        assert [r.imovel.numero for r in sairam_desde(s, T1)] == ["1"]

def test_sessao_somente_leitura_recusa_escrita(url_teste, engine):
    leitura = criar_engine(url_teste, somente_leitura=True)
    with pytest.raises(DBAPIError, match="read-only"), leitura.begin() as conexao:
        conexao.execute(text("DELETE FROM coletas"))
```

`_gravar` e `T1` vêm de `test_repositorio.py`: mova-os para `tests/adapters/banco/__init__.py`.

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run python -m pytest tests/adapters/banco/test_leitura.py -v`
Expected: FAIL (`ImportError: quedas_de_preco`).

- [ ] **Step 3: Implementar**

`quedas_de_preco` pode usar `lag(preco) OVER (PARTITION BY numero ORDER BY registrado_em, id)` numa subconsulta e filtrar por fora; assim a comparação vê o registro anterior mesmo que ele seja de antes de `desde`.

- [ ] **Step 4: Rodar e ver passar; commit**

Run: `uv run python -m pytest -v` → PASS.
```bash
git add backend/src/radar backend/tests
git commit -m "feat(adapters): price-drop and removed-property queries; read-only database sessions"
```

---

### Task 2: Servidor MCP com as 5 ferramentas

**Files:**
- Create: `backend/src/radar/mcp/{__init__.py, servidor.py}`
- Modify: `backend/pyproject.toml` (via `uv add mcp`)
- Test: `backend/tests/mcp/{__init__.py, test_servidor.py, test_isolamento.py}`

**Interfaces:**
- Consumes: `ler_configuracao`, `avaliar_ativos` (plano 3); `quedas_de_preco`, `sairam_desde` (Task 1); `historico_do_imovel`, `ultimas_coletas`, `contar_downloads` (plano 2)
- Produces:
  - `AVISO: str` (texto das Global Constraints)
  - `criar_servidor(fabrica: sessionmaker[Session]) -> MCPServer` — nome `"radar-leiloes"`, com as ferramentas abaixo; cada uma devolve um `dict` com `itens: list[dict]`, `aviso: str` e, quando a lista está vazia por falta de dado, `mensagem: str`

| Ferramenta | Parâmetros | Cada item |
|---|---|---|
| `imoveis_que_cabem` | `cidade: str \| None = None`, `limite: int = 20` | `numero`, `cidade`, `bairro`, `modalidade`, `preco`, `avaliacao`, `desconto`, `caixa_necessario`, `sobra`, `so_pela_folga`, `alertas` (lista de nomes de regra), `informativos`, `estado` ("cabe no caixa, aguarda verificação"), `observacao` (no Leilão SFI: "preço é o lance mínimo; o lance final pode ser maior"; senão `null`), `link`; ordenado pelo caixa necessário. No nível de cima: `total` (antes do corte de `limite`), `nao_verificado`, `perfil` (com "(alterado)") e `data_geracao`. `cidade` vazia ou só espaços não filtra |
| `quedas_de_preco` | `dias: int = 7`, `limite: int = 20` (1 a 100) | `numero`, `cidade`, `bairro`, `preco_antes`, `preco_depois`, `queda_percentual`, `quando`, `link`; `total` no nível de cima |
| `historico_de_preco` | `numero: str` | `quando`, `evento`, `preco`, `avaliacao`, `desconto`, `modalidade` |
| `imoveis_que_sairam` | `dias: int = 7`, `limite: int = 20` (1 a 100) | `numero`, `cidade`, `bairro`, `ultimo_preco`, `quando`, `link`; `total` no nível de cima |
| `ultimas_coletas` | `limite: int = 10` | `quando`, `origem`, `resultado`, `status_http`, `entraram`, `sairam`, `alterados`, `erro`; e mais `downloads_7_dias` e `bloqueados_7_dias` no nível de cima |

A descrição de cada ferramenta (docstring) diz em uma frase o que ela devolve e que é só leitura. `cidade` é comparada com `normalizar_texto`. `SQLAlchemyError` vira `ToolError(MENSAGEM_BANCO)` (a mesma da CLI, em `radar.core.textos`, com `docker compose up -d` e `alembic upgrade head`); a causa real vai para o log em `stderr`. Todas as ferramentas declaram `readOnlyHint=True` e `openWorldHint=False`.

- [ ] **Step 1: Adicionar a dependência**

Run: `uv add mcp`
Confira na versão instalada os nomes `MCPServer`, `call_tool` e `list_tools` (em `mcp.server.mcpserver`) e ajuste os testes se a API tiver mudado.

- [ ] **Step 2: Escrever os testes que falham**

```python
# tests/mcp/test_servidor.py
def _chamar(servidor, nome, **args):
    return anyio.run(lambda: servidor.call_tool(nome, args))  # devolve o resultado estruturado

def test_lista_as_cinco_ferramentas(fabrica):
    nomes = {t.name for t in anyio.run(criar_servidor(fabrica).list_tools)}
    assert nomes == {"imoveis_que_cabem", "quedas_de_preco", "historico_de_preco",
                     "imoveis_que_sairam", "ultimas_coletas"}

def test_imoveis_que_cabem(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])  # configurar + coletar --arquivo
    r = _resultado(_chamar(criar_servidor(fabrica), "imoveis_que_cabem", cidade="porto alegre"))
    assert r["aviso"] == AVISO
    assert r["itens"][0]["numero"] == "1000000000001"
    assert r["itens"][0]["caixa_necessario"] == "60300.00"

def test_banco_vazio_explica(fabrica):
    r = _resultado(_chamar(criar_servidor(fabrica), "imoveis_que_cabem"))
    assert r["itens"] == [] and "radar configurar" in r["mensagem"]

def test_historico_tira_espacos_e_desconhecido_explica(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    s = criar_servidor(fabrica)
    assert _resultado(_chamar(s, "historico_de_preco", numero=" 1000000000001 "))["itens"][0]["evento"] == "entrou"
    assert "não encontrado" in _resultado(_chamar(s, "historico_de_preco", numero="999"))["mensagem"]

def test_dias_fora_da_faixa(fabrica):
    with pytest.raises(ToolError, match="1 a 90"):
        _chamar(criar_servidor(fabrica), "quedas_de_preco", dias=365)

def test_banco_fora_do_ar():
    fabrica = criar_fabrica(criar_engine("postgresql+pg8000://radar:x@127.0.0.1:1/radar"))
    with pytest.raises(ToolError, match="docker compose up -d"):
        _chamar(criar_servidor(fabrica), "ultimas_coletas")

# tests/mcp/test_isolamento.py
PROIBIDOS = {"radar.servicos.coleta", "radar.adapters.download_caixa", "radar.cli"}

def test_mcp_nao_importa_nada_que_escreve():
    for arquivo in Path(radar.mcp.__file__).parent.glob("*.py"):
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
            if isinstance(no, ast.ImportFrom) and no.module:
                assert no.module not in PROIBIDOS, arquivo
                assert not any(a.name.startswith(("gravar_", "registrar_")) for a in no.names), arquivo
            if isinstance(no, ast.Import):
                assert not {a.name for a in no.names} & PROIBIDOS, arquivo
```

`_resultado` tira o dicionário do retorno de `call_tool` (a forma exata depende da versão do SDK; centralize isso nele). `_preparar` grava a configuração com `gravar_configuracao` e roda `executar_coleta` com `OrigemColeta.ARQUIVO`.

- [ ] **Step 3: Rodar e ver falhar**

Run: `uv run python -m pytest tests/mcp -v`
Expected: FAIL (`ModuleNotFoundError: radar.mcp`).

- [ ] **Step 4: Implementar `criar_servidor` e as ferramentas**

- [ ] **Step 5: Rodar e ver passar; commit**

Run: `uv run python -m pytest -v` → PASS.
```bash
git add backend/src/radar/mcp backend/tests/mcp backend/pyproject.toml backend/uv.lock
git commit -m "feat(mcp): read-only MCP server with five query tools"
```

---

### Task 3: Comando `radar mcp`, registro no Claude Code e verificação real

**Files:**
- Create: `.mcp.json`
- Modify: `backend/src/radar/cli/main.py`, `backend/README.md`, `AGENTS.md`
- Test: `backend/tests/cli/test_mcp_cli.py`

**Interfaces:**
- Consumes: `criar_servidor`, `carregar_ambiente`, `criar_engine(..., somente_leitura=True)`
- Produces: comando `mcp` — carrega o ambiente, cria a fábrica só leitura e chama `criar_servidor(fabrica).run("stdio")`. `AmbienteInvalido` vai para `stderr`, com código 1.

- [ ] **Step 1: Escrever o teste que falha**

```python
def test_mcp_responde_initialize_por_stdio(url_teste, fabrica):
    pedido = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {},
        "clientInfo": {"name": "teste", "version": "0"}}}) + "\n"
    r = subprocess.run([sys.executable, "-m", "radar", "mcp"], input=pedido, capture_output=True,
                       text=True, encoding="utf-8", timeout=30,
                       env={**os.environ, "PYTHONUTF8": "1", "RADAR_DATABASE_URL": url_teste})
    primeira = json.loads(r.stdout.splitlines()[0])
    assert primeira["id"] == 1 and primeira["result"]["serverInfo"]["name"] == "radar-leiloes"
```

Use o `protocolVersion` mais recente que o SDK instalado aceita. O processo termina sozinho quando o `stdin` fecha.

- [ ] **Step 2: Rodar e ver falhar**

Run: `uv run python -m pytest tests/cli/test_mcp_cli.py -v`
Expected: FAIL (`No such command 'mcp'`).

- [ ] **Step 3: Implementar o comando e escrever o `.mcp.json`**

```json
{
  "mcpServers": {
    "radar-leiloes": {
      "command": "uv",
      "args": ["run", "--directory", "backend", "python", "-m", "radar", "mcp"],
      "env": { "PYTHONUTF8": "1" }
    }
  }
}
```

- [ ] **Step 4: Rodar tudo e ver passar**

Run: `uv run python -m pytest && uv run ruff check . && uv run ruff format --check . && uv run python -m mypy src tests` → tudo passa.

- [ ] **Step 5: Documentar e commitar**

No `README.md` do backend: o que o MCP responde, as 5 ferramentas, o `.mcp.json` para o Claude Code, e o trecho equivalente para o `claude_desktop_config.json` do Claude Desktop (com caminho absoluto em `--directory`). Quem edita a configuração do Claude Desktop é o usuário. No `AGENTS.md`: o comando `mcp` e a regra "o MCP só lê".
```bash
git add .mcp.json backend/src/radar/cli backend/tests/cli backend/README.md AGENTS.md
git commit -m "feat(cli): radar mcp command and project MCP registration"
```

- [ ] **Step 6: Verificação real (com o usuário)**

Peça ao usuário para abrir uma sessão nova do Claude Code neste repositório, aprovar o servidor `radar-leiloes` e perguntar "quais imóveis cabem no meu caixa em Porto Alegre?" e "o que caiu de preço esta semana?". Esperado: as respostas citam números de imóveis que existem no `radar funil` e trazem o aviso.

---

## Fora deste plano

- MCP que escreve (anotar, disparar coleta): spec, seção 16.
- Ferramentas sobre verificação, red flags e documentos: entram depois dos planos 5 e 6, se fizerem falta.
