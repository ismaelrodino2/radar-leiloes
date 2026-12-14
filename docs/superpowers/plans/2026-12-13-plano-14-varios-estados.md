# Plano 14: Vários estados e cidades da lista do IBGE — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Escolher um ou mais estados e, em cada um, as cidades da lista oficial do IBGE (vazio = todas). Com isso, a coleta baixa um CSV por estado, e o filtro de cidade, o ITBI por cidade, os lugares evitados e a busca nos mapas passam a levar a UF.

**Architecture:** Um módulo novo do `core` (`municipios.py`) guarda as UFs, o `Municipio` e a busca por nome dentro da UF. A lista real fica num arquivo JSON versionado, que um script gera a partir da API do IBGE. As preferências guardam, por UF, os municípios escolhidos com código e nome, então ler a configuração gravada não precisa da lista. A lista só é usada para validar o que entra (TOML e API) e para a página sugerir as cidades. A coleta continua sendo `executar_coleta` para um estado. Um serviço novo, `coletar_estados`, roda os estados um depois do outro, com pausa entre eles, e para tudo quando há bloqueio.

**Tech Stack:** o de sempre (Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2 com Alembic, httpx; TypeScript, React, shadcn/ui, Vitest e Testing Library). Nada novo.

**Spec:** `docs/superpowers/specs/2026-12-13-varios-estados-design.md` (aprovada em 13/12/2026). Plano anterior: `2026-12-13-plano-13-tela-localizacao.md`.

## Decisões deste plano

1. **A API do IBGE estava fora do ar quando este plano foi escrito.** O arquivo real (`backend/municipios_ibge.json`) é gerado pelo script da Task 1, que o autor roda à mão quando a API voltar. Ele tem que estar commitado **antes de rodar a migração 0013 no banco real** (Task 2, Step 6). Os testes usam a lista inventada de `backend/tests/municipios_exemplo.py` e nunca leem o arquivo real.
2. **O município guardado leva código, nome e UF.** A configuração gravada no banco é JSON com `{"codigo", "nome"}` por UF. Ler a configuração não depende do arquivo do IBGE.
3. **Casar a Caixa com o IBGE** é feito por `chave_cidade` (já existe: sem acento, maiúsculas, apóstrofo e pontuação), sempre dentro da mesma UF. `chave_cidade` passa a tirar qualquer sufixo " - XX" de UF, não só " - RS".
4. **O TOML aceita nomes; a API aceita códigos.** Nos dois casos, o que não existe naquela UF é recusado. Na API, o erro é 422 no campo `preferencias.estados.<UF>.<índice>`, no mesmo formato de hoje (`_erro_de_validacao`).
5. **Sem configuração, o `coletar` recusa** com "Nenhum estado escolhido: rode `radar configurar` antes." e sai com código 1. Isso evita deixar o RS fixo como padrão. O `coletar --arquivo` continua funcionando sem configuração, porque a UF vem do CSV.
6. **Bloqueio** é uma coleta de download com `status_http` entre 300 e 399. Depois de um bloqueio, nenhum estado baixa antes de `intervalo_minimo` contado a partir dele. Fora isso, o intervalo conta por estado.
7. **A pausa entre estados** é `PAUSA_ENTRE_ESTADOS = timedelta(seconds=60)`. A espera é injetada (`esperar`), e os testes não dormem.
8. **A medição nos mapas** acha o município pelo nome **e** pelo prefixo da UF no código IBGE (43 = RS). Um imóvel de um estado sem mapa fica "não achado" e nunca é medido no mapa de outro estado. O `hash_endereco` não muda: a UF de um imóvel não muda, então nada precisa ser medido de novo.
9. **Um número de imóvel guardado com outra UF** faz a coleta daquele estado falhar, com a mensagem `"imóvel {numero} já está guardado como {uf_antiga}; nada foi alterado"`.
10. **Três migrações**, uma por task que muda o banco, para cada task deixar o código e o banco coerentes: `0013_estados_na_configuracao` (Task 2), `0014_uf_nas_coletas` (Task 4) e `0015_uf_nos_lugares_evitados` (Task 6). As linhas que já existem ficam com `RS`.

## Global Constraints

- O `core` não importa banco, HTTP nem framework. A lista de municípios chega ao `core` como objeto `Municipios`.
- O download tem User-Agent identificável (`USER_AGENT` de `download_caixa.py`) e respeita o intervalo mínimo. Os testes nunca acessam a Caixa nem o IBGE.
- Testes só com cidades, bairros e endereços inventados (`tests/municipios_exemplo.py`).
- A página não calcula regra: a lista de UFs e a de municípios vêm da API. "Cidade – UF" é só formatação.
- Vermelho só para risco. Os erros de validação dos formulários continuam a única exceção.
- Nomes de branch e mensagens de commit em inglês; código e textos em português. Sem `Co-Authored-By`.
- O backend roda sempre com `uv run python -m ...` (o Windows bloqueia os `.exe`).

## Review Focus

