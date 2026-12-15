# Cópias do IPEA como reserva dos mapas: plano de implementação

> **Para agentes:** use superpowers:executing-plans (ou subagent-driven-development). Passos com caixas (`- [ ]`).

**Objetivo:** `radar mapas baixar` e `radar mapas carregar` usam as cópias do IPEA quando o IBGE não responde, e trocam pelo original quando ele volta.

**Arquitetura:** o download ganha uma reserva por fonte; a carga escolhe o original quando ele está na pasta e a cópia senão. O Parquet é lido com `pyarrow` em `adapters/mapas/ipea.py`. Endereços da cópia ficam marcados na medição e no texto da precisão.

**Stack:** Python 3.13, httpx, pyarrow, PostGIS, GDAL no container.

**Spec:** `docs/superpowers/specs/2026-12-14-ipea-reserva-design.md`

## Restrições globais

- `core` sem I/O; `pyarrow` só em `adapters/mapas/`.
- Testes nunca baixam de verdade (`httpx.MockTransport`) e usam Parquet minúsculo escrito no `tmp_path`.
- Só RS: filtro na leitura, em lotes.
- Texto da precisão reduzida: "Endereços da cópia do IPEA (precisão reduzida): o ponto pode ser o da quadra, não o do número."
- Prefixos em `mapas.fontes.arquivo`: `IPEA: ` (cópia) e `aproximação pelos setores: ` (renda da cidade calculada).
- Commits em inglês, sem Co-Authored-By.

## Foco da revisão

1. Original e cópia na pasta ao mesmo tempo: a carga usa o original.
2. Só um dos dois originais das favelas voltou: a cópia não é apagada e a carga usa a cópia.
3. IBGE responde 404 (não é servidor fora): a fonte seguinte do mesmo servidor ainda tenta o IBGE.
4. Código de setor como número real (`430003405000001.0` e `4.30003405000001e+14`): vira `430003405000001`.
5. Setor sem renda publicada (`V06004` nulo) fica fora da média da cidade, também no peso.

---

### Task 1: download com reserva

**Arquivos:** `backend/src/radar/adapters/mapas/download.py`, `backend/tests/adapters/mapas/test_download.py`

**Interfaces produzidas:**
- `CopiaMapa(url: str, arquivo: str)` (frozen) e `FonteMapa(..., reserva: CopiaMapa | None = None, sem_copia: str | None = None)`.
- `StatusDownloadMapa`: `BAIXADO`, `JA_TINHA`, `COPIA` ("baixado da cópia do IPEA"), `CONTINUA_COPIA` ("continua a cópia do IPEA"), `SEM_COPIA` ("sem cópia"), `ERRO`.
- `baixar_fontes(...)` igual, devolve o mesmo trio; `falhou(resultado) -> bool` (só `ERRO`).
- Constantes dos arquivos da cópia: `CNEFE_IPEA`, `SETORES_IPEA`, `RENDA_IPEA`, `FAVELAS_IPEA`.

- [ ] Testes: original falha (conexão) e a cópia baixa (`COPIA`); a fonte seguinte do mesmo host não tenta o IBGE; 404 não derruba o host; cópia já na pasta e IBGE fora → `CONTINUA_COPIA` sem baixar; IBGE volta → `BAIXADO` e a cópia some; cópia compartilhada só some quando os dois originais estão; `sem_copia` → `SEM_COPIA` com a mensagem; `falhou` ignora `SEM_COPIA`.
- [ ] Ver falhar, implementar, ver passar, commit.

### Task 2: leitura do Parquet e carga das cópias

**Arquivos:** `backend/pyproject.toml` (pyarrow, override do mypy), criar `backend/src/radar/adapters/mapas/ipea.py`, mexer em `carga.py`; testes em `backend/tests/adapters/mapas/test_ipea.py` e `backend/tests/adapters/banco/test_carga_mapas.py`.

**Interfaces produzidas:**
- `ler_cnefe_ipea(parquet: Path) -> Iterator[LinhaCnefe]` (estado RS, logradouro pela `chave_logradouro`, número 0 vira `None`).
- `ler_renda_ipea(parquet: Path) -> Iterator[LinhaRenda]` com `LinhaRenda(codigo: str, responsaveis: int | None, renda: Decimal | None)`; código de 15 dígitos.
- `ler_favelas_ipea(parquet: Path) -> Iterator[str]` (WKB em hex, só RS).
- `carga.ler_renda_completa(zip_csv) -> Iterator[LinhaRenda]` (CSV do IBGE, `V06001` e `V06004`).
- `carga.renda_municipios_pelos_setores(linhas: Iterable[LinhaRenda]) -> Iterator[tuple[str, Decimal | None]]`: soma de `renda × responsáveis` / soma de responsáveis, só setores com os dois; município = 7 primeiros dígitos; 2 casas.
- `carga.carregar_favelas_wkb(conexao, wkb_hex: Iterable[str]) -> int` (SRID 4674 → 4326).
- `carregar_setores` normaliza código e município com `trunc(x::numeric)::bigint::text`.

- [ ] Testes de leitura (Parquet de 3 linhas: 2 RS, 1 SP), da média ponderada e de banco (favelas WKB, setor com código real).
- [ ] Ver falhar, implementar, ver passar, commit.

### Task 3: carga escolhe original ou cópia

**Arquivos:** `conversao.py` (conversão `setores_ipea` do `43census_tract_2022.gpkg`, camada `"43census_tract_2022"`, campos `code_tract`, `code_muni`, `situacao`), `servicos/mapas.py`, `cli/mapas.py` (`carregar` diz qual fonte veio da cópia ou da aproximação); teste em `tests/servicos/test_mapas.py`.

- [ ] Testes: só cópias na pasta → carrega tudo e `mapas.fontes.arquivo` tem os prefixos; original e cópia → original; renda da cidade sem arquivo do IBGE → aproximação.
- [ ] Ver falhar, implementar, ver passar, commit.

### Task 4: endereço da cópia marcado na medição

**Arquivos:** migração `0016_enderecos_reserva.py` (`medicoes_localizacao.enderecos_reserva boolean NOT NULL DEFAULT false`), `modelos.py`, `repositorio.py`, `consultas.py` (`enderecos_da_reserva(conexao) -> bool`), `servicos/localizacao.py`, `core/localizacao.py` (`Medicao.enderecos_reserva: bool = False`, `AvaliacaoLocalizacao.enderecos_reserva: bool = False`, `texto_precisao(avaliacao) -> str`, atribuição com o IPEA), `core/regras_localizacao.py`, `api/montagem.py`, `cli/mapas.py`.

- [ ] Testes: `texto_precisao` com e sem marca; `localizacao_fraca` com marca → não verificado; medição grava e lê a marca; API devolve o texto com a marca.
- [ ] Ver falhar, implementar, ver passar, commit.

### Task 5: comando, docs e conferência real

- [ ] `mapas baixar` mostra o status novo e sai com 1 só em `falhou`; teste de CLI.
- [ ] AGENTS.md e README; commit.
- [ ] Rodar de verdade com `--dados-dir` do repositório principal: `mapas baixar`, `mapas carregar`, `localizar`.
