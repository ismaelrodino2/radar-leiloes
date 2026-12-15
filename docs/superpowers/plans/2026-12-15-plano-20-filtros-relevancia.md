# Filtros e ordenação por relevância Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a lista de Imóveis ganha a aba "Quase passou", o seletor "Ordenar por" e a chave "só novos", com as regras no servidor.

**Architecture:** `core/ordem.py` (puro) define "quase passou", a falta de caixa e as chaves de ordem; `servicos/inicio.py` diz quais números são novos desde a última abertura; a API recebe os parâmetros e devolve três campos novos por item; a página só os chama e mostra.

**Tech Stack:** Python 3.14, FastAPI, pytest; React 19, TypeScript, Vitest, Testing Library.

**Spec:** `docs/superpowers/specs/2026-12-15-filtros-relevancia-design.md`

## Global Constraints

- Backend: `uv run python -m ...` em `backend/`. Conferência final: `uv run python -m pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run python -m mypy src tests`. Extensão (em `extension/`): `npm test`, `npm run typecheck`, `npm run lint`, `npm run test:e2e`, `npm run build`.
- TDD: o teste primeiro, visto falhando. `core` sem I/O. A página não calcula regra de negócio: só chama a API e mostra; dinheiro chega como texto.
- Branch `feat/list-filters`; commits em inglês, sem `Co-Authored-By`. Código, docs e textos da tela em português.
- Nada é inventado: só motivos, caixa, desconto e histórico que já existem.

## Review Focus

- `quase_passou` só para `fora_do_funil`: quem saiu da lista, quem passou e quem tem red flag nunca entram, mesmo com um motivo.
- `falta_caixa` é um valor positivo com duas casas, só quando o único motivo é o caixa; nos outros motivos é `None`.
- `ordem` inválida dá 422, não 500; `estado=cabe_no_caixa&quase_passou=true` dá lista vazia, não erro.
- A ordem padrão de quem passou não muda; só muda dentro de "Fora do funil" (menos motivos primeiro). Empates sempre pelo número.
- Sem marca de abertura (primeira vez), "novos" usa a janela de 24 h, como `novidades_atuais`; imóvel que entrou e saiu depois não vira "novo".

---

### Task 1: Regras puras de ordem (`core/ordem.py`)

**Files:**
- Create: `backend/src/radar/core/ordem.py`
- Modify: `backend/src/radar/api/montagem.py` (a constante `ORDEM_DOS_ESTADOS` e `chave_de_ordem` passam para o novo módulo), `backend/src/radar/api/app.py` (import), e os testes que importam `chave_de_ordem` ou `ORDEM_DOS_ESTADOS` de `montagem` (procure com grep)
- Test: `backend/tests/core/test_ordem.py`

**Interfaces:**
- Produces: `class OrdemImoveis(StrEnum)` com `RELEVANCIA="relevancia"`, `NOVOS="novos"`, `MENOR_CAIXA="menor_caixa"`, `MAIOR_DESCONTO="maior_desconto"`; `ORDEM_DOS_ESTADOS` (a mesma tupla de hoje); `quase_passou(item: ImovelAvaliado) -> bool`; `falta_caixa(item: ImovelAvaliado) -> Decimal | None`; `chave_de_ordem(item: ImovelAvaliado, ordem: OrdemImoveis = OrdemImoveis.RELEVANCIA, novos: AbstractSet[str] = frozenset()) -> tuple[Any, ...]`. `ImovelAvaliado` vem de `radar.core.avaliado`; os fatos que as funções leem são `item.estado`, `item.resultado.motivos`, `item.resultado.sobra`, `item.resultado.caixa.total`, `item.resultado.imovel.numero` e o desconto (`item.desconto_real` se houver, senão `item.resultado.imovel.desconto`).

- [ ] **Step 1: Write the failing tests** em `tests/core/test_ordem.py`, montando itens com os auxiliares de `tests/fabricas.py` (`avaliado(...)`, que aceita `passou=False` e campos do imóvel; ajuste os motivos com `dataclasses.replace` no `resultado` quando precisar de um número exato de motivos):
  - `test_quase_passou_e_fora_do_funil_com_um_motivo_so`: um motivo → `True`; dois → `False`; passou → `False`; `SAIU_DA_LISTA` com um motivo → `False`.
  - `test_falta_caixa_so_quando_o_unico_motivo_e_o_caixa`: motivo `CAIXA` com sobra `-2500.00` → `Decimal("2500.00")`; motivo `PRECO` → `None`; passou → `None`.
  - `test_relevancia_mantem_o_estado_e_poe_menos_motivos_primeiro`: um `CABE_NO_CAIXA` vem antes de um `FORA_DO_FUNIL`; entre dois fora do funil, o de 1 motivo vem antes do de 3 mesmo com caixa maior; empate no mesmo número de motivos desempata pelo caixa e depois pelo número.
  - `test_novos_poe_os_novos_antes`: com `novos={"B"}`, B vem antes de A mesmo que A seja melhor; entre novos e entre não novos vale a relevância.
  - `test_menor_caixa_ignora_o_estado` e `test_maior_desconto_usa_o_desconto_real_quando_ha`: a ordem dos dois casos conforme o nome.