1. **Cidade com o mesmo nome em dois estados** ("Vila Aurora" em RS e em SP, na lista inventada): o funil, o ITBI, o lugar evitado e a medição nos mapas nunca confundem as duas. Testes nas Tasks 2, 3, 6 e 7.
2. **Bloqueio no meio da rodada** (RS ok, SC 302, SP ainda não baixado): SP não é tentado, os imóveis do RS ficam intactos e a próxima tentativa de qualquer estado espera 60 min. Testes nas Tasks 4 e 5.
3. **Cidade da Caixa escrita de outro jeito** (maiúsculas, sem acento, "SANTANA DO EXEMPLO" contra "Sant'Ana do Exemplo"): casa pelo `chave_cidade`. Quando não casa com nada, a coleta conta e avisa, sem perder o imóvel. Testes nas Tasks 1 e 4.
4. **Configuração salva pela página sem mexer em nada:** o `PUT` com o que o `GET` devolveu (convertido para códigos) não dá 422 e não muda as cidades. Teste na Task 8.
5. **TOML no formato antigo** (`cidades = [...]`): o erro diz como escrever o novo formato, em vez de "campo desconhecido". Teste na Task 2.

---

## Estrutura de arquivos

```
backend/
  municipios_ibge.json                 # novo, gerado pelo script (Task 1), versionado
  scripts/baixar_municipios.py         # novo
  migrations/versions/0013_estados_na_configuracao.py, 0014_uf_nas_coletas.py, 0015_uf_nos_lugares_evitados.py
  preferencias.toml                    # (muda) formato novo
  src/radar/
    core/municipios.py                 # novo: UFS, Municipio, Municipios
    core/geocodificacao.py             # (muda) chave_cidade tira qualquer " - UF"
    core/preferencias.py               # (muda) estados e itbi_por_municipio
    core/funil.py                      # (muda) motivo ESTADO
    core/coleta.py                     # (muda) uf, bloqueio, intervalo
    core/resumo.py                     # (muda) saúde por estado, "Cidade – UF"
    core/regras_localizacao.py         # (muda) LugarEvitado.uf
    adapters/municipios.py             # novo: carregar_municipios
    adapters/configuracao.py           # (muda) TOML novo, resolver_estados/resolver_itbi
    adapters/download_caixa.py         # (muda) url_csv(uf)
    adapters/csv_caixa.py              # (muda) LeituraCsv.uf
    adapters/banco/{modelos.py, repositorio.py}
    adapters/mapas/consultas.py        # (muda) municipio_por_nome com UF
    servicos/{coleta.py, localizacao.py, email.py}
    api/{app.py, esquemas.py, montagem.py}
    cli/main.py
  tests/municipios_exemplo.py          # novo: a lista inventada
extension/src/radar/
  api.ts, formato.ts
  telas/{Configuracoes.tsx, Lista.tsx, Detalhe.tsx, LugaresEvitados.tsx}
  telas/EscolhaDeCidades.tsx           # novo
```

---

### Task 1: Municípios do IBGE (core, arquivo e script)

**Files:**
- Create: `backend/src/radar/core/municipios.py`, `backend/src/radar/adapters/municipios.py`, `backend/scripts/baixar_municipios.py`, `backend/tests/municipios_exemplo.py`
- Modify: `backend/src/radar/core/geocodificacao.py`
- Test: `backend/tests/core/test_municipios.py`, `backend/tests/adapters/test_municipios.py`, `backend/tests/core/test_geocodificacao.py`

**Interfaces:**
- Produces:
  - `UFS: Mapping[str, str]`: as 27 siglas mapeadas para o código IBGE de 2 dígitos (`"RS": "43"`, `"SP": "35"`, `"MG": "31"`…), em ordem alfabética de sigla.
  - `@dataclass(frozen=True, order=True) class Municipio: codigo: str; nome: str; uf: str`. O `codigo` tem 7 dígitos e o `__str__` devolve `"Nome – UF"` (com travessão).
  - `class Municipios`: `__init__(self, itens: Iterable[Municipio])`; `do_estado(uf: str) -> list[Municipio]` (por nome); `por_codigo(codigo: str) -> Municipio | None`; `por_nome(uf: str, nome: str) -> Municipio | None` (compara `chave_cidade`, só naquela UF).
  - `adapters/municipios.py`:
    - `ARQUIVO_MUNICIPIOS: Path` (= `backend/municipios_ibge.json`).
    - `carregar_municipios(caminho: Path = ARQUIVO_MUNICIPIOS) -> Municipios`.
    - `class MunicipiosAusentes(Exception)`, com a mensagem `"Lista de municípios não encontrada em {caminho}: rode `uv run python scripts/baixar_municipios.py` (precisa da API do IBGE)."`.
  - `tests/municipios_exemplo.py`: `MUNICIPIOS_EXEMPLO: Municipios` com "Vila Aurora" (RS 4399001), "Vila Aurora" (SP 3599001), "Serra Inventada" (SP 3599002), "Sant'Ana do Exemplo" (RS 4399002), "São Teste" (MG 3199001) e "Porto Inventado" (RS 4399003). Também `MUNICIPIOS_EXEMPLO_JSON: str` com o mesmo conteúdo no formato do arquivo.
  - O formato do JSON é uma lista de `{"codigo": "4399001", "nome": "Vila Aurora", "uf": "RS"}`, ordenada por UF e por nome.

