# Ciclo diário de coleta Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `radar ciclo` faz uma rodada curta (um estado por chamada) e o Agendador do Windows o chama de 2 em 2 horas, de 0h às 10h; o e-mail diário sai uma vez por dia, quando os estados fecham, ou às 10h dizendo quem ficou de fora.

**Architecture:** a regra de quem coletar e de quando mandar o e-mail é código puro em `core/ciclo.py`. `servicos/ciclo.py` junta banco, `coletar_estados` (com um estado só), os passos de depois da coleta (injetados) e `enviar_resumo_diario`. O comando fica em `cli/main.py`. O agendamento é um script PowerShell que só mostra ou cria a tarefa.

**Tech Stack:** Python 3.14, Typer, SQLAlchemy, pytest, PowerShell 5.1.

**Spec:** `docs/superpowers/specs/2026-12-15-ciclo-diario-design.md`

## Global Constraints

- Backend sempre com `uv run python -m ...`, em `backend/` (o Windows bloqueia os `.exe`). Conferência final: `uv run python -m pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run python -m mypy src tests`.
- TDD: o teste primeiro, visto falhando, depois o código mínimo.
- `core` não importa framework, banco, HTTP nem IA. O fuso é `FUSO` de `radar.core.edital` (`America/Sao_Paulo`).
- Testes nunca falam com a Caixa: usam downloader de mentira e, nos de CLI, `_caixa_por_estado`.
- Branch `feat/daily-cycle`; commits em inglês, sem `Co-Authored-By` nem "Generated with". Código, docs e mensagens ao usuário em português.
- Nada de lance, habilitação, pagamento ou login (política do projeto).
- A tarefa do Windows só é criada com o OK do usuário, depois do último task.

## Review Focus

- Um estado que falha sempre (302) não pode tomar todas as rodadas dos outros: a ordem é pela última tentativa.
- A virada do dia é à meia-noite de São Paulo, não de UTC: uma coleta às 23h30 de SP é "do dia anterior" mesmo já sendo o dia seguinte em UTC.
- O e-mail não pode sair duas vezes no mesmo dia, e um e-mail que falhou tem de ser tentado de novo na rodada seguinte.
- Rodada com todos os estados adiados por bloqueio recente: sai com código 0, não baixa nem manda e-mail antes das 10h.
- Sem estado escolhido ou sem configuração: recusa e manda rodar `configurar`, sem tocar na rede.

---

### Task 1: Regras puras do ciclo (`core/ciclo.py`)

**Files:**
- Create: `backend/src/radar/core/ciclo.py`
- Test: `backend/tests/core/test_ciclo.py`

**Interfaces:**
- Produces: `HORA_LIMITE_DO_CICLO = 10`; `dia_local(quando: datetime) -> date`; `pendentes(ufs: Collection[str], ultima_ok: Mapping[str, datetime | None], ultima_tentativa: Mapping[str, datetime | None], agora: datetime) -> list[str]`; `deve_enviar_email(pendentes: Sequence[str], ultimo_diario: datetime | None, agora: datetime) -> bool`.

- [ ] **Step 1: Write the failing tests** in `tests/core/test_ciclo.py` (datetimes UTC, `agora = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)`, 09h em SP):
  - `test_dia_local_usa_a_meia_noite_de_sao_paulo`: `dia_local(datetime(2026,12,16,2,30,tzinfo=UTC)) == date(2026,12,15)` e `dia_local(datetime(2026,12,16,3,0,tzinfo=UTC)) == date(2026,12,16)`.
  - `test_pendente_e_quem_nao_tem_coleta_ok_hoje`: RS com ok hoje, SC com ok ontem, SP sem ok → `pendentes` devolve `["SC","SP"]` na ordem da última tentativa.
  - `test_ordem_e_pela_ultima_tentativa_e_nunca_tentado_vai_primeiro`: SC tentado às 06h, SP tentado às 04h, MG nunca tentado, nenhum ok hoje → `["MG","SP","SC"]`.
  - `test_estado_que_falha_sempre_nao_toma_a_vez_dos_outros`: SC tentou agora há pouco (falhou, sem ok), SP tentou ontem → `["SP","SC"]`.
  - `test_tudo_atualizado_nao_deixa_pendente`: todos com ok hoje → `[]`.
  - `test_email_sai_quando_nao_ha_pendentes`: `deve_enviar_email([], None, agora)` é `True`.
  - `test_email_espera_enquanto_ha_pendentes_antes_do_limite`: `deve_enviar_email(["SC"], None, agora)` (09h) é `False`.
  - `test_email_sai_incompleto_depois_do_limite`: com `agora` às 13:30 UTC (10h30 em SP) e `["SC"]`, é `True`; às 12:59 UTC (09h59), `False`.
  - `test_email_nao_repete_no_mesmo_dia`: `ultimo_diario` hoje (qualquer hora) → `False` mesmo sem pendentes; `ultimo_diario` ontem → `True` sem pendentes.
