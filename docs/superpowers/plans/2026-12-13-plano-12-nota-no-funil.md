# Plano 12: Localização II — a nota no funil (regras, tabelas e API) — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Duas regras novas na etapa 1: `lugar_evitado` (cidade ou bairro que o usuário marcou "nunca") e `localizacao_fraca` (nota de localização no limite ou abaixo dele). A lista de lugares evitados e os parâmetros da nota ficam no banco, e a API devolve a nota, as parcelas e o link do Google Maps, e recebe "nunca mais este bairro/esta cidade".

**Architecture:** O `core` ganha `regras_localizacao.py`, que transforma a medição gravada pelo plano 11 (avaliada por `avaliar_localizacao`) e a lista de lugares evitados em `Achado`s das duas regras. `aplicar_etapa1` recebe esses dados num pacote opcional (`DadosLocalizacao`), do mesmo jeito que já recebe `status_matricula`; sem o pacote (o `funil --arquivo`), as regras novas não dão achado. Os parâmetros da nota (limite e pontos) vão para `Configuracao.localizacao` e para duas colunas novas da `configuracao`; a lista vai para a tabela nova `lugares_evitados`. A tela (detalhe, botões, Configurações e e-mail) fica para o plano 13: a extensão só ganha os nomes das regras novas, para não quebrar.

**Tech Stack:** o de sempre (Python 3.13, SQLAlchemy 2.1, Alembic, pg8000, FastAPI, Pydantic, Typer; TypeScript e Vitest na extensão). Nada novo.

**Spec:** `docs/superpowers/specs/2026-12-13-localizacao-design.md` (seções 2, 3, 6.4, 6.5, 6.7, 7 e 8). As partes de tela da seção 6.7 ficam para o plano 13.

## Decisões deste plano (o usuário confirma ao revisar)

1. **Calibração depois.** O IBGE está fora do ar e a calibração (plano 11, Task 11) não foi feita. Este plano não depende dos números: os cortes e os pontos padrão continuam os de `core/localizacao.py`, e a calibração só muda constantes ali (com teste). `localizacao_fraca` vem desligada em todos os perfis, então nada sai do funil por causa da nota até o usuário ligar.
2. **Perfis.** `lugar_evitado` ligada nos três perfis (a lista é escolha explícita do usuário); `localizacao_fraca` desligada nos três (spec 6.5). O Conservador deixa de ser `frozenset(Regra)`: passa a ser todas menos `localizacao_fraca`.
3. **Resultado de `localizacao_fraca`**, por imóvel:
   - sem medição gravada (o `localizar` não rodou): `NAO_VERIFICADO`, nota "localização ainda não medida";
   - endereço não achado: `NAO_VERIFICADO`, "endereço não achado no mapa";
   - nota fraca, completa (`parcial` falso) e precisão `NUMERO` ou `NUMERO_VIZINHO`: `ACHOU`, "nota -3 (limite -2)";
   - nota fraca, mas parcial ou achada só pela rua: `NAO_VERIFICADO`, "localização fraca, medida aproximada: nota -3";
   - nota acima do limite: `PASSOU`, "nota 1" (com " (parcial)" quando falta sinal).
   Fonte: `Fonte.MAPAS = "mapas públicos"`.
4. **Resultado de `lugar_evitado`:** `ACHOU` quando a cidade inteira está na lista ou o par cidade + bairro está; `PASSOU` nos outros casos (a lista é completa: não existe "não verificado"). Fonte `Fonte.ANOTACAO`; nota "cidade inteira, marcada em 13/12/2026" ou "bairro Centro, marcado em 13/12/2026". Comparação com `chave_cidade` (`core/geocodificacao.py`) nas duas partes, que já ignora acento, caixa, hífen e apóstrofo.
5. **Parâmetros no banco:** `configuracao.localizacao_limite` (inteiro, padrão −2) e `configuracao.localizacao_pontos` (JSON, faixa → pontos, padrão `{}`). Na leitura, `PONTOS_PADRAO | gravados` (chave desconhecida é ignorada), para que uma faixa nova do código ganhe o padrão. Validação (TOML e API): limite de −20 a 20; pontos de −5 a 5; as faixas `cidade_*` nunca negativas ("cidade parada não é cidade ruim", spec 6.4).
6. **TOML:** a tabela `[localizacao]` é opcional (`limite` e `[localizacao.pontos]`, só as faixas que mudam). Sem ela, o `configurar` mantém o que está no banco. A lista de lugares evitados nunca passa pelo TOML.
7. **API:** `PUT /configuracao` e `POST /configuracao/simular` aceitam `localizacao` opcional; sem ela, valem os parâmetros gravados (a extensão de hoje não manda o campo). Lugares: `GET /lugares-evitados`, `POST /lugares-evitados` (idempotente: o mesmo lugar devolve o que já existe) e `DELETE /lugares-evitados/{id}` (204; 404 se não existe), que serve de "desfazer".
8. **Matrículas:** `documentos._pendentes` passa a usar os mesmos dados de localização, para não baixar matrícula de imóvel em lugar evitado.
9. **Migração 0012** cria `lugares_evitados`, as duas colunas e acrescenta `lugar_evitado` às regras ligadas da linha que já existe (assim o perfil gravado não vira "alterado"). Só é aplicada no banco compartilhado **depois do merge**, com aviso ao usuário.