- [ ] **Step 1: Write the failing tests.**
  - `test_por_nome_so_na_uf`: `por_nome("SP", "VILA AURORA").codigo == "3599001"`, `por_nome("RS", "vila aurora").codigo == "4399001"` e `por_nome("MG", "Vila Aurora") is None`.
  - `test_por_nome_apostrofo_e_acento`: `por_nome("RS", "SANTANA DO EXEMPLO").nome == "Sant'Ana do Exemplo"` e `por_nome("MG", "SAO TESTE").codigo == "3199001"`.
  - `test_do_estado_ordenado`: `[m.nome for m in do_estado("RS")] == ["Porto Inventado", "Sant'Ana do Exemplo", "Vila Aurora"]`.
  - `test_str_do_municipio`: `str(m) == "Vila Aurora – SP"`.
  - `test_ufs`: `len(UFS) == 27` e `UFS["RS"] == "43"`.
  - `test_chave_cidade_qualquer_uf`: `chave_cidade("Vila Aurora - SP") == chave_cidade("Vila Aurora - RS") == "vila aurora"`.
  - No adapter: `test_carregar_municipios` (grava `MUNICIPIOS_EXEMPLO_JSON` em `tmp_path` e lê de volta) e `test_arquivo_ausente` (espera `MunicipiosAusentes` com "baixar_municipios.py" na mensagem).

- [ ] **Step 2: Run** `uv run python -m pytest tests/core/test_municipios.py tests/adapters/test_municipios.py tests/core/test_geocodificacao.py -q`. Expected: FAIL (o módulo não existe).

- [ ] **Step 3: Implement** os módulos acima. Em `chave_cidade`, troque o regex `\s*-\s*rs\s*$` por `\s*-\s*[a-z]{2}\s*$`.

- [ ] **Step 4: Write `scripts/baixar_municipios.py`.**
  - Baixa `https://servicodados.ibge.gov.br/api/v1/localidades/municipios` com httpx, usando o `USER_AGENT` de `download_caixa.py` e timeout de 60 s.
  - Lê `id`, `nome` e `microrregiao.mesorregiao.UF.sigla`. Quando `microrregiao` vier nulo, usa `regiao-imediata.regiao-intermediaria.UF.sigla`.
  - Grava o JSON (UTF-8, `ensure_ascii=False`, indentado) de forma atômica e imprime quantos municípios gravou.
  - Se vierem menos de 5500 municípios, para sem gravar.
  - Não há teste automático, porque o script usa a rede.

- [ ] **Step 5: Run** os testes do Step 2, `uv run ruff check .`, `uv run ruff format --check .` e `uv run python -m mypy src tests`. Expected: PASS.

- [ ] **Step 6: Commit.** `feat: IBGE municipality list and lookup by state`

- [ ] **Step 7 (autor, quando a API do IBGE voltar):** `uv run python scripts/baixar_municipios.py`, confira que imprimiu cerca de 5570 e commite `backend/municipios_ibge.json` (`chore: add IBGE municipality list`).

---

### Task 2: Preferências e custos com UF (core, TOML e banco)

**Files:**
- Create: `backend/migrations/versions/0013_estados_na_configuracao.py`
- Modify: `backend/src/radar/core/preferencias.py`, `backend/src/radar/core/caixa.py`, `backend/src/radar/adapters/configuracao.py`, `backend/src/radar/adapters/banco/modelos.py`, `backend/src/radar/adapters/banco/repositorio.py` (`ler_configuracao`, `gravar_configuracao`), `backend/src/radar/cli/main.py` (`configurar`, `funil --arquivo`, `configuracao`), `backend/preferencias.toml`, `backend/tests/fabricas.py`
- Test: `backend/tests/adapters/test_configuracao.py`, `backend/tests/core/test_caixa.py`, `backend/tests/adapters/banco/test_configuracao_banco.py`, `backend/tests/adapters/banco/test_migracao.py`

**Interfaces:**
- Consumes: `Municipio` e `Municipios` (Task 1).
- Produces:
  - `Preferencias.estados: Mapping[str, frozenset[Municipio]]`, que substitui `cidades`. A chave é a UF, e o conjunto vazio quer dizer todas as cidades.
  - `ParametrosCusto.itbi_por_municipio: Mapping[Municipio, Decimal]`, que substitui `itbi_por_cidade`.
  - `ParametrosCusto.itbi_percentual(uf: str, cidade: str) -> Decimal` casa por UF e `chave_cidade`; sem casamento, vale o padrão. O `caixa.py` passa a chamar com `(imovel.uf, imovel.cidade)`.
  - Em `adapters/configuracao.py`:
    - `resolver_estados(estados: Mapping[str, Sequence[str]], municipios: Municipios) -> dict[str, frozenset[Municipio]]`;
    - `resolver_itbi(itbi: Mapping[str, Decimal], municipios: Municipios) -> dict[Municipio, Decimal]`.

    Cada item pode ser um código de 7 dígitos ou um nome. A chave do ITBI é `"Nome - UF"` ou o código.
  - `class ItemInvalido(ValueError)`, com `caminho: tuple[str | int, ...]` (ex.: `("estados", "RS", 0)`) e uma destas mensagens prontas: `"{valor}: não existe em {UF} na lista do IBGE"`, `"{UF}: estado desconhecido"` ou `"escolha pelo menos um estado"`.
  - `carregar_configuracao(caminho: Path, municipios: Municipios) -> tuple[Preferencias, ParametrosCusto]`. No TOML, os estados ficam na tabela `[preferencias.estados]`, com uma lista de nomes por UF.
  - Colunas de `configuracao`:
    - `estados`: JSON `{"RS": [{"codigo": "4314902", "nome": "Porto Alegre"}]}`;
    - `itbi_por_municipio`: JSON `[{"codigo", "nome", "uf", "percentual"}]`.

    Saem `cidades` e `itbi_por_cidade`.
  - Migração 0013:
    - Lê o JSON de municípios em `os.environ.get("RADAR_MUNICIPIOS_ARQUIVO")` ou, sem a variável, em `Path(__file__).parents[2] / "municipios_ibge.json"`.
    - Cada nome em `cidades` e nas chaves de `itbi_por_cidade` vira o município do RS pelo `chave_cidade`.
    - Um nome sem casamento para a migração com `RuntimeError("cidade gravada sem par no IBGE (RS): {nome}; corrija a configuração e rode de novo")`.
    - Sem o arquivo, ela para com a mesma mensagem de `MunicipiosAusentes`.
    - O `downgrade` faz o caminho inverso, guardando só os nomes.