- [ ] **Step 2: Run** `uv run python -m pytest tests/core/test_ciclo.py -q`. Expected: FAIL (módulo não existe).
- [ ] **Step 3: Implement** o módulo com as assinaturas acima. `pendentes`: um estado é pendente se `ultima_ok.get(uf)` é `None` ou `dia_local(...) != dia_local(agora)`; chave de ordem `(tentou, ultima_tentativa ou agora, uf)` com `tentou = ultima_tentativa.get(uf) is not None` (False vem antes). `deve_enviar_email`: `False` se `ultimo_diario` e `dia_local(ultimo_diario) == dia_local(agora)`; `True` se não há pendentes; senão `agora.astimezone(FUSO).hour >= HORA_LIMITE_DO_CICLO`.
- [ ] **Step 4: Run** o mesmo comando. Expected: PASS.
- [ ] **Step 5: Commit** `git add backend/src/radar/core/ciclo.py backend/tests/core/test_ciclo.py && git commit -m "feat: pure rules for the daily cycle"`.

---

### Task 2: A linha "não atualizaram hoje" no resumo diário

**Files:**
- Modify: `backend/src/radar/servicos/email.py` (`enviar_resumo_diario`)
- Test: `backend/tests/servicos/test_email.py`

**Interfaces:**
- Consumes: `SaudeRadar(texto, alerta)` de `radar.core.resumo`; `_saude(sessao, agora)` já existente.
- Produces: `enviar_resumo_diario(fabrica, notificador, agora, link_radar, ficaram_de_fora: Sequence[str] = ()) -> RegistroEnvio`. Com `ficaram_de_fora` não vazio, a saúde do resumo vira `SaudeRadar(f"Atenção: não atualizaram hoje: {', '.join(ficaram_de_fora)}. {saude.texto}", alerta=True)`, que o resumo já mostra em destaque no topo.

- [ ] **Step 1: Write the failing tests** em `tests/servicos/test_email.py`, com o mesmo auxiliar que os outros testes do arquivo usam para ler a mensagem enviada:
  - `test_resumo_diario_diz_quem_ficou_de_fora`: com `ficaram_de_fora=("SC","SP")`, o texto do e-mail contém `"não atualizaram hoje: SC, SP"` e o assunto marca o alerta como já marca hoje para `saude.alerta`.
  - `test_resumo_diario_sem_ficaram_de_fora_continua_igual`: sem o argumento, o texto não contém `"não atualizaram hoje"`.
- [ ] **Step 2: Run** `uv run python -m pytest tests/servicos/test_email.py -q -k ficou_de_fora`. Expected: FAIL (argumento desconhecido).
- [ ] **Step 3: Implement** o parâmetro novo em `enviar_resumo_diario`, compondo a `SaudeRadar` logo depois de `_saude(sessao, agora)`, antes de `montar_resumo`.
- [ ] **Step 4: Run** `uv run python -m pytest tests/servicos/test_email.py -q`. Expected: PASS (todos do arquivo).
- [ ] **Step 5: Commit** `git add backend/src/radar/servicos/email.py backend/tests/servicos/test_email.py && git commit -m "feat: daily summary says which states did not update today"`.

---

### Task 3: A rodada (`servicos/ciclo.py`)