## Global Constraints

- O `core` não importa banco, HTTP, mapas nem bibliotecas de geometria. Nenhuma IA nas regras novas.
- Na dúvida, o radar mostra: sem nota, sem medição ou com medição aproximada, `localizacao_fraca` nunca dá `ACHOU` (spec 6.5).
- A lista de lugares evitados fica só no banco, nunca no TOML nem no git (spec 2 e 3).
- Toda saída da API com nota leva `ATRIBUICAO_MAPAS` e o `AVISO_TRIAGEM` de `core/resumo.py`.
- A extensão não calcula faixa nem nota: só mostra o que a API devolve. Dinheiro continua texto; a nota e os pontos são inteiros.
- Link do Google Maps: `https://www.google.com/maps/search/?api=1&query=<endereço, bairro, cidade, UF>` com `urllib.parse.quote`; é só um link, nada é lido do Google (spec 6.7).
- Testes só com cidades, bairros e endereços inventados.
- Migração nova só no banco de teste (PostGIS na porta 5433) antes do merge.

## Review Focus

1. **Cidade grafada diferente na lista e no CSV** ("Sant'Ana do Livramento" marcada, "SANTANA DO LIVRAMENTO" no CSV; bairro com acento num e sem no outro): o lugar é reconhecido. Teste na Task 2.
2. **Bairro com o mesmo nome em outra cidade** ("Centro" evitado em Cidade A): um imóvel no Centro da Cidade B continua passando. Teste na Task 2.
3. **`localizacao_fraca` ligada com imóveis sem medição** (mapas não carregados): ninguém sai do funil; o achado é "não verificado". Teste na Task 3.
4. **A extensão de hoje salva a configuração sem o campo `localizacao`:** o limite e os pontos gravados continuam os mesmos depois do `PUT`. Teste na Task 7.
5. **"Nunca mais" clicado duas vezes** (ou com outra grafia do mesmo lugar): uma linha só, sem erro 500. Testes nas Tasks 5 e 7.

---

## Estrutura de arquivos

```
backend/
  preferencias.toml                               # (muda) [localizacao] com o limite padrão
  migrations/versions/0012_lugares_evitados.py    # tabela, colunas e lugar_evitado ligada
  src/radar/
    core/regras.py                                # (muda) 2 regras, perfis
    core/achados.py                               # (muda) Fonte.MAPAS
    core/textos.py                                # (muda) rótulos das regras
    core/regras_localizacao.py                    # LugarEvitado, DadosLocalizacao, achados, link
    core/funil.py                                 # (muda) aplicar_etapa1 com localizacao
    core/configuracao.py                          # (muda) Configuracao.localizacao
    adapters/configuracao.py                      # (muda) ModeloLocalizacao, [localizacao]
    adapters/banco/{modelos.py, repositorio.py}   # (muda) lugares, colunas, medicoes()
    servicos/avaliacao.py                         # (muda) dados_de_localizacao
    servicos/documentos.py                        # (muda) _pendentes com localização
    api/{esquemas.py, montagem.py, app.py}        # (muda) lugares, nota, parâmetros
    cli/main.py                                   # (muda) configurar e configuracao
  tests/...                                       # um arquivo por módulo, como hoje
extension/src/radar/{api.ts, formato.ts}          # (muda) nomes das regras novas
```