- [ ] **Step 1: Write the failing tests.**
  - `test_toml_estados`: com `RS = ["Vila Aurora"]` e `SP = []`, `prefs.estados == {"RS": frozenset({<4399001>}), "SP": frozenset()}`.
  - `test_toml_cidade_de_outro_estado`: `MG = ["Vila Aurora"]` dá `ConfiguracaoInvalida` com "Vila Aurora: não existe em MG na lista do IBGE".
  - `test_toml_sem_estado`: `[preferencias.estados]` vazio dá "escolha pelo menos um estado".
  - `test_toml_formato_antigo`: `cidades = ["Porto Alegre"]` dá uma mensagem que contém "[preferencias.estados]".
  - `test_itbi_por_municipio`: com `"Vila Aurora - SP" = 2`, `itbi_percentual("SP", "VILA AURORA") == 2` e `itbi_percentual("RS", "Vila Aurora") ==` o padrão.
  - No banco (pulados sem `RADAR_DATABASE_URL_TESTE`):
    - `test_configuracao_ida_e_volta`: grava `{"RS": {4399001}, "SP": set()}` com ITBI e lê igual.
    - `test_migracao_0013_converte_cidades`: a partir da 0012, com `cidades=["Vila Aurora"]` e `RADAR_MUNICIPIOS_ARQUIVO` apontando para `MUNICIPIOS_EXEMPLO_JSON` gravado em `tmp_path`, dá `estados == {"RS": [{"codigo": "4399001", "nome": "Vila Aurora"}]}`.
    - `test_migracao_0013_cidade_sem_par`: dá o `RuntimeError`, com o nome no texto.

- [ ] **Step 2: Run** `uv run python -m pytest tests/adapters/test_configuracao.py tests/core/test_caixa.py tests/adapters/banco/test_configuracao_banco.py tests/adapters/banco/test_migracao.py -q`. Expected: FAIL.

- [ ] **Step 3: Implement.**
  - `ModeloPreferencias.estados: dict[str, list[str]]` (a chave é validada contra `UFS`). `ModeloCustos.itbi_por_cidade: dict[str, _Percentual]` continua com esse nome no TOML.
  - A resolução vem depois do Pydantic, com `resolver_*`.
  - Para o formato antigo, um `model_validator(mode="before")` que, ao ver `cidades`, levanta `"o campo cidades mudou: use a tabela [preferencias.estados], com uma lista de cidades por UF (ex.: RS = [\"Porto Alegre\"])"`.
  - O `configurar` carrega `carregar_municipios()` e passa a lista adiante.
  - Atualize `backend/preferencias.toml` para `[preferencias.estados] RS = ["Porto Alegre"]` e `"Porto Alegre - RS" = 3`.
  - A API ainda monta `Preferencias` a partir de `cidades`. Nesta task, ela só precisa continuar compilando: `montagem.py` converte para `estados={}`, e a Task 8 a refaz. Marque com `xfail(reason="Task 8")` os testes de `tests/api/test_configuracao_api.py` que quebrarem, e tire as marcas na Task 8.

- [ ] **Step 4: Run** `uv run python -m pytest -q` e `uv run python -m mypy src tests`. Expected: PASS (com os `xfail` da API).

- [ ] **Step 5: Commit.** `feat: preferences and ITBI keyed by state and municipality`

- [ ] **Step 6 (autor, depois da Task 1, Step 7):** `uv run python -m alembic upgrade head` no banco real e depois `uv run python -m radar configuracao`. Expected: aparece "Porto Alegre – RS".

---

### Task 3: Funil com estado

**Files:**
- Modify: `backend/src/radar/core/funil.py` e os lugares onde os motivos ganham rótulo (procure `MotivoReprovacao` e `"cidade"` em `backend/src/radar` e em `extension/src/radar`)
- Test: `backend/tests/core/test_funil.py`

**Interfaces:**
- Consumes: `Preferencias.estados` (Task 2).
- Produces: `MotivoReprovacao.ESTADO = "estado"`, com o rótulo de tela "estado fora da lista". A ordem do enum fica `ESTADO, CIDADE, PRECO, DESCONTO, CAIXA`.