**Files:**
- Create: `backend/src/radar/servicos/ciclo.py`
- Test: `backend/tests/servicos/test_ciclo.py`

**Interfaces:**
- Consumes: `pendentes`, `deve_enviar_email` (Task 1); `enviar_resumo_diario(..., ficaram_de_fora)` e `TIPO_DIARIO` (Task 2); `coletar_estados(fabrica, baixar, ufs, municipios, dados_dir, relogio, intervalo_minimo, esperar) -> list[ResultadoEstado]`; do repositório `ultima_coleta(sessao, uf)`, `ultima_coleta_ok(sessao, uf)`, `ultimo_envio_ok(sessao, tipo, canal)`; `foi_bloqueio`, `ResultadoColeta`.
- Produces:
  ```python
  @dataclass(frozen=True)
  class ResultadoRodada:
      estado: ResultadoEstado | None      # None: nada a baixar nesta rodada
      pendentes_depois: tuple[str, ...]
      email: RegistroEnvio | None         # None: não era hora de mandar

  def executar_rodada(
      fabrica: sessionmaker[Session], baixar: Callable[[str], bytes], ufs: Sequence[str],
      municipios: Municipios, dados_dir: Path, relogio: Callable[[], datetime],
      intervalo_minimo: timedelta, notificador: Notificador, link_radar: str | None,
      depois_da_coleta: Callable[[], None],
  ) -> ResultadoRodada
  ```

- [ ] **Step 1: Write the failing tests** em `tests/servicos/test_ciclo.py` (banco de teste, `fabrica`; `CSV = montar_csv(LINHA_OK)`; downloader de mentira que guarda os estados pedidos; `NotificadorArquivo(tmp_path/"emails")`; relógio fixo em `datetime(2026,12,16,6,0,tzinfo=UTC)` = 03h em SP; `ufs=["RS","SC"]`, CSV de SC com `LINHA_OK` trocando `;RS ;` por `;SC ;` e o número):
  - `test_baixa_so_um_estado_por_rodada_e_nao_manda_email_ainda`: baixados == `["RS"]`, `pendentes_depois == ("SC",)`, `email is None`, `depois_da_coleta` chamado uma vez.
  - `test_segunda_rodada_baixa_o_outro_e_manda_o_email`: duas rodadas, 2 h entre elas; a segunda baixa `SC`, `pendentes_depois == ()`, `email.ok is True`, e há um `.eml` gravado.
  - `test_terceira_rodada_nao_faz_nada`: depois do e-mail, uma rodada nova tem `estado is None`, `email is None`, nada baixado, `depois_da_coleta` não chamado.
  - `test_bloqueio_nao_derruba_e_o_mesmo_estado_volta_depois`: RS e SC pendentes; na 1ª rodada RS (primeiro, por ordem alfabética, ninguém foi tentado) responde `ErroDownload("status 302", status_http=302)`: a rodada devolve `estado.relatorio.registro.status_http == 302` e `depois_da_coleta` não é chamado. Na 2ª rodada (2 h depois) baixa **SC**, que nunca foi tentado e passa na frente de RS. Na 3ª (mais 2 h) baixa RS, que agora responde bem, e fecha o ciclo com o e-mail.
  - `test_estado_que_falha_sempre_nao_impede_os_outros`: RS falha em todas as rodadas; ufs `["RS","SC","SP"]`; em três rodadas de 2 h, SC e SP são baixados.
  - `test_depois_do_limite_o_email_sai_com_quem_ficou_de_fora`: RS e SC pendentes, relógio às 13:30 UTC (10h30 SP), RS bloqueado agora: o e-mail sai (`email.ok`) e o texto do `.eml` contém `"não atualizaram hoje"` e `RS`.
  - `test_email_que_falhou_e_tentado_de_novo`: notificador de mentira que levanta `ErroEnvio` na primeira vez: a rodada devolve `email.ok is False`; a seguinte (mesmo dia, sem pendentes) tenta de novo e `email.ok is True`.
  - `test_adiada_por_bloqueio_recente_nao_baixa_nem_manda_email_antes_do_limite`: um bloqueio gravado 30 min antes; a rodada devolve `estado.adiada_ate` preenchido, nada baixado, `email is None`.
  - `test_virada_do_dia_e_a_meia_noite_de_sao_paulo`: RS coletado às 02h30 UTC do dia 16 (23h30 de SP do dia 15); uma rodada às 12h UTC do dia 16 trata RS como pendente de novo.