---

### Task 1: Regras novas, perfis e rótulos

**Files:**
- Modify: `backend/src/radar/core/regras.py`, `backend/src/radar/core/achados.py`, `backend/src/radar/core/textos.py`
- Test: `backend/tests/core/test_regras.py`, `backend/tests/core/test_achados.py`

**Interfaces:**
- Produces: `Regra.LUGAR_EVITADO = "lugar_evitado"` e `Regra.LOCALIZACAO_FRACA = "localizacao_fraca"`, nessa ordem, no fim do enum; `Fonte.MAPAS = "mapas públicos"`; `ROTULO_REGRA[Regra.LUGAR_EVITADO] = "lugar que você evita"`, `ROTULO_REGRA[Regra.LOCALIZACAO_FRACA] = "localização fraca"`.

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_lugar_evitado_ligada_em_todos_os_perfis():
    for perfil in Perfil:
        assert Regra.LUGAR_EVITADO in REGRAS_POR_PERFIL[perfil]

def test_localizacao_fraca_desligada_em_todos_os_perfis():
    for perfil in Perfil:
        assert Regra.LOCALIZACAO_FRACA not in REGRAS_POR_PERFIL[perfil]

def test_conservador_liga_todas_as_outras():
    assert REGRAS_POR_PERFIL[Perfil.CONSERVADOR] == frozenset(Regra) - {Regra.LOCALIZACAO_FRACA}

def test_todo_regra_tem_rotulo():
    assert set(ROTULO_REGRA) == set(Regra)
```

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/core/test_regras.py -v`
- [ ] **Step 3: Implementar** (o Equilibrado ganha `LUGAR_EVITADO`; o Agressivo vira `frozenset({Regra.LUGAR_EVITADO})`)
- [ ] **Step 4: Rodar a suíte toda** (testes que contam regras ligadas ou listam `Regra` podem precisar do valor novo; ajuste só o esperado, nunca a regra) e commit

```bash
git commit -am "feat(core): avoided-place and weak-location rules with their profiles"
```

---

### Task 2: Achados das regras de localização (core)

**Files:**
- Create: `backend/src/radar/core/regras_localizacao.py`
- Test: `backend/tests/core/test_regras_localizacao.py`

**Interfaces:**
- Consumes: `avaliar_localizacao`, `AvaliacaoLocalizacao`, `Medicao`, `ParametrosLocalizacao`, `PrecisaoEndereco` (`core/localizacao.py`); `chave_cidade` (`core/geocodificacao.py`); `Achado`, `Fonte`, `ResultadoRegra`; `Imovel`
- Produces:
  - `@dataclass(frozen=True) class LugarEvitado`: `id: int`, `cidade: str`, `bairro: str | None` (`None` = a cidade inteira), `criado_em: datetime`
  - `@dataclass(frozen=True) class DadosLocalizacao`: `medicoes: Mapping[str, Medicao]`, `lugares_evitados: Sequence[LugarEvitado]`, `parametros: ParametrosLocalizacao`
  - `lugar_evitado_do_imovel(imovel: Imovel, lugares: Sequence[LugarEvitado]) -> LugarEvitado | None` (a cidade inteira vence o bairro)
  - `achado_lugar_evitado(imovel: Imovel, lugares: Sequence[LugarEvitado]) -> Achado`
  - `achado_localizacao(avaliacao: AvaliacaoLocalizacao | None, limite: int) -> Achado` (decisão 3)
  - `TEXTO_NAO_MEDIDO = "Localização ainda não medida."`
  - `link_google_maps(imovel: Imovel) -> str`

- [ ] **Step 1: Escrever os testes que falham** (cidades e bairros inventados)