- [ ] **Step 1: Write the failing tests.**
  - `test_estado_fora_da_lista`: um imóvel de MG com `estados={"RS": frozenset()}` tem `ESTADO` nos motivos e não tem `CIDADE`.
  - `test_estado_sem_cidades_aceita_todas`: um imóvel de SP em "QUALQUER", com `{"SP": frozenset()}`, não tem motivo de local.
  - `test_mesmo_nome_outro_estado`: com `{"RS": {Vila Aurora RS}, "SP": {Serra Inventada SP}}`, um imóvel de SP em "VILA AURORA" leva `CIDADE`.

- [ ] **Step 2: Run** `uv run python -m pytest tests/core/test_funil.py -q`. Expected: FAIL.

- [ ] **Step 3: Implement `_motivo_de_local(imovel: Imovel, estados: Mapping[str, frozenset[Municipio]]) -> MotivoReprovacao | None`** em `funil.py`.
  - Se a UF do imóvel não está em `estados`, devolve `ESTADO`.
  - Se o conjunto da UF não está vazio e nenhum município tem `chave_cidade(m.nome) == chave_cidade(imovel.cidade)`, devolve `CIDADE`.

- [ ] **Step 4: Run** `uv run python -m pytest -q` e, em `extension/`, `npm test`. Expected: PASS.

- [ ] **Step 5: Commit.** `feat: funnel rejects properties from states not chosen`

---

### Task 4: Coleta de um estado

**Files:**
- Create: `backend/migrations/versions/0014_uf_nas_coletas.py`
- Modify: `backend/src/radar/core/coleta.py`, `backend/src/radar/adapters/csv_caixa.py`, `backend/src/radar/adapters/download_caixa.py`, `backend/src/radar/adapters/banco/{modelos.py, repositorio.py}`, `backend/src/radar/servicos/coleta.py`, `backend/src/radar/cli/main.py` (só o que quebrar na assinatura; o comando muda na Task 5)
- Test: `backend/tests/core/test_coleta.py`, `backend/tests/adapters/test_csv_caixa.py`, `backend/tests/adapters/test_download_caixa.py`, `backend/tests/servicos/test_coleta.py`, `backend/tests/adapters/banco/test_migracao.py`

**Interfaces:**
- Consumes: `Municipios` (Task 1).
- Produces:
  - Colunas novas:
    - `versoes_csv.uf`: String(2), não nula;
    - `coletas.uf`: String(2), nula (uma coleta por arquivo que falhou antes de ler o CSV não tem UF).

    A migração 0014 preenche as linhas que já existem com `RS`.
  - `RegistroColeta.uf: str | None = None` e `VersaoCsv.uf: str`.
  - `LeituraCsv.uf: str | None`: a UF única do CSV. Um CSV com mais de uma UF dá `CsvInvalido("o CSV tem mais de um estado: {ufs}")`.
  - `url_csv(uf: str) -> str` (`.../Lista_imoveis_{uf}.csv`). `URL_CSV_RS` sai, e `baixar_csv_caixa(cliente, destino, url)` passa a exigir a `url`.
  - `foi_bloqueio(registro: RegistroColeta) -> bool`: verdadeiro para um download com `300 <= status_http < 400`.
  - `proximo_download_liberado(ultima_do_estado: datetime | None, ultimo_bloqueio: datetime | None, agora: datetime, intervalo: timedelta) -> datetime | None`: devolve o mais tarde dos dois limites, ou `None` se já está liberado.
  - Repositório:
    - `ultima_versao(sessao, uf)`;
    - `imoveis_ativos(sessao, uf: str | None = None)`;
    - `numeros_fora_da_lista(sessao, uf)`;
    - `ultima_tentativa_download(sessao, uf)`;
    - `ultimo_bloqueio(sessao) -> datetime | None`;
    - `ufs_guardadas(sessao, numeros: Iterable[str]) -> dict[str, str]`;
    - `ultima_coleta(sessao, uf) -> RegistroColeta | None`;
    - `ultima_coleta_ok(sessao, uf) -> RegistroColeta | None`.
  - `executar_coleta(fabrica, obter_csv, origem, dados_dir, agora, intervalo_minimo, uf: str | None, municipios: Municipios) -> RelatorioColeta`.
    - `uf` é obrigatória no download e fica `None` com `--arquivo`; nesse caso vale a UF do CSV.
    - Se a UF do CSV for diferente da esperada, a coleta falha com `"CSV de {uf_csv}, esperado {uf}; nada foi alterado"`.
  - `RelatorioColeta.cidades_sem_par: int`: quantos imóveis do CSV têm cidade que não casa com `municipios.por_nome`. Esses imóveis são gravados mesmo assim.

- [ ] **Step 1: Write the failing tests.**
  - `test_proximo_download_respeita_bloqueio`: com a última tentativa do estado há 2 h, um bloqueio há 10 min e intervalo de 60 min, o download fica liberado em bloqueio + 60 min.
  - `test_foi_bloqueio`: 302 → True; 500 → False; origem arquivo → False.
  - `test_csv_duas_ufs`: um CSV com RS e SP dá `CsvInvalido`.
  - `test_url_csv`: `url_csv("SP").endswith("Lista_imoveis_SP.csv")`.
  - No banco:
    - `test_coleta_de_sp_nao_mexe_no_rs`: com o RS gravado, uma coleta de SP (que não tem os imóveis do RS) deixa os imóveis do RS ativos, e `sairam == 0`.
    - `test_numero_com_outra_uf`: o imóvel `123`, guardado como RS, chega no CSV de SP. A coleta falha com "imóvel 123 já está guardado como RS" e nada é gravado.
    - `test_mesmo_hash_por_estado`: um hash igual ao da última versão **do mesmo estado** dá SEM_MUDANCA. Igual ao de outro estado não conta.
    - `test_cidades_sem_par`: um imóvel do CSV na cidade "INEXISTENTE" dá `cidades_sem_par == 1`, e o imóvel fica gravado.
    - `test_migracao_0014_preenche_rs`: as coletas e versões que já existiam ficam com `uf == "RS"`.