- [ ] **Step 2: Run** `uv run python -m pytest tests/core/test_ordem.py -q`. Expected: FAIL (módulo não existe).
- [ ] **Step 3: Implement** o módulo e mover `ORDEM_DOS_ESTADOS` e a antiga `chave_de_ordem` de `api/montagem.py` para ele, trocando os imports. A chave de `RELEVANCIA` é `(índice do estado, len(motivos), caixa.total, numero)`; `NOVOS` põe `0 if numero in novos else 1` na frente dela; `MENOR_CAIXA` é `(caixa.total, numero)`; `MAIOR_DESCONTO` é `(-desconto, numero)`. O chamador antigo (`escolhidos.sort(key=chave_de_ordem)`) continua valendo com a ordem padrão.
- [ ] **Step 4: Run** `uv run python -m pytest tests/core/test_ordem.py tests/api -q`. Expected: PASS (a API continua com a mesma ordem padrão para quem passou).
- [ ] **Step 5: Commit** `git add backend && git commit -m "feat: pure ordering and near-miss rules for the list"`.

---

### Task 2: Quais imóveis são novos na lista

**Files:**
- Modify: `backend/src/radar/servicos/inicio.py`
- Test: `backend/tests/servicos/test_inicio.py` (ou o arquivo onde estão os testes de `novidades_atuais`; procure com grep)

**Interfaces:**
- Consumes: `numeros_com_evento_desde(sessao, inicio, evento, apos_id=..., ate_id=...)`, `EventoHistorico.ENTROU` e `.VOLTOU`, `ler_marcas_abertura`, `maior_id_do_historico`, `JANELA_PRIMEIRA_ABERTURA`.
- Produces: `numeros_novos_na_lista(sessao: Session, agora: datetime) -> set[str]`: os números com evento ENTROU ou VOLTOU na mesma janela de `novidades_atuais` (desde a marca anterior; sem marca, as últimas 24 h), sem registrar abertura.

- [ ] **Step 1: Write the failing tests**: `test_novos_na_lista_sem_marca_usa_24_horas` (um imóvel coletado agora entra; um coletado há 3 dias, não), `test_novos_na_lista_desde_a_ultima_abertura` (depois de `registrar/gravar` uma abertura, só o que entrou depois dela), `test_novos_na_lista_nao_registra_abertura` (as marcas não mudam), `test_imovel_que_saiu_depois_nao_e_novo_para_o_filtro_de_ativos` só se o histórico já cobrir; se não, omita este e registre a decisão.
- [ ] **Step 2: Run** o arquivo de testes. Expected: FAIL.
- [ ] **Step 3: Implement** `numeros_novos_na_lista` em uma linha de janela que reaproveita o cálculo de `novidades_atuais` (extraia o par `(inicio, apos_id)` para um auxiliar se ajudar a não duplicar).
- [ ] **Step 4: Run** o mesmo comando. Expected: PASS.
- [ ] **Step 5: Commit** `git add backend && git commit -m "feat: which properties are new in the list since the last opening"`.

---

### Task 3: A API: parâmetros e campos novos

**Files:**
- Modify: `backend/src/radar/api/esquemas.py` (`ImovelSaida`), `backend/src/radar/api/montagem.py` (`montar_item`), `backend/src/radar/api/app.py` (`GET /imoveis`)
- Test: `backend/tests/api/test_imoveis_filtros.py`; ajustar o dict exato de `tests/api/test_imoveis.py` e as fábricas de item que listam todos os campos

**Interfaces:**
- Consumes: `OrdemImoveis`, `quase_passou`, `falta_caixa`, `chave_de_ordem` (Task 1); `numeros_novos_na_lista` (Task 2).
- Produces: `ImovelSaida.quase_passou: bool`, `falta_caixa: str | None`, `novo_na_lista: bool`; `montar_item(item, regras, novidade=None, fotos=(), novo_na_lista=False)`; `GET /imoveis?ordem=&quase_passou=&novos=` (combináveis com `estado`, `cidade`, `acompanhados`).

- [ ] **Step 1: Write the failing tests** em `tests/api/test_imoveis_filtros.py` (mesmo padrão de `test_imoveis_ponto.py`: `_preparar`, `_cliente`, `AUTH`):
  - `test_item_traz_quase_passou_e_falta_de_caixa`: com `caixa_disponivel` baixo o suficiente para falhar só no caixa, o item tem `quase_passou` verdadeiro e `falta_caixa` igual ao texto `"NNN.NN"` do déficit; um item que passa tem `quase_passou` falso e `falta_caixa` nulo.
  - `test_filtro_quase_passou`: `?quase_passou=true` devolve só esses; `?estado=cabe_no_caixa&quase_passou=true` devolve `[]` com status 200.
  - `test_filtro_novos` e `test_item_marca_novo_na_lista`: imóvel coletado agora tem `novo_na_lista` verdadeiro; com uma abertura gravada depois da coleta, falso e `?novos=true` o esconde.
  - `test_ordem_*`: uma por ordem (`relevancia`, `novos`, `menor_caixa`, `maior_desconto`) com 2 ou 3 imóveis (CSV com `LINHA_OK` trocando número, preço e desconto) conferindo a ordem dos números.
  - `test_ordem_invalida_da_422`.