```python
def test_cidade_com_apostrofo_e_reconhecida():
    lugares = [LugarEvitado(1, "Sant'Ana do Exemplo", None, QUANDO)]
    a = achado_lugar_evitado(imovel(cidade="SANTANA DO EXEMPLO", bairro="CENTRO"), lugares)
    assert a == Achado(Regra.LUGAR_EVITADO, ResultadoRegra.ACHOU, Fonte.ANOTACAO,
                       "cidade inteira, marcada em 13/12/2026")

def test_bairro_com_acento_e_reconhecido():
    lugares = [LugarEvitado(1, "Cidade Inventada", "Vila São Tal", QUANDO)]
    a = achado_lugar_evitado(imovel(cidade="CIDADE INVENTADA", bairro="VILA SAO TAL"), lugares)
    assert a.resultado is ResultadoRegra.ACHOU and a.nota == "bairro Vila São Tal, marcado em 13/12/2026"

def test_mesmo_bairro_em_outra_cidade_passa():
    lugares = [LugarEvitado(1, "Cidade A", "Centro", QUANDO)]
    a = achado_lugar_evitado(imovel(cidade="CIDADE B", bairro="CENTRO"), lugares)
    assert a.resultado is ResultadoRegra.PASSOU

def test_sem_medicao_nao_verificado():
    assert achado_localizacao(None, -2) == Achado(
        Regra.LOCALIZACAO_FRACA, ResultadoRegra.NAO_VERIFICADO, Fonte.MAPAS,
        "localização ainda não medida")

def test_fraca_completa_pelo_numero_acha():
    a = achado_localizacao(avaliacao(nota=-3, precisao=NUMERO, parcial=False), -2)
    assert a.resultado is ResultadoRegra.ACHOU and a.nota == "nota -3 (limite -2)"

@pytest.mark.parametrize("precisao,parcial", [(RUA, False), (NUMERO, True)])
def test_fraca_aproximada_nao_verificado(precisao, parcial):
    a = achado_localizacao(avaliacao(nota=-3, precisao=precisao, parcial=parcial), -2)
    assert a.resultado is ResultadoRegra.NAO_VERIFICADO
    assert a.nota == "localização fraca, medida aproximada: nota -3"

def test_link_do_google_maps():
    assert link_google_maps(imovel(endereco="RUA INVENTADA, N. 10", bairro="CENTRO",
                                   cidade="CIDADE X", uf="RS")) == (
        "https://www.google.com/maps/search/?api=1&query=RUA%20INVENTADA%2C%20N.%2010%2C%20CENTRO%2C%20CIDADE%20X%2C%20RS")
```

Mais testes: endereço não achado → `NAO_VERIFICADO` "endereço não achado no mapa"; número vizinho fraco e completo → `ACHOU`; nota acima do limite → `PASSOU` "nota 1", e "nota 1 (parcial)" quando parcial; lista vazia → `PASSOU`; cidade inteira e bairro da mesma cidade na lista → a nota fala da cidade inteira.

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/core/test_regras_localizacao.py -v`
- [ ] **Step 3: Implementar** (`quote(texto, safe="")`)
- [ ] **Step 4: Rodar e ver passar; ruff e mypy; commit**

```bash
git add backend/src/radar/core/regras_localizacao.py backend/tests/core/test_regras_localizacao.py
git commit -m "feat(core): findings for avoided places and weak location scores"
```

---

### Task 3: A localização na etapa 1

**Files:**
- Modify: `backend/src/radar/core/funil.py`
- Test: `backend/tests/core/test_funil.py`

**Interfaces:**
- Consumes: Task 2
- Produces:
  - `aplicar_etapa1(..., status_matricula=None, localizacao: DadosLocalizacao | None = None)`: com `localizacao`, cada imóvel ganha os achados de `lugar_evitado` e `localizacao_fraca` (avaliação com `localizacao.parametros`), que reprovam quando a regra está ligada, como os outros achados
  - `ResultadoEtapa1.localizacao: AvaliacaoLocalizacao | None = None` (`None` sem pacote ou sem medição)

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_lugar_evitado_ligado_reprova():
    dados = DadosLocalizacao({}, [LugarEvitado(1, "Cidade Inventada", None, QUANDO)], ParametrosLocalizacao())
    [r] = aplicar_etapa1([imovel_que_passa()], PREFS, CUSTOS, aplicar_perfil(Perfil.AGRESSIVO), localizacao=dados)
    assert r.motivos == (Regra.LUGAR_EVITADO,)

def test_sem_medicao_e_regra_ligada_nao_reprova():
    regras = replace(aplicar_perfil(Perfil.CONSERVADOR), ligadas=frozenset(Regra))
    [r] = aplicar_etapa1([imovel_que_passa()], PREFS, CUSTOS, regras,
                         localizacao=DadosLocalizacao({}, [], ParametrosLocalizacao()))
    assert r.passou and r.localizacao is None

def test_nota_fraca_com_regra_desligada_vira_alerta():
    dados = DadosLocalizacao({"1": medicao_fraca_completa()}, [], ParametrosLocalizacao())
    regras = aplicar_perfil(Perfil.CONSERVADOR)
    [r] = aplicar_etapa1([imovel_que_passa(numero="1")], PREFS, CUSTOS, regras, localizacao=dados)
    assert r.passou and r.localizacao.nota <= -2
    assert alertas(r, regras.ligadas) == (Regra.LOCALIZACAO_FRACA,)

def test_sem_pacote_nao_ha_achado_de_localizacao():
    [r] = aplicar_etapa1([imovel_que_passa()], PREFS, CUSTOS, aplicar_perfil(Perfil.CONSERVADOR))
    assert {a.regra for a in r.achados}.isdisjoint({Regra.LUGAR_EVITADO, Regra.LOCALIZACAO_FRACA})
```

