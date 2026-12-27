# Lista do GitHub e aviso de lista parada: plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** com `RADAR_FONTE_LISTA=github`, o `radar ciclo` lê a lista da cópia pública no GitHub sem acessar a Caixa, e o Radar avisa quando a lista de um estado não muda há 3 dias úteis.

**Architecture:** a regra de "lista parada" é pura (`core/coleta.py`) e entra no aviso de saúde que já existe (`core/resumo.py`), que vai para o e-mail e, agora, para a tela inicial. A cópia é um adapter novo; `executar_coleta` ganha a origem `github`. O que ainda acessa a Caixa (reserva e matrículas) sai do ciclo e vai para `radar apoio`.

**Tech Stack:** Python, httpx, SQLAlchemy, Typer, FastAPI, pytest; React e vitest na página.

**Spec:** `docs/superpowers/specs/2026-12-27-nuvem-design.md` (etapa 1)

## Global Constraints

- TDD. Testes nunca acessam GitHub nem Caixa (`httpx.MockTransport`).
- `core` sem I/O. Commits em inglês, sem rastros de IA.
- Padrão `RADAR_FONTE_LISTA=caixa`: quem não mudar o `.env` não vê diferença.
- Fonte `github`: o `ciclo` nunca acessa a Caixa, nem para matrículas.
- URL: `https://raw.githubusercontent.com/xnetinho/caixa-imoveis/master/data/{UF}/imoveis.csv`.
- A trava entre PC e GitHub fica para a etapa 2, quando houver dois gravadores.

## Review Focus

- Rodada antes de a lista do dia sair (0h, 2h): não pode fechar o dia nem mandar o e-mail com a lista de ontem.
- Cópia mais velha que a do banco: "sem mudança", nunca falha nem volta no tempo.
- Arquivo cortado: não pode marcar centenas de imóveis como "saiu da lista".
- Fim de semana: lista de sexta lida na segunda não é lista parada.
- Um estado que falha não impede os outros nem o e-mail depois das 10h.

---

### Task 1: Regra da lista parada e aviso de saúde

**Files:** Modify `core/coleta.py`, `core/resumo.py`, `servicos/email.py`; Test `tests/core/test_coleta.py`, `tests/core/test_resumo.py`, `tests/servicos/test_email.py`

**Produces:** `DIAS_UTEIS_LISTA_PARADA = 3`; `lista_parada(data_geracao: str | None, hoje: date) -> bool` (conta segunda a sexta depois da geração, até hoje, inclusive; data ausente ou inválida dá `False`); `saude_do_radar(por_estado, agora, geracoes: Mapping[str, str | None] = {})`; `saude_atual(sessao, agora) -> SaudeRadar` em `servicos/email.py`.

- [ ] Testes: gerada 24/12/2026 (quinta): `False` em 28/12, `True` em 29/12; gerada sexta 18/12: `False` na segunda 21/12; `None` e texto inválido: `False`. Saúde: "RS: a lista é de 24/12/2026 e não muda há 3 dias úteis ou mais; a fonte pode ter parado." com alerta; falha e lista parada aparecem juntas; o resumo vazio com lista parada é enviado.
- [ ] Ver falhar, implementar, ver passar, commit `feat: warn when the property list stops updating`.

### Task 2: Coleta pela cópia do GitHub

**Files:** Create `adapters/lista_github.py`; Modify `core/coleta.py` (`OrigemColeta.GITHUB = "github"`), `servicos/coleta.py`; Test `tests/adapters/test_lista_github.py`, `tests/servicos/test_coleta.py`

**Produces:** `url_lista_github(uf: str) -> str`; `baixar_lista_github(cliente: httpx.Client, uf: str) -> bytes` (devolve Latin-1; erro vira `ErroDownload`).

- [ ] Testes do adapter: acentos convertidos; BOM aceito; caractere fora do Latin-1, UTF-8 inválido, 404 e falha de rede viram `ErroDownload`.
- [ ] Testes da coleta com origem `github`: sem intervalo mínimo; mesma data ou mais antiga dá `sem_mudanca`; mais nova grava versão; com 20 ativos ou mais, lista com menos da metade é `falha` e ninguém sai da lista.
- [ ] Ver falhar, implementar, ver passar, commit `feat: collect the list from the public GitHub copy`.

### Task 3: Ciclo e apoio

**Files:** Modify `servicos/ciclo.py`, `adapters/ambiente.py` (`fonte_lista: Literal["caixa", "github"] = "caixa"`), `cli/main.py`, `scripts/agendar_ciclo.ps1`, `.env.example`; Test `tests/servicos/test_ciclo_github.py`, `tests/cli/test_ciclo_github_cli.py`

**Produces:** `executar_rodada_github(fabrica, baixar, ufs, municipios, dados_dir, relogio, notificador, link_radar, depois_da_coleta) -> ResultadoRodadaGithub(relatorios, email, email_dispensado)`; `baixar_lista_parada(fabrica, baixar, ufs, municipios, dados_dir, relogio, intervalo_minimo) -> ResultadoEstado | None`; comando `radar apoio`.

- [ ] Ciclo: lê todos os estados sem versão nova hoje. E-mail quando todos têm versão nova hoje, ou depois das 10h; "ficaram de fora" são só os que não tiveram coleta certa hoje.
- [ ] Apoio: baixa da Caixa um estado por chamada, só se a lista está parada ou não existe, com os intervalos atuais; depois, as matrículas pendentes.
- [ ] Script: a tarefa roda `ciclo` e depois `apoio`. Commit `feat: daily cycle from the GitHub copy with the PC as backup`.

### Task 4: Faixa na tela inicial

**Files:** Modify `api/esquemas.py` (`InicioSaida.aviso_saude: str | None`), `api/app.py`, `extension/src/radar/api.ts`, `extension/src/radar/inicio.tsx`; Test `tests/api/test_inicio_api.py`, `extension/tests/radar/Inicio.test.tsx`

- [ ] API: texto da saúde quando há alerta, senão `null`. Página: `role="status"` com o texto, sem calcular nada; `null` ou ausente não mostra nada.
- [ ] Commit `feat: show the stale list warning on the home page`.

### Task 5: Fechamento

- [ ] `AGENTS.md` e `README.md` com a fonte, o `apoio` e o aviso. Suite inteira, ruff, mypy, typecheck, lint, vitest e build.
- [ ] Prova real: ciclo num banco de teste, lendo o GitHub de verdade uma vez, com `RADAR_NOTIFICADOR=arquivo`.