- [ ] **Step 2: Run** `uv run python -m pytest tests/api/test_imoveis_filtros.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** os campos em `ImovelSaida` e `montar_item` (o `/inicio` não passa `novo_na_lista`: fica falso), os parâmetros em `GET /imoveis` (`ordem: OrdemImoveis = OrdemImoveis.RELEVANCIA`, `quase_passou: bool | None`, `novos: bool | None`; o conjunto de novos vem de `numeros_novos_na_lista` na mesma sessão) e a ordenação por `chave_de_ordem(a, ordem, novos)`.
- [ ] **Step 4: Run** `uv run python -m pytest -q` em `backend/`, depois ruff, format e mypy. Expected: tudo passa.
- [ ] **Step 5: Commit** `git add backend && git commit -m "feat: near-miss, new and ordering parameters in GET /imoveis"`.

---

### Task 4: A página

**Files:**
- Modify: `extension/src/radar/api.ts` (`ItemImovel`, `FiltroImoveis`, `listarImoveis`), `extension/src/radar/telas/Lista.tsx`, `extension/tests/radar/dados.ts` (ITEM com os campos novos), `extension/e2e/extensao.spec.ts` (se o item de mentira exigir os campos)
- Test: `extension/tests/radar/Lista.test.tsx`

**Interfaces:**
- Consumes: os campos e parâmetros da Task 3.
- Produces: `ItemImovel.quase_passou: boolean`, `falta_caixa: string | null`, `novo_na_lista: boolean`; `type OrdemImoveis = "relevancia" | "novos" | "menor_caixa" | "maior_desconto"`; `FiltroImoveis` ganha `ordem?`, `quase_passou?`, `novos?`, que `listarImoveis` manda como `ordem`, `quase_passou` e `novos` na consulta (só quando definidos).

- [ ] **Step 1: Write the failing tests** em `Lista.test.tsx` (API de mentira que guarda os filtros recebidos, como os testes de hoje):
  - `a aba "Quase passou" pede quase_passou=true` e a aba "Todos" não manda esse parâmetro.
  - `o seletor "Ordenar por" tem as quatro opções com Relevância marcada e, ao trocar, pede a ordem escolhida`.
  - `a chave "só novos" pede novos=true` e some ao desligar.
  - `o selo "novo" aparece no imóvel com novo_na_lista` e não nos outros.
  - `em "Quase passou", o motivo caixa mostra "falta R$ 2.500,00 no caixa"` (formatado com `formatarReais`, nunca calculado na página).
  - `lista vazia na aba nova diz "Nenhum imóvel passou em tudo menos um critério"`; vazia com "só novos" diz `"Nada novo desde a última abertura"`.
- [ ] **Step 2: Run** `npm test -- Lista`. Expected: FAIL.
- [ ] **Step 3: Implement** `api.ts` e `Lista.tsx`: a aba nova entre "Cabe no caixa" e "Não verificado" (o tipo `Aba` ganha `"quase_passou"`, que vira `filtro.quase_passou = true` sem `estado`), o seletor nativo com `Label` ("Ordenar por"), a chave "só novos" ao lado de "só acompanhados", o selo "novo" na célula do imóvel e a linha de falta de caixa na coluna do motivo. Trocar qualquer um volta ao "Carregando..." pelo caminho que `filtrar` já usa.
- [ ] **Step 4: Run** `npm test`, `npm run typecheck`, `npm run lint`, `npm run test:e2e`, `npm run build`. Expected: tudo passa.
- [ ] **Step 5: Commit** `git add extension && git commit -m "feat: near-miss tab, ordering and new-only switch in the list"`.

---

### Task 5: Docs e conferência no Edge

**Files:**
- Modify: `AGENTS.md`, `README.md`, `README.pt-BR.md`

- [ ] **Step 1: Document** em `AGENTS.md` (na descrição de `GET /imoveis`: parâmetros `ordem`, `quase_passou`, `novos`; campos `quase_passou`, `falta_caixa`, `novo_na_lista`; as regras de "quase passou" e "novo"; a ordem de `core/ordem.py`) e uma frase em cada README sobre a navegação por relevância.
- [ ] **Step 2: Verify** a conferência completa dos dois lados (comandos das Global Constraints). Expected: tudo passa.
- [ ] **Step 3: Verify na tela real:** reiniciar a API escondida a partir da pasta principal, `npm run build`, e com o Edge via Playwright (como em `scratchpad/layout.mjs`) abrir `#/` com a API de mentira de 8 imóveis (2 de um motivo só) e tirar uma captura: a aba "Quase passou" mostra os 2, o seletor e a chave aparecem. Expected: captura sem sobreposição.
- [ ] **Step 4: Commit** `git add AGENTS.md README.md README.pt-BR.md && git commit -m "docs: list filters and ordering by relevance"`.