Mais um: pontos trocados nos parâmetros (`ENCHENTE_DENTRO: 0`) mudam a nota em `r.localizacao`.

- [ ] **Step 2: Rodar e ver falhar**
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar a suíte toda e ver passar; commit**

```bash
git commit -am "feat(funnel): apply avoided-place and weak-location rules in stage 1"
```

---

### Task 4: Migração 0012 e parâmetros da nota na configuração

**Files:**
- Create: `backend/migrations/versions/0012_lugares_evitados.py`
- Modify: `backend/src/radar/core/configuracao.py`, `backend/src/radar/adapters/banco/modelos.py`, `backend/src/radar/adapters/banco/repositorio.py`, `backend/tests/conftest.py`
- Test: `backend/tests/adapters/banco/test_migracao.py`, `backend/tests/adapters/banco/test_configuracao_banco.py`

**Interfaces:**
- Produces:
  - `Configuracao.localizacao: ParametrosLocalizacao = field(default_factory=ParametrosLocalizacao)`
  - `ConfiguracaoModelo.localizacao_limite: int` (`server_default="-2"`) e `localizacao_pontos: dict[str, int]` (JSON, `server_default="{}"`)
  - `LugarEvitadoModelo` (`lugares_evitados`): `id` serial, `cidade` text, `bairro` text nulo, `chave_cidade` text, `chave_bairro` text não nulo (`""` = cidade inteira), `criado_em` timestamptz, `UniqueConstraint("chave_cidade", "chave_bairro", name="uq_lugares_evitados_chave")`
  - Migração 0012: cria a tabela e as colunas; `UPDATE configuracao SET regras_ligadas = (regras_ligadas::jsonb || '["lugar_evitado"]')::json WHERE NOT regras_ligadas::jsonb ? 'lugar_evitado'`; o downgrade apaga a tabela e as colunas e tira as duas regras da lista
  - `ler_configuracao` monta `ParametrosLocalizacao(limite, PONTOS_PADRAO | {Faixa(k): v para k conhecido})`; `gravar_configuracao` grava o limite e os pontos inteiros
  - `conftest.fabrica` trunca também `lugares_evitados`

- [ ] **Step 1: Escrever os testes que falham**: `test_migracao_0012_liga_lugar_evitado_na_configuracao_existente` (sobe até 0011, grava a linha com o perfil Conservador antigo, sobe para 0012: `ler_configuracao(...).regras.alterado is False`); `test_migracao_0012_sobe_desce_e_sobe`; o `compare_metadata` passando; `test_grava_e_le_parametros_da_localizacao` (limite −3 e `ENCHENTE_DENTRO: 0` voltam iguais); `test_pontos_gravados_antes_de_faixa_nova_ganham_o_padrao` (JSON com uma faixa só → as outras vêm de `PONTOS_PADRAO`; chave desconhecida ignorada)
- [ ] **Step 2: Rodar e ver falhar** (PostGIS de teste: `RADAR_DATABASE_URL_TESTE=postgresql+pg8000://radar:teste@127.0.0.1:5433/radar_teste`)
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar a suíte de banco e ver passar; commit**

```bash
git commit -am "feat(db): avoided places table and location score parameters"
```

(Inclua a migração nova no `git add`.)

---

### Task 5: Repositório de lugares evitados e medições em lote

**Files:**
- Modify: `backend/src/radar/adapters/banco/repositorio.py`
- Test: `backend/tests/adapters/banco/test_lugares_evitados_banco.py`, `backend/tests/adapters/banco/test_medicoes_banco.py`

