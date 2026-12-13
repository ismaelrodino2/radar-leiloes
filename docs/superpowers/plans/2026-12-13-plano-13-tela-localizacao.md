# Plano 13: Localização III — a tela (detalhe, lista, Configurações e e-mail) — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mostrar na página do Radar e no e-mail diário o que os planos 11 e 12 já calculam: a nota de localização aberta no detalhe, o link "ver no Google Maps", os botões "nunca mais este bairro/esta cidade" com toast e "desfazer", a nota numa coluna da lista, os lugares evitados e os parâmetros da nota nas Configurações, e a nota no e-mail.

**Architecture:** A página só mostra o que a API devolve (spec 6.7 e `AGENTS.md`). O que falta para isso entra no backend, com teste: o aviso de nota provisória (constante no `core`), os rótulos das faixas (os cortes são do `core`), a marca `fraca` e `provisoria` na lista, e se o lugar do "nunca mais" é novo (para o toast saber se oferece "desfazer"). O e-mail ganha uma linha de localização por imóvel, montada no `core/resumo.py`.

**Tech Stack:** o de sempre (Python 3.13, FastAPI, Pydantic; TypeScript, React, shadcn/ui, Vitest, Testing Library). Nada novo: o toast é um componente próprio, sem biblioteca.

**Spec:** `docs/superpowers/specs/2026-12-13-localizacao-design.md` (seções 3, 6.4, 6.5 e 6.7). Plano anterior: `2026-12-13-plano-12-nota-no-funil.md`.

## Decisões deste plano

1. **IBGE depois.** Sem os mapas do IBGE não há nota: o imóvel aparece como "localização ainda não medida" (o `texto_precisao` que a API já devolve) e nunca é filtrado pela nota. O Google Maps e o "nunca mais" funcionam sem nota.
2. **Nota provisória [decisão do autor, 13/12/2026].** `core/localizacao.py` ganha `NOTA_CALIBRADA = False` e `AVISO_NOTA_PROVISORIA = "Nota provisória, ainda não calibrada."`. Enquanto for `False`, toda nota mostrada (detalhe, lista e e-mail) leva o aviso. A calibração (spec 6.6) troca para `True`, com teste.
3. **"Desfazer" só para lugar novo.** `evitar_lugar` passa a devolver `(LugarEvitado, novo: bool)`, e `POST /lugares-evitados` devolve `novo`. O toast oferece "desfazer" só com `novo: true`; com `false` ele diz "já estava na lista desde dd/mm/aaaa" (o `DELETE` apagaria uma marcação antiga).
4. **Rótulos das faixas vêm da API.** `GET /configuracao` devolve, em `localizacao.faixas`, cada faixa com sinal, rótulo e pontos padrão, na ordem de `Faixa`. A página não escreve corte nenhum. Na entrada, `localizacao.faixas` é ignorado (a página manda de volta o que recebeu, como já faz com `regras.alterado`).
5. **Lista:** a coluna "Localização" mostra a nota com sinal ("+1", "−3") e "provisória" pequeno (o "parcial" fica no detalhe); vermelho só com `localizacao_fraca` verdadeiro (vem da API: `AvaliacaoLocalizacao.fraca`). Sem nota: "não medida", em cinza.
6. **E-mail:** cada item com nota ganha a linha "localização: nota −3, fraca (provisória, ainda não calibrada)". Sem nota, nenhuma linha (com o IBGE fora, seria a mesma frase em todo imóvel). Quando algum item mostra nota, o rodapé leva `ATRIBUICAO_MAPAS`.
7. **Toast:** componente próprio (`role="status"`), no canto de baixo; some sozinho depois de 8 s (`duracaoToastMs`, que os testes trocam) ou pelo "fechar". Depois do "nunca mais" e do "desfazer", a página lê o detalhe de novo (o estado e os alertas mudam na hora).
8. **Nada de migração.** As colunas e a tabela vieram na 0012.

## Global Constraints

- A página não calcula faixa, nota, "fraca" nem "provisória": só formata o que a API devolve (sinal "+"/"−" nos pontos é formatação).
- Vermelho só para risco: nota fraca, "localização fraca", red flag. Os erros de validação dos formulários continuam a única exceção.
- Toda tela que mostra nota leva `ATRIBUICAO_MAPAS` e `AVISO_TRIAGEM` (spec 3).
- Link do Google Maps só abre em aba nova (`target="_blank"`, `rel="noreferrer"`): o radar não lê nada do Google.
- A lista de lugares evitados nunca passa pelo TOML nem pelo git.
- Testes só com cidades, bairros e endereços inventados.
- Banco compartilhado: este plano não cria migração.

