# Banco no Neon e rodada diária no GitHub: plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** o banco do Radar passa a ser o do Neon e o `radar ciclo` roda no GitHub três vezes por dia, com o PC desligado.

**Architecture:** as tasks 1 a 6 são código, testadas com o banco local e sem tocar no Neon. A task 7 é a virada, feita uma vez, com o ok do autor em cada passo. O agendamento nasce desligado por uma variável do repositório, então o merge sozinho não liga nada.

**Tech Stack:** Python, SQLAlchemy, pg8000, Typer, FastAPI, pytest; GitHub Actions; `pg_dump` e `pg_restore` 18 pelo container `postgis/postgis:18-3.6`.

**Spec:** `docs/superpowers/specs/2026-12-27-nuvem-design.md` (etapa 2)

**Depende de:** PR da etapa 1 (`feat/github-list-source`) na `main`.

## Global Constraints

- TDD. Testes nunca acessam Neon, GitHub, Caixa, Nominatim nem SMTP.
- Commits em inglês, sem rastros de IA, com o endereço noreply; branch a partir da `main`.
- Conexão com banco remoto sempre cifrada, com o certificado conferido; nunca cai para conexão aberta.
- A nuvem nunca acessa a Caixa: só `RADAR_FONTE_LISTA=github` e só o comando `ciclo`.
- Registro do GitHub: só estado, resultado e contagens. Nada de assunto, endereço de e-mail, texto de erro ou configuração.
- Senha nunca em linha de comando, mensagem de erro ou commit.
- O PC não manda o e-mail diário depois da virada.

## O que foi medido em 27/12/2026

- Neon: Postgres 18.7, PostGIS 3.6.4, `sa-east-1`, cerca de 22 ms por consulta. Banco local: 18.6 e 3.6.4, 469 MB, migração 0019.
- A URL do Neon vem como `postgresql://...?sslmode=require&channel_binding=require`. O `pg8000` não aceita esses parâmetros, e sem o driver na URL o SQLAlchemy procura o psycopg2.
- `idle_in_transaction_session_timeout` é de 5 minutos. A trava do Nominatim fica numa transação parada, e 300 consultas levam uns 5,5 minutos: hoje ela seria derrubada no meio.
- Plano grátis: 1 GB de dados por projeto, 5 GB de tráfego e 100 CU-horas por mês; o histórico de restauração tem limite próprio de 1 GB.

## Review Focus

- Banco dormindo: a primeira conexão demora e não pode virar "banco fora do ar".
- PC e GitHub ao mesmo tempo: quem chega depois sai com 0 e sem gravar; a trava solta sozinha se o processo morrer.
- Erro de SMTP ou de banco no registro público: não pode mostrar endereço, assunto nem host.
- Contagem guardada: mudança feita por outro processo (GitHub, `radar ia analisar`) precisa aparecer no ícone.
- Virada incompleta: a API do Docker Compose tem a URL do banco local fixa e continuaria lendo o banco antigo.

---

### Task 1: Conexão cifrada e tolerante a banco dormindo

**Files:** Modify `adapters/banco/conexao.py`, `adapters/ambiente.py`, `cli/main.py` (comando `mcp`), `compose.yaml`, `.env.example`; Test `tests/adapters/banco/test_conexao.py`

**Produces:** `preparar_conexao(url: str) -> tuple[URL, dict[str, object]]`; `TIMEOUT_LOCAL_S = 5`; `TIMEOUT_REMOTO_S = 30`; `criar_engine(url, somente_leitura=False, timeout_s: float | None = None)` (`None` escolhe pelo host).

- [ ] Testes: a URL do Neon vira `postgresql+pg8000`, sem `sslmode` nem `channel_binding`, com `ssl_context` que confere certificado e nome (`verify_mode == CERT_REQUIRED`, `check_hostname`) e 30 s; `127.0.0.1`, `localhost` e `banco` (compose) ficam sem TLS e com 5 s; host remoto com `sslmode=disable` ou sem `sslmode` usa TLS do mesmo jeito; senha com `%40` chega decodificada; `timeout_s` passado vale mais que o padrão.
- [ ] `compose.yaml`: a URL da API vira `${RADAR_DATABASE_URL_API:-<a atual>}`; documentar no `.env.example`.
- [ ] Ver falhar, implementar, ver passar, commit `feat: connect to remote databases over verified TLS`.

### Task 2: Uma coleta por vez entre PC e GitHub

**Files:** Create `adapters/banco/trava.py`; Modify `servicos/localizacao.py`, `cli/main.py`; Test `tests/adapters/banco/test_trava.py`, `tests/servicos/test_localizacao.py`, `tests/cli/test_ciclo_github_cli.py`

**Produces:** `trava(fabrica, id_: int) -> Iterator[bool]` (context manager; `True` se pegou); `TRAVA_COLETA = 7_324_002`. Usa `pg_try_advisory_lock` numa conexão própria em `AUTOCOMMIT`, para não haver transação parada, e `pg_advisory_unlock` na saída.