**Interfaces:**
- Consumes: Task 4; `LugarEvitado` (Task 2); `chave_cidade`
- Produces:
  - `lugares_evitados(sessao) -> list[LugarEvitado]` (por `criado_em`, depois `id`)
  - `evitar_lugar(sessao, cidade: str, bairro: str | None, agora: datetime) -> LugarEvitado`: procura pela chave; se já existe, devolve o que existe (com a grafia da primeira vez); senão cria
  - `remover_lugar_evitado(sessao, id_: int) -> bool`
  - `medicoes(sessao, numeros: Collection[str] | None = None) -> dict[str, Medicao]` (`ler_medicao` passa a usar a mesma conversão)

- [ ] **Step 1: Escrever os testes que falham**: evitar duas vezes, com grafias diferentes ("Cidade Inventada" e "CIDADE INVENTADA"), dá uma linha só e o mesmo `id`; cidade inteira e bairro da mesma cidade são duas linhas; remover devolve `True` e depois `False`; `medicoes` sem filtro devolve todas e com `["1"]` só a do imóvel 1
- [ ] **Step 2: Rodar e ver falhar**
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git commit -am "feat(db): store avoided places and read location measurements in bulk"
```

---

### Task 6: Serviços, TOML e CLI

**Files:**
- Modify: `backend/src/radar/servicos/avaliacao.py`, `backend/src/radar/servicos/documentos.py`, `backend/src/radar/adapters/configuracao.py`, `backend/src/radar/cli/main.py`, `backend/preferencias.toml`
- Test: `backend/tests/servicos/test_avaliacao.py`, `backend/tests/servicos/test_documentos.py`, `backend/tests/adapters/test_configuracao.py`, `backend/tests/cli/test_configuracao_cli.py`

**Interfaces:**
- Consumes: Tasks 3, 4 e 5
- Produces:
  - `dados_de_localizacao(sessao, configuracao: Configuracao, numeros: Collection[str] | None = None) -> DadosLocalizacao`, usado por `avaliar_ativos`, `avaliar_com_estado` e `documentos._pendentes`
  - `class ModeloLocalizacao(BaseModel)` (extra proibido): `limite: int` (−20 a 20), `pontos: dict[Faixa, int] = {}` (−5 a 5; `cidade_*` ≥ 0, mensagem "a cidade procurada nunca tira ponto"); `def parametros(self) -> ParametrosLocalizacao` (`PONTOS_PADRAO | pontos`)
  - `carregar_configuracao` aceita a tabela `[localizacao]` (e ignora); nova `carregar_localizacao(caminho: Path) -> ParametrosLocalizacao | None` (`None` sem a tabela; mesma mensagem de erro com o campo `localizacao.pontos.xxx`)
  - `configurar` grava `localizacao` do TOML quando ele tem a tabela e mantém a do banco quando não tem; `configuracao` imprime "  nota de localização: limite -2 (parâmetro seu)" e uma linha por faixa com pontos diferentes do padrão
  - `preferencias.toml`: `[localizacao]` com `limite = -2` e um exemplo comentado de `[localizacao.pontos]`

- [ ] **Step 1: Escrever os testes que falham**: `avaliar_com_estado` com um lugar evitado gravado deixa o imóvel `FORA_DO_FUNIL` com o motivo `lugar_evitado`; com uma medição fraca gravada e a regra desligada, o alerta `localizacao_fraca` aparece e `resultado.localizacao.nota` é a da medição; `_pendentes` não devolve o imóvel de cidade evitada; TOML com `[localizacao.pontos] cidade_um = -1` falha com a mensagem; TOML sem a tabela → `None`; `configurar` sem a tabela mantém o limite −3 gravado
- [ ] **Step 2: Rodar e ver falhar**
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar a suíte toda e ver passar; commit**

```bash
git commit -am "feat: location rules in the services, TOML and CLI"
```

---

### Task 7: API

**Files:**
- Modify: `backend/src/radar/api/esquemas.py`, `backend/src/radar/api/montagem.py`, `backend/src/radar/api/app.py`
- Test: `backend/tests/api/test_lugares_api.py`, `backend/tests/api/test_imoveis.py`, `backend/tests/api/test_configuracao_api.py`

**Interfaces:**
- Consumes: Tasks 2, 5 e 6; `ATRIBUICAO_MAPAS`, `TEXTO_PRECISAO`; `AVISO_TRIAGEM`
- Produces:
  - `LugarEvitadoEntrada`: `cidade` (texto sem espaços nas pontas, 1 a 200), `bairro: str | None` (idem); `LugarEvitadoSaida`: `id`, `cidade`, `bairro`, `criado_em` (ISO)
  - `GET /lugares-evitados -> list[LugarEvitadoSaida]`, `POST /lugares-evitados -> LugarEvitadoSaida`, `DELETE /lugares-evitados/{id}` → 204, ou 404 "lugar não está na lista"
  - `ImovelSaida.nota_localizacao: int | None`
  - `DetalheImovelSaida.localizacao: LocalizacaoSaida` com `nota: int | None`, `fraca: bool`, `parcial: bool`, `precisao: str | None` (`None` = não medido), `texto_precisao: str` (`TEXTO_PRECISAO` ou `TEXTO_NAO_MEDIDO`), `parcelas: list[ParcelaLocalizacaoSaida]` (`sinal`, `faixa: str | None`, `pontos: int`, `texto`), `google_maps: str`, `atribuicao: str`, `aviso: str`
  - `ConfiguracaoSaida.localizacao: LocalizacaoConfigSaida` (`limite: int`, `pontos: dict[str, int]`, todas as faixas); `ConfiguracaoEntrada.localizacao: ModeloLocalizacao | None = None`; `configuracao_de(entrada, atual: ParametrosLocalizacao) -> Configuracao`, que usa `atual` quando a entrada não traz `localizacao`

- [ ] **Step 1: Escrever os testes que falham**: `POST` duas vezes com grafias diferentes devolve o mesmo `id` e o `GET` lista um só; `DELETE` dá 204 e depois 404; `POST` com cidade vazia dá 422 com a mensagem em português; depois do `POST`, o imóvel da cidade sai do funil em `GET /imoveis`; o detalhe de um imóvel sem medição tem `nota` nulo, `texto_precisao` "Localização ainda não medida." e o link do Google Maps; com medição, as parcelas e `nota_localizacao` na lista; `PUT /configuracao` sem `localizacao` mantém o limite −3 gravado; com `localizacao`, grava; `pontos` com faixa desconhecida dá 422; `GET /configuracao` traz as 22 faixas
- [ ] **Step 2: Rodar e ver falhar**
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git commit -am "feat(api): avoided places, location score in details and score parameters"
```