- [ ] **Step 2: Run** `uv run python -m pytest tests/core/test_coleta.py tests/adapters tests/servicos/test_coleta.py -q`. Expected: FAIL.

- [ ] **Step 3: Implement.** O teste de hash, a comparação e a gravação ficam restritos à UF, e o registro de coleta leva a UF. Até a Task 5, o `coletar` do CLI passa `uf="RS"` no download.

- [ ] **Step 4: Run** `uv run python -m pytest -q`. Expected: PASS.

- [ ] **Step 5: Commit.** `feat: collect and compare one state at a time`

---

### Task 5: Rodada de vários estados e o comando `coletar`

**Files:**
- Modify: `backend/src/radar/servicos/coleta.py`, `backend/src/radar/cli/main.py`
- Test: `backend/tests/servicos/test_coleta.py`, `backend/tests/cli/test_coletar.py`

**Interfaces:**
- Consumes: `executar_coleta`, `foi_bloqueio`, `url_csv` e `ColetaAdiada` (Task 4).
- Produces:
  - `PAUSA_ENTRE_ESTADOS = timedelta(seconds=60)`.
  - `@dataclass(frozen=True) class ResultadoEstado: uf: str; relatorio: RelatorioColeta | None; adiada_ate: datetime | None; pulado_por_bloqueio: bool`.
  - `coletar_estados(fabrica, baixar: Callable[[str], bytes], ufs: Sequence[str], municipios: Municipios, dados_dir: Path, relogio: Callable[[], datetime], intervalo_minimo: timedelta, esperar: Callable[[timedelta], None]) -> list[ResultadoEstado]`.
    - Roda as UFs em ordem alfabética.
    - Chama `esperar(PAUSA_ENTRE_ESTADOS)` entre dois downloads que de fato aconteceram.
    - Depois de um relatório com `foi_bloqueio`, as UFs que faltam saem com `pulado_por_bloqueio=True`, sem chamar `baixar`.
    - Um `ColetaAdiada` vira `adiada_ate`, e a rodada segue para a próxima UF.

- [ ] **Step 1: Write the failing tests** (no serviço, com `baixar` e `esperar` de mentira e o banco de teste).
  - `test_rodada_para_no_bloqueio`: UFs RS, SC e SP. RS dá certo e SC levanta `ErroDownload(status_http=302)`. Espera `baixar` chamado com `["RS", "SC"]`, SP com `pulado_por_bloqueio` e os imóveis do RS ainda ativos.
  - `test_pausa_entre_downloads`: com três UFs que dão certo, `esperar` é chamado 2 vezes, com 60 s.
  - `test_falha_que_nao_e_bloqueio_segue`: um CSV inválido em RS não impede SC.
  - No CLI:
    - `test_coletar_sem_configuracao`: sai com código 1 e "Nenhum estado escolhido".
    - `test_coletar_imprime_por_estado`: uma linha por UF ("RS · nova versão · 3 entraram…" e "SP · pulado: a Caixa bloqueou o download de SC; tente depois das HH:MM").
    - `test_coletar_arquivo_usa_uf_do_csv`: funciona sem configuração.

- [ ] **Step 2: Run** `uv run python -m pytest tests/servicos/test_coleta.py tests/cli/test_coletar.py -q`. Expected: FAIL.

- [ ] **Step 3: Implement** `coletar_estados` e troque o `coletar` do CLI.
  - As UFs vêm de `ler_configuracao(...).preferencias.estados`.
  - O arquivo baixado vai para `dados_dir / "caixa" / f"Lista_imoveis_{uf}.csv"`.
  - `esperar` é `lambda d: time.sleep(d.total_seconds())`.
  - O comando sai com código 1 se algum estado falhou ou foi pulado.
  - As cidades sem par aparecem como "N imóveis de {UF} com cidade fora da lista do IBGE".
  - A localização e as matrículas continuam rodando uma vez, depois da rodada, se algum estado deu certo.

- [ ] **Step 4: Run** `uv run python -m pytest -q`. Depois, à mão: `uv run python -m radar coletar --arquivo dados/caixa/Lista_imoveis_RS.csv`. Expected: PASS, e a coleta do arquivo funciona como antes.

- [ ] **Step 5: Commit.** `feat: collect every chosen state in one run, stopping on a block`

---

### Task 6: Lugares evitados com UF

**Files:**
- Create: `backend/migrations/versions/0015_uf_nos_lugares_evitados.py`
- Modify: `backend/src/radar/core/regras_localizacao.py`, `backend/src/radar/adapters/banco/{modelos.py, repositorio.py}` (`evitar_lugar`, `_lugar_evitado`), `backend/src/radar/api/esquemas.py` e `app.py` (rotas de lugares evitados)
- Test: `backend/tests/core/test_regras_localizacao.py`, `backend/tests/adapters/banco/test_lugares_evitados_banco.py`, `backend/tests/api/test_lugares_api.py`