- [ ] Testes da trava: a segunda sessão recebe `False`; solta na saída normal, com exceção e quando a conexão fecha; com a trava presa, `pg_stat_activity` mostra a conexão como `idle`, não `idle in transaction`.
- [ ] `localizar` troca a transação aberta por `trava(fabrica, TRAVA_GEOCODIFICADOR)`; os testes atuais de "outro processo" continuam valendo.
- [ ] `ciclo`, `apoio` e `coletar` rodam dentro de `TRAVA_COLETA`. Ocupada: "Outra rodada está em andamento; nada foi feito.", código 0, nenhuma linha em `coletas` nem em `envios`.
- [ ] `apoio` passa a localizar os endereços pendentes em toda rodada, não só depois de baixar lista: cobre o Nominatim recusar o GitHub.
- [ ] Ver falhar, implementar, ver passar, commit `feat: keep the PC and the cloud from collecting at the same time`.

### Task 3: Registro sem dados pessoais

**Files:** Modify `adapters/ambiente.py` (`registro_publico: bool = False`), `cli/main.py`, `cli/mapas.py`, `.env.example`; Test `tests/cli/test_registro_publico.py`

Com `RADAR_REGISTRO_PUBLICO=true`, o `ciclo` troca só estas linhas:

| Hoje | No registro público |
|---|---|
| `e-mail enviado · <assunto>` | `e-mail enviado` |
| `falha no envio: <erro>` | `falha no envio; veja com radar envios` |
| `RS · falhou: <erro>` | `RS · falhou (status 404); veja com radar coletas` (sem status, sem os parênteses) |
| cidades fora do IBGE, com nomes | só a quantidade |
| resumo da localização, com "longe do que você procura" e o aviso do Nominatim | `Localização: N medidos; M para a próxima rodada.` |

- [ ] Teste principal: rodada com falha de SMTP, falha de um estado e aviso do Nominatim, com valores-isca no destinatário, no assunto, no host e no texto dos erros; nenhuma isca aparece na saída normal nem na de erro.
- [ ] Teste: exceção inesperada no `ciclo` em modo público imprime só o tipo do erro e sai com 1 (o Typer mostraria o traceback).
- [ ] Ver falhar, implementar, ver passar, commit `feat: public log mode without personal data`.

### Task 4: Contagem do ícone sem reler a lista

**Files:** Create `servicos/contagem.py`; Modify `api/app.py`, `adapters/banco/repositorio.py`; Test `tests/servicos/test_contagem.py`, `tests/api/test_inicio_api.py`

**Produces:** `assinatura_dos_dados(sessao) -> str` (uma consulta, uma linha); `ContagemGuardada.obter(sessao, agora, calcular) -> ContagemSaida`.

A assinatura junta, calculado no servidor: maior `id` de `historico_imoveis`, `coletas`, `documentos`, `analises` e `anotacoes`; maior `id` e maior `reprocessada_em` de `visitas`; `md5` das linhas de `configuracao`, `aberturas_radar` e `lugares_evitados`; quantidade e maior `medido_em` de `medicoes_localizacao`; e `md5` de `numero`, `acompanhado`, `valor_mercado` e `reverificar_em` dos imóveis que têm algum desses preenchido. A conta também vence na virada do dia de São Paulo e depois de 6 horas, porque leilão encerra e verificação envelhece com a hora. O ícone pode ficar até 6 horas atrasado nesses dois casos; a página calcula sempre na hora.

- [ ] Testes: duas chamadas iguais calculam uma vez; cada escrita acima, feita por outra sessão, faz recalcular (um caso por tabela); virada do dia e 6 horas depois recalcula; a resposta é igual à de `contar_oportunidades`.
- [ ] Ver falhar, implementar, ver passar, commit `perf: reuse the badge count until the data changes`.

### Task 5: Backup semanal

**Files:** Create `adapters/backup.py`, `cli/backup.py`; Modify `adapters/ambiente.py` (`pg_dump_comando`), `scripts/agendar_ciclo.ps1`, `.env.example`; Test `tests/adapters/test_backup.py`, `tests/cli/test_backup_cli.py`

**Produces:** `radar backup [--dados-dir] [--agora]`: `pg_dump` em SQL, com `--no-owner --no-acl --exclude-table-data=mapas.*`, para `dados/backups/radar-AAAA-MM-DD.sql.gz`.

Mudou na construção: o formato custom gravava, mas não restaurava. O Postgres marca as colunas com `pg_attver`, e o `ALTER TABLE` recusa a opção na volta. `sem_opcao_recusada` tira essas linhas do SQL.

Os mapas ficam de fora: são 440 MB públicos, que `radar mapas` refaz, e gastariam o tráfego do mês.