---

### Task 8: Nomes das regras na extensão e documentação

**Files:**
- Modify: `extension/src/radar/api.ts`, `extension/src/radar/formato.ts`, `AGENTS.md`, `docs/superpowers/specs/2026-12-13-localizacao-design.md` (andamento)
- Test: o teste de `formato` da extensão

**Interfaces:**
- Produces: `Regra` em TypeScript com `"lugar_evitado" | "localizacao_fraca"`; `REGRAS` com "lugar que você evita" e "localização fraca"; `Configuracao.localizacao?` (opcional) no tipo, só para o tipo espelhar a API

- [ ] **Step 1: Escrever o teste que falha**: `rotuloRegra("lugar_evitado") === "lugar que você evita"` e `rotuloMotivo("localizacao_fraca") === "localização fraca"`
- [ ] **Step 2: Rodar e ver falhar** — `npm test`
- [ ] **Step 3: Implementar**; `AGENTS.md`: a migração 0012, que a lista de lugares evitados fica só no banco e as rotas `/lugares-evitados`
- [ ] **Step 4: `npm run lint`, `npm run typecheck`, `npm test`; commit**

```bash
git commit -am "feat(extension): names for the location rules; docs"
```

---

## Depois do merge (com o autor)

1. `uv run python -m alembic upgrade head` na pasta principal (migração 0012), com o aviso.
2. Quando o IBGE voltar: carga, `localizar` e a calibração (plano 11, Task 11). A calibração pode mudar cortes e pontos padrão em `core/localizacao.py`, com teste.
3. Plano 13: a tela (detalhe, "ver no Google Maps", "nunca mais", Configurações e e-mail).
   - No toast do "nunca mais", só ofereça "desfazer" quando o lugar não estava na lista: o `POST` devolve o lugar que já existia, e o `DELETE` dele apagaria uma marcação antiga.