**Interfaces:**
- Produces:
  - `lugares_evitados.uf`: String(2), não nula, preenchida com `RS` nas linhas que já existem. A constraint única passa a ser `(uf, chave_cidade, chave_bairro)`.
  - `LugarEvitado.uf: str`, posto antes de `cidade`.
  - `evitar_lugar(sessao, uf: str, cidade: str, bairro: str | None, agora: datetime) -> tuple[LugarEvitado, bool]`.
  - `LugarEvitadoEntrada.uf` e `LugarEvitadoSaida.uf`: obrigatórias e validadas contra `UFS`. Uma UF inválida dá 422 no campo `uf`.

- [ ] **Step 1: Write the failing tests.**
  - `test_evitado_so_na_mesma_uf`: Vila Aurora evitada no RS não pega um imóvel de Vila Aurora em SP.
  - No banco: `test_mesma_cidade_duas_ufs`: evitar Vila Aurora no RS e em SP dá duas linhas, as duas com `novo=True`.
  - Na API: `test_post_sem_uf_422`.

- [ ] **Step 2: Run** os três arquivos de teste. Expected: FAIL.

- [ ] **Step 3: Implement.** A comparação em `lugar_evitado_do_imovel` passa a exigir `lugar.uf == imovel.uf`.

- [ ] **Step 4: Run** `uv run python -m pytest -q`. Expected: PASS.

- [ ] **Step 5: Commit.** `feat: avoided places keyed by state`

---

### Task 7: Medição nos mapas só no estado do imóvel

**Files:**
- Modify: `backend/src/radar/adapters/mapas/consultas.py`, `backend/src/radar/servicos/localizacao.py`
- Test: `backend/tests/adapters/banco/test_consultas_mapas.py`, `backend/tests/servicos/test_localizacao.py`

**Interfaces:**
- Consumes: `UFS` (Task 1).
- Produces:
  - `municipio_por_nome(conexao, uf: str, cidade: str) -> str | None`: filtra `codigo LIKE :prefixo || '%'`, com `prefixo = UFS[uf]`.
  - `medir_endereco(conexao, uf: str, cidade: str, bairro: str, endereco: str, ponto: Ponto | None = None) -> Medicao`. Quem chama passa `imovel.uf`.

- [ ] **Step 1: Write the failing tests** (com o mapa inventado de `tests/mapas_exemplo.py`).
  - `test_municipio_de_outra_uf_nao_casa`: uma cidade do mapa de exemplo, pedida com `uf="SP"`, devolve `None`.
  - `test_imovel_de_sp_fica_nao_achado`: um imóvel de SP com o mesmo nome de uma cidade do mapa sai `NAO_ACHADO`, sem sinais medidos.

- [ ] **Step 2: Run** os dois arquivos. Expected: FAIL.

- [ ] **Step 3: Implement.** Se `mapas_exemplo.py` usa códigos que não começam por 43, troque os códigos inventados por 43xxxxx.

- [ ] **Step 4: Run** `uv run python -m pytest -q`. Expected: PASS.

- [ ] **Step 5: Commit.** `fix: measure location only against maps of the property's state`

---

### Task 8: API: configuração, municípios, UF na lista e saúde por estado

**Files:**
- Modify: `backend/src/radar/api/esquemas.py`, `backend/src/radar/api/montagem.py`, `backend/src/radar/api/app.py`, `backend/src/radar/core/resumo.py` (`saude_do_radar`, `ItemResumo`), `backend/src/radar/servicos/email.py`, `backend/src/radar/cli/main.py` (`radar api`, `coletas`)
- Test: `backend/tests/api/test_configuracao_api.py`, `backend/tests/api/test_imoveis.py`, `backend/tests/core/test_resumo.py`, `backend/tests/servicos/test_email.py`, `backend/tests/cli/test_consultas.py`

**Interfaces:**
- Consumes: `Municipios`, `resolver_estados`, `resolver_itbi` e `ItemInvalido` (Tasks 1 e 2); `ultima_coleta` e `ultima_coleta_ok` por UF (Task 4).
- Produces:
  - `criar_app(..., municipios: Municipios)`. O `radar api` passa `carregar_municipios()`.
  - Entrada: `preferencias.estados: dict[str, list[str]]` (códigos) e `custos.itbi_por_municipio: dict[str, str]` (código → percentual).
  - Saída:
    - `preferencias.estados: dict[str, list[{codigo, nome}]]`;
    - `custos.itbi_por_municipio: list[{codigo, nome, uf, percentual}]`;
    - `ufs_disponiveis: list[str]`, que é ignorado na entrada, como `localizacao.faixas`.
  - `ItemInvalido` vira 422, no campo `preferencias.estados.<UF>.<i>` ou `custos.itbi_por_municipio.<código>`.
  - `GET /municipios/{uf}` devolve `[{codigo, nome}]`, ordenado por nome. Uma UF desconhecida dá 404 "estado desconhecido".
  - A lista e o detalhe do imóvel ganham `uf`.
  - `saude_do_radar(por_estado: Mapping[str, tuple[RegistroColeta | None, RegistroColeta | None]], agora: datetime) -> SaudeRadar`.
    - Há alerta se algum estado tem alerta.
    - Com problema, o texto junta os estados que têm problema, cada um com a UF na frente ("SP: a última coleta falhou (status 302); …").
    - Sem problema, o texto fica "Última coleta: RS 13/12 08:00, sem mudança; SP 13/12 08:02, com mudança."
  - `ItemResumo.uf`: a primeira linha do item no e-mail passa a ser `"{numero} · {cidade} – {uf}, {bairro}"`.
  - O `radar coletas` ganha a coluna UF.