- [ ] **Step 2: Run** `uv run python -m pytest tests/servicos/test_ciclo.py -q`. Expected: FAIL (módulo não existe).
- [ ] **Step 3: Implement** `executar_rodada` e `ResultadoRodada`. Fluxo: ler, numa sessão, `ultima_coleta_ok`/`ultima_coleta` de cada uf e `ultimo_envio_ok(TIPO_DIARIO, notificador.canal)`; `fila = pendentes(...)`; se `fila`, chamar `coletar_estados(..., ufs=[fila[0]], ...)` e, se o registro não for falha, chamar `depois_da_coleta()`; recalcular `pendentes_depois` do banco; se `deve_enviar_email(pendentes_depois, ultimo_diario, relogio())`, chamar `enviar_resumo_diario(..., ficaram_de_fora=pendentes_depois)`. Uma coleta adiada não conta como sucesso e não chama `depois_da_coleta`.
- [ ] **Step 4: Run** o mesmo comando. Expected: PASS.
- [ ] **Step 5: Commit** `git add backend/src/radar/servicos/ciclo.py backend/tests/servicos/test_ciclo.py && git commit -m "feat: one-state collection round with end-of-cycle email"`.

---

### Task 4: O comando `radar ciclo`

**Files:**
- Modify: `backend/src/radar/cli/main.py`
- Test: `backend/tests/cli/test_ciclo_cli.py`

**Interfaces:**
- Consumes: `executar_rodada`, `ResultadoRodada` (Task 3); em `cli/main.py` já existem `_erros_de_banco`, `_localizar_depois_da_coleta(fabrica, agora, console)`, `_baixar_matriculas(fabrica, dados_dir, agora, limite, console, depois_de_baixar_o_csv=True)`, `_imprimir_estado(resultado, bloqueio, intervalo, prefixo, console)`, `criar_notificador`, `_pasta_de_dados`, `OPCAO_DADOS_DIR`, `_carregar_lista_municipios`, `_esperar`.
- Produces: o comando `radar ciclo [--dados-dir]`. O `baixar` que hoje é uma função interna do `coletar` vira o auxiliar de módulo `_criar_baixador(dados_dir: Path) -> Callable[[str], bytes]`, usado pelos dois comandos (os testes de `coletar` já existentes cobrem a troca).

- [ ] **Step 1: Write the failing tests** em `tests/cli/test_ciclo_cli.py`, reaproveitando `_env`, `_configurar` e `_caixa_por_estado` de `tests/cli/test_coletar.py` (importe-os; se os nomes com sublinhado atrapalharem, mova os três para `tests/cli/ajudas.py` no mesmo task e ajuste os dois arquivos), com `RADAR_NOTIFICADOR=arquivo`:
  - `test_ciclo_sem_estado_escolhido_recusa`: saída 1, contém `"Nenhum estado escolhido"` e `"radar configurar"`, nenhum pedido à Caixa.
  - `test_ciclo_baixa_um_estado_e_diz_quem_falta`: `_configurar(..., "RS", "SC")`; saída 0; só `RS` foi pedido; contém `"RS · nova versão"` e `"Ainda faltam: SC"`; nenhum `.eml`.
  - `test_ciclo_fecha_e_manda_o_email`: antes, `coletar --arquivo` com o CSV de RS (conta como RS atualizado hoje); `ciclo` baixa só `SC`, contém `"e-mail gravado em"` e há um `.eml` em `tmp_path/emails`.
  - `test_ciclo_sem_nada_a_fazer`: logo depois do teste acima (mesmo cenário, segunda chamada): saída 0 e contém `"Nada a fazer: todos os estados já atualizaram hoje e o e-mail de hoje já saiu."`.
  - `test_ciclo_bloqueio_sai_com_codigo_1`: `RS` responde 302; saída 1 e contém `"RS · falha"`; sem e-mail.
  - `test_ciclo_adiado_sai_com_codigo_0`: segunda chamada logo depois do bloqueio: saída 0 e contém `"adiado"`.
  Os testes de CLI não controlam o relógio (usam o de verdade): montam o cenário pelo banco, como acima.