## Review Focus

1. **Configurações salvas sem mexer na nota:** o `PUT` com `localizacao.faixas` de volta no corpo não dá 422 e não muda limite nem pontos. Teste na Task 3.
2. **"Nunca mais" de um lugar que já estava na lista** (clicado em outro imóvel do mesmo bairro, ou com outra grafia): o toast não oferece "desfazer". Testes nas Tasks 2 e 6.
3. **Imóvel sem bairro no CSV** (bairro vazio): o botão "nunca mais este bairro" não aparece; o da cidade, sim. Teste na Task 6.
4. **Ponto digitado errado** ("1,5", vazio, 9): o contador diz "corrija os campos marcados" e o erro aparece no campo da faixa, sem quebrar a tela. Teste na Task 8.
5. **"Desfazer" que falha** (lugar já removido em outra aba: 404): o toast mostra a mensagem do erro, sem quebrar o detalhe. Teste na Task 6.

---

## Estrutura de arquivos

```
backend/src/radar/
  core/localizacao.py                 # (muda) NOTA_CALIBRADA, aviso_calibracao, ROTULO_SINAL, ROTULO_FAIXA
  core/resumo.py                      # (muda) linha de localização no e-mail, atribuição
  adapters/banco/repositorio.py       # (muda) evitar_lugar devolve (lugar, novo)
  api/{esquemas.py, montagem.py, app.py}
backend/tests/{core,api,adapters/banco}/...
extension/src/radar/
  api.ts                              # (muda) tipos e lugares evitados
  formato.ts                          # (muda) formatarPontos
  componentes.tsx                     # (muda) Toast
  telas/Localizacao.tsx               # novo: o bloco de localização do detalhe
  telas/{Detalhe,Lista,Configuracoes}.tsx
  telas/LugaresEvitados.tsx           # novo: a seção das Configurações
extension/tests/radar/...
```

---

### Task 1: Aviso de nota provisória e rótulos das faixas (core)

**Files:**
- Modify: `backend/src/radar/core/localizacao.py`
- Test: `backend/tests/core/test_localizacao.py`

**Interfaces:**
- Produces:
  - `NOTA_CALIBRADA = False`; `AVISO_NOTA_PROVISORIA = "Nota provisória, ainda não calibrada."`
  - `aviso_calibracao(avaliacao: AvaliacaoLocalizacao | None) -> str | None`: o aviso quando há nota e `NOTA_CALIBRADA` é falso (lê a constante na hora da chamada, para o teste trocar com `monkeypatch`)
  - `ROTULO_SINAL: Mapping[Sinal, str]`: "Comércio a pé", "Renda do setor", "Vila", "Enchente de 2024", "Setor do Censo", "Cidade procurada"
  - `ROTULO_FAIXA: Mapping[Faixa, str]`, montado com as constantes de corte (nunca número escrito à mão): "100 ou mais comércios a até 1 km", "30 a 99", "10 a 29", "1 a 9", "nada no OSM"; "1,5 ou mais da mediana da cidade", "1,1 a 1,5", "0,8 a 1,1", "0,5 a 0,8", "menos de 0,5"; "dentro de vila", "vila a até 100 m", "vila a até 300 m", "vila mais longe"; "alagou em 2024", "não alagou", "sem mapa de enchente"; "setor rural", "setor urbano"; "cumpre dois critérios ou mais", "cumpre um critério", "nenhum critério"

- [ ] **Step 1: Testes que falham**