- [ ] Testes, com o processo trocado por um dublê: não faz nada se o último tem menos de 7 dias; `--agora` ignora isso; grava em `.tmp` e só renomeia se o `pg_dump` saiu com 0; guarda os 8 mais novos e só apaga arquivos com esse nome; a senha vai por `PGPASSWORD` no ambiente e não aparece nos argumentos nem no erro; Docker desligado dá mensagem clara e código 1.
- [ ] `agendar_ciclo.ps1 -Nuvem`: a tarefa roda `apoio` e `backup`, sem `ciclo`, às 9h e às 14h de São Paulo, com o "iniciar assim que possível" que já existe (cobre o PC ligado mais tarde). `-SoMostrar` continua sem criar nada.
- [ ] Prova: restaurar um backup do banco local num banco novo e comparar as tabelas de `public`. Commit `feat: weekly database backup`.

### Task 6: Rodada no GitHub

**Files:** Create `.github/workflows/ciclo.yml`; Modify `README.md`, `AGENTS.md`

- [ ] `on`: `schedule` às `23 10,14,18 * * *` (UTC; 7h23, 11h23 e 15h23 em São Paulo) e `workflow_dispatch`. Nada de `push` ou `pull_request`.
- [ ] `if: github.ref == 'refs/heads/main' && vars.RADAR_NUVEM_LIGADA == 'true'`; `environment: nuvem`; `permissions: contents: read`; `concurrency: radar-ciclo` sem cancelar a que está rodando; `timeout-minutes: 30`; actions fixadas pelo SHA.
- [ ] Passos: checkout, `uv sync --locked --no-dev`, `python -m alembic current --check-heads` (banco desatualizado falha aqui; a migração é sempre feita à mão, no PC) e `python -m radar ciclo`.
- [ ] Segredos do ambiente `nuvem`, só no passo que usa: `RADAR_DATABASE_URL`, `RADAR_SMTP_HOST`, `RADAR_SMTP_USUARIO`, `RADAR_SMTP_SENHA`, `RADAR_EMAIL_REMETENTE`, `RADAR_EMAIL_DESTINATARIO`. Fixos no arquivo: `RADAR_SMTP_PORTA`, `RADAR_FONTE_LISTA=github`, `RADAR_NOTIFICADOR=smtp`, `RADAR_REGISTRO_PUBLICO=true`, `TZ=America/Sao_Paulo`.
- [ ] Rodar as checagens completas de backend, commit `feat: daily cycle on GitHub Actions` e abrir o PR.

### Task 7: A virada

Cada passo marcado com **[ok]** só acontece depois do sim do autor no chat. Nada do banco local é apagado.

- [ ] Ensaio: copiar o banco local para outro banco no Docker com os mesmos comandos, para acertar a ordem e o tempo.
- [ ] **[ok]** Parar quem grava (tarefa do Windows e `radar api`) e copiar para o Neon: `pg_dump` em SQL, com `--no-owner --no-acl --no-comments`, pelo filtro `sem_opcao_recusada`, e `psql -v ON_ERROR_STOP=1`. O Neon precisa estar sem tabelas; se não estiver, parar.
- [ ] Conferir cada tabela de `public` e `mapas` nos dois lados, com `TimeZone=UTC`: `count(*)` e `sum(hashtextextended(t::text, 0))`. A conta é feita no servidor e quase não gasta tráfego. Conferir também sequências, índices, migração 0019 e o tamanho (limite: 1 GB). Qualquer diferença para a virada.
- [ ] **[ok]** Trocar `RADAR_DATABASE_URL` no `.env` pela do Neon, guardando a antiga em `RADAR_DATABASE_URL_LOCAL`, e pôr `RADAR_FONTE_LISTA=github`. `RADAR_DATABASE_URL_TESTE` continua no Docker. Abrir a página do Radar e o MCP e comparar as contagens com as de antes.
- [ ] O autor cria o ambiente `nuvem` no GitHub, restrito à `main`, e cola os segredos.
- [ ] **[ok]** Ligar `RADAR_NUVEM_LIGADA`, disparar uma rodada à mão e ler o registro inteiro procurando dado pessoal. Ver se o Nominatim respondeu; se recusou, os endereços ficam para o `apoio` do PC.
- [ ] **[ok]** Trocar a tarefa do Windows com `agendar_ciclo.ps1 -Nuvem`.
- [ ] Uma semana depois: conferir tráfego, CU-horas e tamanho no painel do Neon. O banco local só sai quando o autor mandar.

**Voltar atrás:** desligar `RADAR_NUVEM_LIGADA`, pôr a URL local de volta em `RADAR_DATABASE_URL` e recriar a tarefa sem `-Nuvem`. O que foi gravado no Neon depois da virada não volta sozinho para o banco local.

## Fora deste plano

O MCP publicado e o usuário só de leitura dele (etapa 3), e religar os workflows de teste, que estão desligados à mão no GitHub.