- [ ] **Step 2: Run** `uv run python -m pytest tests/cli/test_ciclo_cli.py -q`. Expected: FAIL (comando não existe).
- [ ] **Step 3: Implement** `ciclo` e extrair `_criar_baixador`. O comando abre o banco e o ambiente dentro de `_erros_de_banco(prefixo)`, lê os estados como o `coletar` (sem estado: mensagem e `Exit(1)`), cria o notificador como o `email diario`, chama `executar_rodada` com `depois_da_coleta` fazendo a localização e as matrículas (`limite=20`), imprime a linha do estado com `_imprimir_estado`, `Ainda faltam: ...` ou `Nada a fazer: ...` e a linha do e-mail como o `email diario` imprime. Código de saída 1 só se a coleta falhou (incluindo bloqueio) ou o e-mail falhou.
- [ ] **Step 4: Run** `uv run python -m pytest tests/cli -q`. Expected: PASS (inclui os testes de `coletar` já existentes).
- [ ] **Step 5: Commit** `git add backend/src/radar/cli/main.py backend/tests/cli && git commit -m "feat: radar ciclo command"`.

---

### Task 5: Script de agendamento e documentação

**Files:**
- Create: `scripts/agendar_ciclo.ps1`
- Modify: `AGENTS.md`, `README.pt-BR.md`, `README.md`, `backend/.env.example` só se aparecer variável nova (não deve)

**Interfaces:**
- Produces: `scripts/agendar_ciclo.ps1 [-SoMostrar] [-Remover]`. Sem parâmetros, cria a tarefa "Radar - ciclo diario" para o usuário atual. A tarefa tem gatilhos diários às 00:00, 02:00, 04:00, 06:00, 08:00 e 10:00; ação `backend\.venv\Scripts\python.exe -m radar ciclo` com diretório de trabalho `backend`; liga "iniciar assim que possível se perdeu a execução", "rodar com bateria" e limite de execução de 1 hora. `-SoMostrar` imprime esses dados e não cria nada; `-Remover` apaga a tarefa se existir.

- [ ] **Step 1: Write** o script, com a raiz do projeto calculada de `$PSScriptRoot`, e `Register-ScheduledTask` só quando nenhum dos dois parâmetros está ligado.
- [ ] **Step 2: Verify** `powershell -NoProfile -File scripts/agendar_ciclo.ps1 -SoMostrar`. Expected: imprime os seis horários, o caminho do `python.exe` do `.venv` e `-m radar ciclo`, e `Get-ScheduledTask -TaskName "Radar - ciclo diario"` continua sem achar nada.
- [ ] **Step 3: Document** em `AGENTS.md` (na lista de comandos de "Rodando e verificando": `ciclo`, o que faz, que roda por rodadas de um estado, que o Docker com o banco precisa estar de pé e que o script agenda), e um parágrafo curto no `README.pt-BR.md` e no `README.md` (inglês) dizendo que a coleta pode rodar sozinha em ciclo diário.
- [ ] **Step 4: Run** a conferência completa em `backend/`: `uv run python -m pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run python -m mypy src tests`. Expected: tudo passa.
- [ ] **Step 5: Commit** `git add scripts/agendar_ciclo.ps1 AGENTS.md README.pt-BR.md README.md && git commit -m "feat: scheduler script and docs for the daily cycle"`.

---

## Depois dos tasks (com o OK do usuário)

1. Mostrar o `-SoMostrar` ao usuário e perguntar se pode criar a tarefa; só então rodar `scripts/agendar_ciclo.ps1` sem parâmetros e conferir com `Get-ScheduledTask`.
2. Uma rodada real, uma vez, com `RADAR_NOTIFICADOR=arquivo`: `uv run python -m radar ciclo`. Cuidado: ela baixa 1 estado da Caixa de verdade; só depois das 19:42 do dia da última falha, e só se o usuário quiser.