```python
def test_aviso_de_nota_provisoria_so_com_nota():
    assert aviso_calibracao(avaliar_localizacao(medicao_completa())) == "Nota provisória, ainda não calibrada."
    assert aviso_calibracao(None) is None
    assert aviso_calibracao(avaliar_localizacao(Medicao(PrecisaoEndereco.NAO_ACHADO, None, None))) is None

def test_nota_calibrada_tira_o_aviso(monkeypatch):
    monkeypatch.setattr(localizacao, "NOTA_CALIBRADA", True)
    assert aviso_calibracao(avaliar_localizacao(medicao_completa())) is None

def test_toda_faixa_tem_rotulo_e_todo_sinal_tambem():
    assert set(ROTULO_FAIXA) == set(Faixa) and set(ROTULO_SINAL) == set(Sinal)

def test_rotulos_seguem_os_cortes():
    assert ROTULO_FAIXA[Faixa.COMERCIO_MUITO] == "100 ou mais comércios a até 1 km"
    assert ROTULO_FAIXA[Faixa.VILA_ATE_300] == "vila a até 300 m"
    assert ROTULO_FAIXA[Faixa.RENDA_MUITO_BAIXA] == "menos de 0,5 da mediana da cidade"
```

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/core/test_localizacao.py -v`
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar e ver passar; ruff e mypy; commit** — `feat(core): provisional score notice and labels for score bands`

---

### Task 2: "Nunca mais" diz se o lugar é novo

**Files:**
- Modify: `backend/src/radar/adapters/banco/repositorio.py`, `backend/src/radar/api/esquemas.py`, `backend/src/radar/api/app.py`
- Test: `backend/tests/adapters/banco/test_lugares_evitados_banco.py`, `backend/tests/api/test_lugares_api.py`

**Interfaces:**
- Produces: `evitar_lugar(sessao, cidade, bairro, agora) -> tuple[LugarEvitado, bool]` (`True` = criado agora); `LugarEvitadoSaida.novo: bool = False` (o mesmo esquema serve o `GET`, sempre `false`; só o `POST` preenche)

- [ ] **Step 1: Testes que falham**: no banco, o primeiro `evitar_lugar` devolve `novo is True` e o segundo, com outra grafia, `False` e o mesmo `id`; na API, `POST` duas vezes → `novo` `true` e depois `false`; `GET` traz `novo: false`
- [ ] **Step 2: Rodar e ver falhar** (PostGIS de teste na 5433)
- [ ] **Step 3: Implementar** (os outros chamadores de `evitar_lugar` nos testes passam a desempacotar)
- [ ] **Step 4: Rodar e ver passar; commit** — `feat(api): tell whether an avoided place is new`

---

### Task 3: Localização na API para a tela

**Files:**
- Modify: `backend/src/radar/api/esquemas.py`, `backend/src/radar/api/montagem.py`
- Test: `backend/tests/api/test_imoveis.py`, `backend/tests/api/test_configuracao_api.py`

**Interfaces:**
- Consumes: Task 1
- Produces:
  - `ImovelSaida.localizacao_fraca: bool` (`AvaliacaoLocalizacao.fraca`; falso sem nota) e `ImovelSaida.nota_provisoria: bool` (`aviso_calibracao(...) is not None`)
  - `LocalizacaoSaida.aviso_calibracao: str | None`
  - `FaixaSaida`: `faixa: str`, `sinal: str`, `rotulo_sinal: str`, `rotulo: str`, `padrao: int`; `LocalizacaoConfigSaida.faixas: list[FaixaSaida]` (ordem de `Faixa`)
  - `LocalizacaoEntrada(ModeloLocalizacao)` com `extra="ignore"`, usada em `ConfiguracaoEntrada.localizacao`; o TOML continua com `ModeloLocalizacao` (extra proibido)

- [ ] **Step 1: Testes que falham**: imóvel com medição fraca e completa → na lista `localizacao_fraca` e `nota_provisoria` verdadeiros, no detalhe `aviso_calibracao` "Nota provisória, ainda não calibrada."; sem medição → os dois falsos e `aviso_calibracao` nulo; `GET /configuracao` traz 22 faixas, a primeira `comercio_muito` com `rotulo_sinal` "Comércio a pé" e `padrao` 2; `PUT /configuracao` com o corpo do `GET` (com `faixas`) dá 200 e mantém limite e pontos; `POST /configuracao/simular` com `localizacao.pontos.vila_dentro = 9` dá 422 com o campo `localizacao.pontos.vila_dentro`
- [ ] **Step 2: Rodar e ver falhar**
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar e ver passar; commit** — `feat(api): location flags, provisional notice and band labels for the page`

---

### Task 4: A nota no e-mail diário

**Files:**
- Modify: `backend/src/radar/core/resumo.py`
- Test: `backend/tests/core/test_resumo.py`

**Interfaces:**
- Consumes: Task 1; `ATRIBUICAO_MAPAS`
- Produces: `ItemResumo.localizacao: str = ""`; `linha_localizacao(avaliacao: AvaliacaoLocalizacao | None) -> str`: `""` sem nota; senão "localização: nota +1", com ", parcial" quando parcial, ", fraca" quando fraca e " (provisória, ainda não calibrada)" com o aviso. `_item` preenche; texto e HTML mostram a linha depois do motivo; o rodapé (texto e HTML) leva `ATRIBUICAO_MAPAS` quando algum item tem a linha. `renderizar_verificacao` também.

- [ ] **Step 1: Testes que falham**: `linha_localizacao(None) == ""`; nota −3 completa e fraca → "localização: nota −3, fraca (provisória, ainda não calibrada)"; nota 1 parcial → "localização: nota +1, parcial (provisória, ainda não calibrada)"; com `NOTA_CALIBRADA` verdadeiro, sem o parêntese; o resumo com um imóvel novo medido traz a linha no texto e no HTML e a atribuição no rodapé; sem medição, nem a linha nem a atribuição
- [ ] **Step 2: Rodar e ver falhar**
- [ ] **Step 3: Implementar** (o sinal de menos é "−", U+2212, o mesmo da página)
- [ ] **Step 4: Rodar a suíte e ver passar; commit** — `feat(email): location score line in the daily summary`

---

### Task 5: Tipos e chamadas da extensão

**Files:**
- Modify: `extension/src/radar/api.ts`, `extension/src/radar/formato.ts`, `extension/tests/radar/apiFalsa.ts`, `extension/tests/radar/dados.ts`
- Test: `extension/tests/radar/api.test.ts`, `extension/tests/radar/formato.test.ts`

**Interfaces:**
- Consumes: Tasks 2 e 3
- Produces:
  - Tipos: `ItemImovel.nota_localizacao: number | null`, `localizacao_fraca: boolean`, `nota_provisoria: boolean`; `LocalizacaoDetalhe` (`nota`, `fraca`, `parcial`, `precisao`, `texto_precisao`, `aviso_calibracao`, `parcelas: ParcelaLocalizacao[]`, `google_maps`, `atribuicao`, `aviso`) em `DetalheImovel.localizacao`; `Configuracao.localizacao: { limite: number; pontos: Record<string, number>; faixas: FaixaLocalizacao[] }` (deixa de ser opcional); `LugarEvitado` (`id`, `cidade`, `bairro: string | null`, `criado_em`, `novo`)
  - `ApiPagina.listarLugaresEvitados(): Promise<LugarEvitado[]>`, `evitarLugar(cidade: string, bairro: string | null): Promise<LugarEvitado>`, `removerLugarEvitado(id: number): Promise<void>` (`DELETE`, 204 sem corpo)
  - `formatarPontos(n: number): string`: "+2", "0", "−3" (U+2212)

- [ ] **Step 1: Testes que falham**: `evitarLugar("Cidade X", null)` faz `POST /lugares-evitados` com `{"cidade":"Cidade X","bairro":null}`; `removerLugarEvitado(7)` faz `DELETE /lugares-evitados/7` e não lê corpo; `formatarPontos(-3) === "−3"`, `formatarPontos(2) === "+2"`, `formatarPontos(0) === "0"`
- [ ] **Step 2: `npm test` e ver falhar**
- [ ] **Step 3: Implementar** (dados de exemplo com a localização "não medida" por padrão)
- [ ] **Step 4: `npm test`, `npm run typecheck`, `npm run lint`; commit** — `feat(extension): location types and avoided-place calls`

---

### Task 6: Bloco de localização no detalhe

**Files:**
- Create: `extension/src/radar/telas/Localizacao.tsx`
- Modify: `extension/src/radar/telas/Detalhe.tsx`, `extension/src/radar/componentes.tsx` (o `Toast`)
- Test: `extension/tests/radar/Detalhe.test.tsx`

**Interfaces:**
- Consumes: Task 5
- Produces: `Localizacao({ d, aoEvitar }: { d: DetalheImovel; aoEvitar: (bairro: string | null) => void })`; `Toast({ texto, acao?, aoFechar, duracaoMs })`; `Detalhe` ganha a prop `duracaoToastMs = 8000`

O bloco segue o desenho da spec 6.7: título "Localização: nota −3, localização fraca" (vermelho só com `fraca`; sem nota, "Localização ainda não medida."), o `aviso_calibracao`, uma linha por parcela (`texto` e `formatarPontos(pontos)`), o `texto_precisao`, os botões "ver no Google Maps" (`LinkExterno`), "nunca mais este bairro" (só com bairro não vazio) e "nunca mais esta cidade", a atribuição (só com parcelas) e o aviso.

- [ ] **Step 1: Testes que falham**:
  - sem nota: mostra "Localização ainda não medida." e o link "ver no Google Maps" com o `href` da API e `target="_blank"`
  - com nota fraca: "nota −3, localização fraca" com a classe `text-destructive`, as parcelas com "−2" e "+1", "Nota provisória, ainda não calibrada." e a atribuição
  - "nunca mais este bairro" chama `evitarLugar(cidade, bairro)`, lê o detalhe de novo e mostra o toast "Bairro Centro de Cidade X na lista "nunca mais"." com "desfazer"; "desfazer" chama `removerLugarEvitado(id)`, lê o detalhe de novo e mostra "Desfeito."
  - lugar que já estava (`novo: false`): toast "Já estava na lista desde 01/12/2026.", sem "desfazer"
  - bairro vazio: só "nunca mais esta cidade"
  - "desfazer" com erro 404: o toast mostra "lugar não está na lista"
- [ ] **Step 2: `npm test` e ver falhar**
- [ ] **Step 3: Implementar**
- [ ] **Step 4: `npm test`, typecheck e lint; commit** — `feat(radar): location block, Google Maps link and never-again buttons`

---

### Task 7: Coluna da nota na lista

**Files:**
- Modify: `extension/src/radar/telas/Lista.tsx`
- Test: `extension/tests/radar/Lista.test.tsx`

- [ ] **Step 1: Testes que falham**: coluna "Localização"; nota −3 fraca → "−3" com `text-destructive` e "provisória"; nota 1 → "+1" sem `text-destructive`; sem nota → "não medida"
- [ ] **Step 2: Ver falhar**
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Ver passar; commit** — `feat(radar): location score column in the list`

---

### Task 8: Configurações — lugares evitados e nota de localização

**Files:**
- Create: `extension/src/radar/telas/LugaresEvitados.tsx`
- Modify: `extension/src/radar/telas/Configuracoes.tsx`
- Test: `extension/tests/radar/Configuracoes.test.tsx`

**Interfaces:**
- Consumes: Task 5
- Produces: `LugaresEvitados({ api })`: carrega a lista ao abrir; uma linha por lugar ("Cidade X, bairro Centro" ou "Cidade X (cidade inteira)", "desde dd/mm/aaaa") com "remover"; lista vazia: "Nenhum lugar na lista. Use "nunca mais" no detalhe de um imóvel."

A seção "Nota de localização" mostra o limite ("nota igual ou abaixo disto é localização fraca") e um campo inteiro por faixa, agrupado por `rotulo_sinal`, com "padrão: −3" ao lado. Os campos entram no mesmo `montada` do contador ao vivo; o corpo leva `localizacao: { limite, pontos }` (sem `faixas`). Campo que não é número inteiro vira erro local ("use um número inteiro, ex.: -2"), como os campos em reais.

- [ ] **Step 1: Testes que falham**:
  - os switches "lugar que você evita" e "localização fraca" aparecem
  - a lista de lugares mostra os lugares e "remover" chama `removerLugarEvitado(id)` e tira a linha
  - trocar o ponto de "vila_dentro" para 0 chama `simular` com `localizacao.pontos.vila_dentro === 0`
  - "1,5" num ponto: o contador diz "corrija os campos marcados para ver quantos passam" e o campo mostra o erro
  - erro do servidor em `localizacao.pontos.vila_dentro` aparece no campo da faixa
  - "Salvar" manda `localizacao` sem `faixas`
- [ ] **Step 2: Ver falhar**
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Ver passar; commit** — `feat(radar): avoided places and location score settings`

---

### Task 9: Documentação e verificação completa

**Files:**
- Modify: `AGENTS.md`, `docs/superpowers/specs/2026-12-13-localizacao-design.md` (andamento), `extension/e2e/*` só se o teste de ponta quebrar com os campos novos

- [ ] **Step 1:** `AGENTS.md`: `NOTA_CALIBRADA` (a calibração troca para `True`, com teste) e o `novo` do `POST /lugares-evitados`
- [ ] **Step 2:** Backend: `uv sync --locked`, `ruff check .`, `ruff format --check .`, `mypy src tests`, `pytest` (com o PostGIS de teste). Extensão: `npm ci`, `lint`, `typecheck`, `test`, `build`, `test:e2e`
- [ ] **Step 3: Commit** — `docs: location screen`

---

## Depois do merge (com o autor)

1. A pasta principal precisa de `git pull` (sem migração). O e-mail das 07:00 passa a mostrar a linha de localização só quando houver nota.
2. Quando o IBGE voltar: carga, `localizar` e calibração (spec 6.6). Se a calibração passar, `NOTA_CALIBRADA = True` com o teste ajustado.
3. Pendências da revisão do plano 12 (se o autor quiser): nota parcial acima do limite conta como "passou"; dois `POST` simultâneos do mesmo lugar dão 500.