- [ ] **Step 1: Write the failing tests.**
  - `test_put_estados_com_codigos`: `{"RS": ["4399001"], "SP": []}` dá 200, e o GET devolve os nomes.
  - `test_put_codigo_de_outra_uf`: `{"MG": ["4399001"]}` dá 422 no campo `preferencias.estados.MG.0`.
  - `test_put_devolve_o_que_o_get_deu`: o que o GET devolveu, convertido para códigos e mandado no PUT, dá 200 e não muda nada.
  - `test_get_municipios_sp`: devolve `[{"codigo": "3599002", "nome": "Serra Inventada"}, {"codigo": "3599001", "nome": "Vila Aurora"}]`. `test_get_municipios_xx_404`.
  - `test_saude_um_estado_falhou`: RS ok e SP com falha dão `alerta` verdadeiro, e o texto começa com "Atenção" e contém "SP:".
  - `test_item_do_email_com_uf`: a linha contém "Vila Aurora – SP".

- [ ] **Step 2: Run** os arquivos listados. Expected: FAIL.

- [ ] **Step 3: Implement.** O `simular` usa a mesma conversão do `PUT`. Tire os `xfail` deixados na Task 2.

- [ ] **Step 4: Run** `uv run python -m pytest -q`, `uv run ruff check .`, `uv run ruff format --check .` e `uv run python -m mypy src tests`. Expected: PASS, sem nenhum `xfail` sobrando.

- [ ] **Step 5: Commit.** `feat: API for states, municipalities and per-state health`

---

### Task 9: Página do Radar

**Files:**
- Create: `extension/src/radar/telas/EscolhaDeCidades.tsx`
- Modify: `extension/src/radar/api.ts`, `extension/src/radar/formato.ts`, `extension/src/radar/telas/{Configuracoes.tsx, Lista.tsx, Detalhe.tsx, LugaresEvitados.tsx}`
- Test: os arquivos de `extension/tests/radar/` que já testam essas telas, mais `EscolhaDeCidades.test.tsx`

**Interfaces:**
- Consumes: os formatos da Task 8.
- Produces:
  - `Api.listarMunicipios(uf: string): Promise<Municipio[]>`, com `interface Municipio { codigo: string; nome: string }`.
  - `formatarCidade(cidade: string, uf: string): string` → `"Vila Aurora – SP"`.
  - `evitarLugar(uf, cidade, bairro)`.
  - `<EscolhaDeCidades uf escolhidas onMudar api />`.
    - É um campo de texto que filtra a lista da UF, com busca por prefixo e sem acento, pelo nome que a API devolveu.
    - As cidades escolhidas aparecem em badges com "×".
    - Não aceita texto que não esteja na lista.
    - Sem nenhuma cidade escolhida, mostra "(todas as cidades)".

- [ ] **Step 1: Write the failing tests.**
  - `EscolhaDeCidades`: digitar "vila" mostra "Vila Aurora"; clicar nela adiciona o badge; o "×" remove; Enter com texto fora da lista não adiciona nada.
  - `Configuracoes`: marcar SP mostra a escolha de SP; desmarcar o último estado mostra o erro do campo vindo do 422 (`preferencias.estados`); salvar manda os códigos.
  - `Lista` e `Detalhe`: a cidade aparece como "Vila Aurora – SP".
  - `LugaresEvitados`: a linha mostra a UF, e o "nunca mais" do detalhe manda a `uf` do imóvel.

- [ ] **Step 2: Run** `npm test`. Expected: FAIL.

- [ ] **Step 3: Implement.**
  - O campo de texto "Cidades" e o ITBI em texto dão lugar a uma lista de checkboxes com as `ufs_disponiveis`. Embaixo de cada UF marcada fica um `<EscolhaDeCidades>`.
  - O ITBI por cidade usa o mesmo `<EscolhaDeCidades>`, mais um percentual para cada cidade escolhida.
  - Use só os componentes que já existem em `src/components/ui` (Input, Badge, Button, Label). Não instale combobox.

- [ ] **Step 4: Run** `npm test`, `npm run typecheck`, `npm run lint` e `npm run test:e2e`. Expected: PASS.

- [ ] **Step 5: Commit.** `feat: choose states and cities on the settings page`

---

### Task 10: Docs e conferência final

**Files:**
- Modify: `AGENTS.md`, `README.md` (onde fala só do RS) e `backend/.env.example` (`RADAR_MUNICIPIOS_ARQUIVO`, opcional)

- [ ] **Step 1: Atualize os docs.**
  - No `AGENTS.md`: o `coletar` por estado, o `scripts/baixar_municipios.py` e a armadilha "o intervalo conta por estado, mas um bloqueio segura todos".
  - No `README.md`: os trechos que falam só do RS.
- [ ] **Step 2: Run** toda a verificação do backend e da extensão (os comandos do `AGENTS.md`). Expected: tudo PASS.
- [ ] **Step 3: Commit.** `docs: several states and IBGE municipality list`
