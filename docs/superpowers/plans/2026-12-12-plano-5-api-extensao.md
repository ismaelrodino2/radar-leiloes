# Plano 5: API e extensão mínima — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O usuário clica em ▶ no popup da extensão do Chrome. A extensão pede a fila ao servidor e abre a página de detalhe de cada imóvel numa aba de fundo, uma por vez. Ela lê o texto, envia ao servidor e para no primeiro sinal de anti-robô. O servidor guarda o texto bruto, interpreta as regras da etapa 2 e muda o estado do imóvel para verificado, red flag ou não verificado.

**Architecture:** No servidor, uma camada nova `radar/api/` (FastAPI, protegida por um token local) expõe `GET /fila` e `POST /visitas`. A fila é calculada na hora: entra quem passa na etapa 1 e ainda não foi visitado, quem mudou no CSV depois da última visita e quem pediu "verificar de novo". O parser da página e as regras da etapa 2 ficam no `core` (`pagina.py`, `estado.py`). A extensão em `extension/` (Manifest V3, TypeScript, Vite, React só no popup) é fina: a lógica da rodada é um módulo puro, testado com Vitest, e o acesso ao Chrome fica num adaptador pequeno.

**Tech Stack:** FastAPI, uvicorn, Node.js LTS, npm, TypeScript, Vite, React, Vitest, ESLint (typescript-eslint), `@types/chrome`.

**Spec:** `docs/superpowers/specs/2026-12-12-radar-leiloes-design.md` (seções 6 "Extensão" e "Comunicação", 7 "Etapa 2" e "Quando um imóvel volta para a fila", 8.3, 8.4, 8.5, 9, 13 e 14). Reconhecimento: `docs/produto/recon-caixa-2026-12-12.md` ("Página de detalhe", "Teste descartável" e "Links que a página de detalhe traz"). **Depende dos planos 2 e 3.**

## Decisões deste plano (o usuário confirma ao revisar)

1. **Captura antes do parser** (spec, seção 14). As tarefas 1 a 3 entregam a rodada guardando só o texto bruto. O usuário roda uma rodada real, e o parser (Tarefa 4) é escrito olhando esses textos. Os testes usam exemplos escritos à mão, imitando os reais.
2. **Fila calculada, não gravada:** não existe tabela de fila. Assim ela nunca fica dessincronizada do CSV.
3. **Até 10 imóveis por play** (`limite` da fila), com **5 s** de pausa entre páginas e **30 s** de espera máxima por página.
4. **Token:** `radar token` gera um valor aleatório (`secrets.token_urlsafe(32)`). O usuário põe em `RADAR_API_TOKEN` no `.env` e cola uma vez nas opções da extensão. A API recusa qualquer pedido sem `Authorization: Bearer <token>`, menos `GET /saude`. Não há CORS liberado: páginas comuns do navegador não leem as respostas.
5. **Porta 8765**, só em `127.0.0.1` (`RADAR_API_PORTA`).
6. **Abas num grupo aberto chamado "Radar"**, criadas sem foco (`active: false`) e fechadas depois da leitura (spec, seção 9).
7. **Sinais de anti-robô:** a URL final sai de `venda-imoveis.caixa.gov.br`, ou contém `perfdrive` (domínio usado pelo Radware), ou o texto tem "confirme que você é humano", "captcha" ou "radware". Diante de qualquer um, a rodada para.
8. **API também no Docker Compose** (spec, seção 13), num perfil opcional `api`. No dia a dia, `uv run python -m radar api` basta.

## Global Constraints

- Tudo dos planos 2 e 3 continua valendo.
- Regras de navegação da spec 9, sem exceção: só imóveis que passaram na etapa 1; uma página por vez; parar no primeiro sinal de anti-robô, sem tentar resolver; nada escondido (sem mudar o User-Agent, sem esconder a automação); só leitura (nunca clicar em lance, proposta, login ou aceite).
- A extensão só abre URLs que começam com `https://venda-imoveis.caixa.gov.br/`; qualquer outra vira visita com `status = "erro"`, sem abrir aba. O servidor também só põe na fila links com esse começo.
- Toda regra de negócio fica no servidor. A extensão não decide se algo é red flag.
- Permissões da extensão: `tabs`, `tabGroups`, `scripting`, `storage`; `host_permissions` só para `https://venda-imoveis.caixa.gov.br/*`, `http://127.0.0.1/*` e `http://localhost/*`.
- Spec 8.4, quando a página não menciona o assunto: gravame → `passou` com a nota "a página não menciona; confira a matrícula"; condomínio e tributos → `nao_verificado`; ocupação → não avalia (a tela mostra a pendência "ocupação: confira").
- Trecho que fala do assunto mas o parser não reconhece → `nao_verificado`, nunca um chute.
- Quando as regras discordam, vale o mais grave: red flag > não verificado > verificado.
- O texto bruto de cada visita fica guardado com a data, para reprocessar e para mostrar a fonte.
- JSON da API em `snake_case` português (`url_final`, `numero`). Dinheiro como texto.
- Exemplos de página nos testes são escritos à mão: ids fictícios, `RUA EXEMPLO`, sem nome nem CPF (spec, seção 14). Texto real copiado nunca entra no repositório.
- Extensão: TDD com Vitest, `tsc --noEmit` sem erro e ESLint sem aviso.
- Instalar programas (Node.js) e carregar a extensão no Chrome é tarefa do usuário: o plano diz o comando e espera.

## Review Focus

1. **Página que demora ou não carrega** (Caixa lenta, aba presa): depois de 30 s, a visita vai como `erro`, a aba fecha e a rodada segue para o próximo imóvel. Teste na Tarefa 3.
2. **Servidor do radar desligado ou token errado no meio da rodada:** a rodada para com a mensagem "servidor do radar fora do ar" ou "token recusado: confira nas opções", e nenhuma aba fica aberta. Testes na Tarefa 3.
3. **"Não há gravame" e "sem penhora averbada":** nunca red flag; viram "não verificado" (o radar não interpreta negação). Teste na Tarefa 4.
4. **Imóvel visitado que muda de preço no CSV:** volta para a fila na coleta seguinte; o que não mudou não volta, mesmo com a verificação antiga (só ganha o rótulo "verificação antiga" depois de 30 dias). Testes na Tarefa 2.
5. **Corpo enorme ou malformado no `POST /visitas`** (texto de vários MB, 10 mil links, número de imóvel desconhecido): `422` ou `404` com mensagem, nada gravado. Teste na Tarefa 2.

---

## Estrutura de arquivos

```
compose.yaml                           # (muda) serviço api no perfil "api"
backend/
  Dockerfile
  migrations/versions/0003_visitas.py
  src/radar/
    core/fila.py                       # precisa_verificar, verificacao_antiga, VERIFICACAO_ANTIGA
    core/pagina.py                     # Link, LeituraPagina, interpretar_pagina
    core/estado.py                     # (muda) StatusVisita, Verificacao, decidir_estado
    adapters/ambiente.py               # (muda) api_token, api_porta
    adapters/banco/modelos.py          # (muda) VisitaModelo; ImovelModelo.reverificar_em
    adapters/banco/repositorio.py      # (muda) gravar_visita, ultimas_visitas, ultimas_mudancas, visitas_para_reprocessar, atualizar_leitura
    servicos/fila.py                   # ItemFila, montar_fila
    servicos/verificacao.py            # VisitaRecebida, registrar_visita, reprocessar_visitas
    servicos/avaliacao.py              # (muda) ImovelAvaliado, avaliar_com_estado
    api/{__init__.py, app.py, esquemas.py}
    cli/main.py                        # (muda) token, api, visitas; funil com coluna Estado
  tests/core/{test_fila.py, test_pagina.py, test_estado.py (muda)}
  tests/paginas.py                     # textos de página escritos à mão
  tests/api/{__init__.py, test_app.py}
  tests/servicos/{test_fila.py, test_verificacao.py}
extension/
  package.json, tsconfig.json, vite.config.ts, eslint.config.js
  public/manifest.json
  popup.html, opcoes.html
  src/tipos.ts                         # ItemFila, VisitaEnviada, LeituraAba, Progresso, FimRodada
  src/desafio.ts                       # pareceDesafio, urlPermitida
  src/rodada.ts                        # executarRodada
  src/api.ts                           # criarApiRadar, ErroApi
  src/navegador.ts                     # criarNavegadorChrome (sem teste unitário; testado na rodada real)
  src/worker.ts                        # service worker: recebe "iniciar", guarda o progresso
  src/popup/{main.tsx, Popup.tsx, textos.ts}
  src/opcoes/{main.tsx, Opcoes.tsx}
  tests/{desafio.test.ts, rodada.test.ts, api.test.ts, textos.test.ts}
.github/workflows/extension.yml
```

---

### Task 1: API com token

**Files:**
- Create: `backend/src/radar/api/{__init__.py, app.py, esquemas.py}`
- Modify: `backend/src/radar/adapters/ambiente.py`, `backend/src/radar/cli/main.py`, `.env.example`, `backend/pyproject.toml` (via `uv add fastapi uvicorn`)
- Test: `backend/tests/api/{__init__.py, test_app.py}`, `backend/tests/adapters/test_ambiente.py`

**Interfaces:**
- Consumes: `criar_fabrica`, `carregar_ambiente`
- Produces:
  - `Ambiente` ganha `api_token: str | None = None` e `api_porta: int = 8765`
  - `criar_app(fabrica: sessionmaker[Session], token: str) -> FastAPI` — rotas `GET /saude` (sem token) → `{"ok": true}`; as próximas tarefas acrescentam rotas atrás da dependência `exigir_token`
  - `exigir_token` compara com `secrets.compare_digest`; falta ou erro → `401 {"detail": "token ausente ou inválido"}`
  - Comando `token`: imprime um token novo e a linha `RADAR_API_TOKEN=<token>` para colar no `.env`
  - Comando `api`: exige `api_token` (sem ele: `"Defina RADAR_API_TOKEN no .env (gere com `radar token`)."`, código 1) e roda `uvicorn.run(app, host="127.0.0.1", port=api_porta)`

- [ ] **Step 1: Escrever os testes que falham**

```python
def _cliente(fabrica, token="segredo"):
    return TestClient(criar_app(fabrica, token))

def test_saude_sem_token(fabrica):
    assert _cliente(fabrica).get("/saude").json() == {"ok": True}

def test_rota_protegida_sem_token_da_401(fabrica):
    r = _cliente(fabrica).get("/fila")
    assert r.status_code == 401 and r.json()["detail"] == "token ausente ou inválido"

def test_token_errado_da_401(fabrica):
    assert _cliente(fabrica).get("/fila", headers={"Authorization": "Bearer outro"}).status_code == 401

def test_comando_token_gera_valores_diferentes():
    a, b = (runner.invoke(app_cli, ["token"]).output for _ in range(2))
    assert "RADAR_API_TOKEN=" in a and a != b
```

`/fila` só existe na Tarefa 2; até lá, registre-a devolvendo `[]` atrás do token, para o teste do 401 já valer.

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/api -v` → FAIL (`ModuleNotFoundError: radar.api`)
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git add backend/src/radar backend/tests .env.example backend/pyproject.toml backend/uv.lock
git commit -m "feat(api): FastAPI app with local bearer token; radar token and radar api commands"
```

---

### Task 2: Fila e captura das visitas

**Files:**
- Create: `backend/migrations/versions/0003_visitas.py`, `backend/src/radar/core/fila.py`, `backend/src/radar/servicos/{fila.py, verificacao.py}`
- Modify: `backend/src/radar/adapters/banco/{modelos.py, repositorio.py}`, `backend/src/radar/api/{app.py, esquemas.py}`
- Test: `backend/tests/core/test_fila.py`, `backend/tests/servicos/{test_fila.py, test_verificacao.py}`, `backend/tests/api/test_app.py`

**Interfaces:**
- Consumes: `avaliar_ativos`, `ler_configuracao` (plano 3)
- Produces:
  - Tabela `visitas`: `id` PK; `numero` FK `imoveis.numero`, com índice; `visitada_em` timestamptz; `status` String(10); `url_final` Text; `texto` Text; `links` JSON; `imagens` JSON; `erro` Text nula. A Tarefa 5 acrescenta as colunas da leitura.
  - `ImovelModelo.reverificar_em: datetime | None` (timestamptz nula)
  - `VERIFICACAO_ANTIGA = timedelta(days=30)`
  - `precisa_verificar(ultima_visita_em: datetime | None, ultima_mudanca_em: datetime, reverificar_em: datetime | None) -> bool` — sem visita, ou mudança depois da visita, ou pedido depois da visita; `ultima_visita_em` conta só visitas `ok` (`erro` e `desafio` voltam a ser tentadas no play seguinte)
  - `verificacao_antiga(visitada_em: datetime, agora: datetime) -> bool` (mais de 30 dias)
  - `ultimas_visitas(sessao, so_ok: bool = False) -> dict[str, datetime]` (número → horário da última visita; por padrão de qualquer status, e a fila usa `so_ok=True`: só visita `ok` tira o imóvel da fila)
  - `ultimas_mudancas(sessao) -> dict[str, datetime]` (número → horário do último evento `entrou`, `mudou` ou `voltou`)
  - `gravar_visita(sessao, visita: VisitaRecebida, agora: datetime) -> int`
  - `@dataclass(frozen=True) class ItemFila`: `numero: str`, `link: str`
  - `montar_fila(sessao, configuracao: Configuracao, limite: int = 10) -> list[ItemFila]` — só quem passou na etapa 1, com `link` começando com `https://venda-imoveis.caixa.gov.br/`, em ordem de caixa necessário
  - `@dataclass(frozen=True) class VisitaRecebida`: `numero: str`, `url_final: str`, `status: StatusVisita`, `texto: str`, `links: tuple[Link, ...]`, `imagens: tuple[str, ...]`, `erro: str | None`
  - `StatusVisita(StrEnum)` (`OK = "ok"`, `DESAFIO = "desafio"`, `ERRO = "erro"`) e `Link(texto: str, href: str)` ficam no `core` (`estado.py` e `pagina.py`); nesta tarefa, só os tipos
  - `registrar_visita(fabrica, visita: VisitaRecebida, agora: datetime) -> int` (nesta tarefa, só grava e devolve o id)
  - Rotas: `GET /fila?limite=10` (de 1 a 10) → `[{"numero", "link"}]`; `POST /visitas` → `{"id": int}`. Esquema Pydantic: `texto` até 200.000 caracteres, `links` até 2.000 itens, `imagens` até 200, `status` só os três valores. Número desconhecido → `404 {"detail": "imóvel desconhecido"}`. Sem configuração no banco, `GET /fila` → `409 {"detail": "rode `radar configurar` primeiro"}`.

- [ ] **Step 1: Escrever os testes que falham**

```python
# test_fila.py (core)
def test_regras_da_fila():
    t = T1
    assert precisa_verificar(None, t, None)
    assert not precisa_verificar(t + HORA, t, None)
    assert precisa_verificar(t, t + HORA, None)               # mudou no CSV depois da visita
    assert precisa_verificar(t, t - HORA, t + HORA)           # pediu "verificar de novo"
    assert verificacao_antiga(t, t + timedelta(days=31)) and not verificacao_antiga(t, t + timedelta(days=29))

# test_fila.py (serviço)
def test_fila_so_com_quem_passa_e_nao_foi_visitado(fabrica, tmp_path):
    fora = LINHA_OK.replace("1000000000001", "1000000000002").replace("PORTO ALEGRE", "CANOAS")
    _preparar(fabrica, tmp_path, [LINHA_OK, fora])
    with fabrica() as s:
        assert montar_fila(s, ler_configuracao(s)) == [ItemFila("1000000000001", LINK_OK)]
    registrar_visita(fabrica, visita(numero="1000000000001"), AGORA + HORA)
    with fabrica() as s:
        assert montar_fila(s, ler_configuracao(s)) == []

def test_mudanca_no_csv_volta_para_a_fila(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(numero="1000000000001"), AGORA + HORA)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK.replace("150.000,00", "149.000,00")], AGORA + 2 * HORA)
    with fabrica() as s:
        assert [i.numero for i in montar_fila(s, ler_configuracao(s))] == ["1000000000001"]

# test_app.py
def test_post_visita_grava_texto_bruto(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).post("/visitas", headers=AUTH, json=VISITA_JSON)
    assert r.status_code == 200 and isinstance(r.json()["id"], int)

@pytest.mark.parametrize(("mudanca", "status"), [
    ({"texto": "x" * 200_001}, 422),
    ({"links": [{"texto": "a", "href": "b"}] * 2_001}, 422),
    ({"status": "talvez"}, 422),
    ({"numero": "999"}, 404),
])
def test_post_visita_invalida_nao_grava(fabrica, tmp_path, mudanca, status):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).post("/visitas", headers=AUTH, json={**VISITA_JSON, **mudanca})
    assert r.status_code == status
    with fabrica() as s:
        assert ultimas_visitas(s) == {}
```

`visita(**campos)`, `VISITA_JSON`, `LINK_OK`, `AUTH`, `_preparar` e `_coletar_arquivo` vão para `tests/fabricas.py`. `_preparar` grava a configuração (Conservador, com preferências que aceitam o imóvel padrão) e coleta as linhas com `OrigemColeta.ARQUIVO`.

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/core/test_fila.py tests/servicos tests/api -v` → FAIL
- [ ] **Step 3: Implementar (migração com `--autogenerate --rev-id 0003`, revisada)**
- [ ] **Step 4: Rodar e ver passar; aplicar a migração; commit**

```bash
git add backend/migrations backend/src/radar backend/tests
git commit -m "feat: computed verification queue and raw page capture endpoint"
```

---

### Task 3: Extensão mínima que captura

**Files:** os de `extension/` na estrutura acima, e `.github/workflows/extension.yml`

**Interfaces:**
- Consumes: `GET /fila`, `POST /visitas` (Tarefa 2)
- Produces (TypeScript):
  - `tipos.ts`:
    ```ts
    export interface ItemFila { numero: string; link: string }
    export interface LinkPagina { texto: string; href: string }
    export interface LeituraAba { urlFinal: string; texto: string; links: LinkPagina[]; imagens: string[] }
    export type StatusVisita = "ok" | "desafio" | "erro"
    export interface VisitaEnviada { numero: string; url_final: string; status: StatusVisita;
      texto: string; links: LinkPagina[]; imagens: string[]; erro: string | null }
    export interface Progresso { total: number; feitos: number; atual: string | null }
    export interface FimRodada { motivo: "concluida" | "desafio" | "api"; feitos: number; total: number; mensagem: string }
    export interface Navegador { lerPagina(url: string, timeoutMs: number): Promise<LeituraAba> } // abre, espera, lê e fecha
    export interface ApiRadar { buscarFila(): Promise<ItemFila[]>; enviarVisita(v: VisitaEnviada): Promise<void> }
    export class TempoEsgotado extends Error {}
    ```
  - `desafio.ts`: `pareceDesafio(urlFinal: string, texto: string): boolean`; `urlPermitida(url: string): boolean` (começa com `https://venda-imoveis.caixa.gov.br/`)
  - `rodada.ts`: `executarRodada(deps: { api: ApiRadar; navegador: Navegador; esperar: (ms: number) => Promise<void>; aoProgredir: (p: Progresso) => void }, opcoes?: { pausaMs?: number; timeoutMs?: number }): Promise<FimRodada>` — padrões 5000 e 30000
  - `rodada.ts`: `classificarLeitura(leitura: LeituraAba): { status: StatusVisita; erro: string | null }` — só rótulo: desafio → `desafio`; texto vazio ou só espaços (conteúdo ainda não desenhado) → `erro` com `"a página carregou sem texto"`; senão `ok`. Se a página é mesmo a de detalhe, quem decide é o servidor (R18, Tarefa 4)
  - `api.ts`: `criarApiRadar(baseUrl: string, token: string, buscar?: typeof fetch): ApiRadar`; `class ErroApi extends Error`
  - Mensagens: fila vazia → `"Nada para verificar."`; concluída → `"5 de 5 visitados."`, ou `"5 de 5 visitados (2 com erro)."` quando alguma visita foi `erro` ("visitados", não "verificados": quem diz se a página foi entendida é o servidor); desafio → `"O site pediu confirmação humana. Rodada parada em 2 de 5; abra a página no Chrome se quiser conferir."`; API → a mensagem do `ErroApi`
  - `popup/textos.ts`: `textoProgresso(p: Progresso): string` → `"3 de 5 visitados"`
  - `worker.ts`: ouve `chrome.runtime.onMessage` `{tipo: "iniciar"}`; ignora se já houver rodada; grava `Progresso` e `FimRodada` em `chrome.storage.session` (chave `rodada`); desafio põe `"!"` no badge; a rodada roda dentro de `comWorkerAcordado` e só começa depois de `fecharAbasEsquecidas` (chamada quando o worker sobe)
  - `navegador.ts`: cria a aba com `active: false`, põe no grupo "Radar" (cria o grupo se não existir; `collapsed: false`), espera `status === "complete"` ou o tempo esgotar, lê com `chrome.scripting.executeScript` (`document.body.innerText`, `[...document.links]` com texto e `href`, `[...document.images]` com `src`) e fecha a aba num `finally`
  - `navegador.ts`: `comWorkerAcordado<T>(f: () => Promise<T>, intervaloMs = 20000): Promise<T>` chama `chrome.runtime.getPlatformInfo()` a cada 20 s enquanto `f` roda e para num `finally`. Sem isso, o MV3 encerra o worker ocioso em cerca de 30 s, o mesmo tempo da espera por página, e o `finally` que fecha a aba nunca roda. `fecharAbasEsquecidas(): Promise<number>` fecha as abas do grupo "Radar" cuja URL (ou `pendingUrl`) começa com `https://venda-imoveis.caixa.gov.br/`: restos de um worker encerrado no meio da rodada

- [ ] **Step 1: Pedir ao usuário para instalar o Node.js**

```powershell
winget install OpenJS.NodeJS.LTS
```
Depois de reabrir o terminal, `node --version` precisa responder. Se o Controle de Aplicativo do Windows bloquear o `node.exe`, pare e avise o usuário: não contorne a proteção.

- [ ] **Step 2: Criar o projeto**

Em `extension/`: `npm init -y`, `npm install react react-dom`, `npm install -D vite @vitejs/plugin-react typescript vitest @types/chrome @types/react @types/react-dom eslint @eslint/js typescript-eslint`. Scripts: `build` (`vite build`), `test` (`vitest run`), `typecheck` (`tsc --noEmit`), `lint` (`eslint .`). O `vite.config.ts` tem três entradas, `popup.html`, `opcoes.html` e `src/worker.ts`, e o worker sai como `worker.js`, sem hash no nome. O `public/manifest.json` é o MV3 com as permissões das Global Constraints, `background.service_worker: "worker.js"` com `type: "module"`, `action.default_popup: "popup.html"`, `options_page: "opcoes.html"` e nome "Radar de Leilões".

- [ ] **Step 3: Escrever os testes que falham**

```ts
// desafio.test.ts
it.each([
  ["https://outro.site/x", "texto normal", true],
  ["https://validate.perfdrive.com/abc", "", true],
  ["https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel=1", "Confirme que você é humano", true],
  ["https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel=1", "Imóvel residencial em PORTO ALEGRE", false],
])("pareceDesafio(%s)", (url, texto, esperado) => expect(pareceDesafio(url, texto)).toBe(esperado))

// rodada.test.ts — fakes: api com fila fixa que guarda as visitas enviadas; navegador com respostas por URL
it("visita todos, em ordem, com pausa só entre páginas", async () => {
  const { deps, enviadas, esperas } = montar([ITEM1, ITEM2, ITEM3])
  const fim = await executarRodada(deps)
  expect(fim).toEqual({ motivo: "concluida", feitos: 3, total: 3, mensagem: "3 de 3 visitados." })
  expect(enviadas.map((v) => [v.numero, v.status])).toEqual([["1", "ok"], ["2", "ok"], ["3", "ok"]])
  expect(esperas).toEqual([5000, 5000])
})
it("para no desafio, envia a visita como desafio e não abre o próximo", async () => {
  const { deps, enviadas, abertas } = montar([ITEM1, ITEM2, ITEM3], { [ITEM2.link]: LEITURA_DESAFIO })
  const fim = await executarRodada(deps)
  expect(fim.motivo).toBe("desafio")
  expect(enviadas.map((v) => v.status)).toEqual(["ok", "desafio"])
  expect(abertas).toEqual([ITEM1.link, ITEM2.link])
})
it("tempo esgotado vira erro e a rodada segue", async () => {
  const { deps, enviadas } = montar([ITEM1, ITEM2], { [ITEM1.link]: new TempoEsgotado("30 s") })
  await executarRodada(deps)
  expect(enviadas.map((v) => v.status)).toEqual(["erro", "ok"])
})
it("link fora da Caixa não abre aba", async () => {
  const { deps, enviadas, abertas } = montar([{ numero: "9", link: "https://outro.site/x" }])
  await executarRodada(deps)
  expect(abertas).toEqual([]) ; expect(enviadas[0].status).toBe("erro")
})
it("servidor fora do ar para a rodada", async () => {
  const { deps } = montar([], {}, { buscarFila: () => Promise.reject(new ErroApi("servidor do radar fora do ar")) })
  expect(await executarRodada(deps)).toMatchObject({ motivo: "api", mensagem: "servidor do radar fora do ar" })
})

// api.test.ts
it("manda o token e lê a fila", async () => {
  const chamadas: [string, RequestInit | undefined][] = []
  const buscar = (async (u: string, i?: RequestInit) => { chamadas.push([u, i]); return new Response("[]") }) as typeof fetch
  await criarApiRadar("http://127.0.0.1:8765", "abc", buscar).buscarFila()
  expect(chamadas[0][0]).toBe("http://127.0.0.1:8765/fila?limite=10")
  expect(new Headers(chamadas[0][1]?.headers).get("Authorization")).toBe("Bearer abc")
})
it("401 vira mensagem de token", async () => {
  const buscar = (async () => new Response("", { status: 401 })) as typeof fetch
  await expect(criarApiRadar("http://x", "t", buscar).buscarFila()).rejects.toThrow("token recusado: confira nas opções")
})
it("falha de rede vira servidor fora do ar", async () => {
  const buscar = (async () => { throw new TypeError("Failed to fetch") }) as typeof fetch
  await expect(criarApiRadar("http://x", "t", buscar).buscarFila()).rejects.toThrow("servidor do radar fora do ar")
})

// textos.test.ts
it("textoProgresso", () => expect(textoProgresso({ total: 5, feitos: 3, atual: "1" })).toBe("3 de 5 visitados"))
```

- [ ] **Step 4: Rodar e ver falhar** — `npm test` → FAIL (módulos inexistentes)
- [ ] **Step 5: Implementar os módulos puros, depois `navegador.ts`, `worker.ts`, o popup (botão ▶ desabilitado durante a rodada, progresso, mensagem final e link para as opções) e as opções (URL do servidor, padrão `http://127.0.0.1:8765`, e token, em `chrome.storage.local`, com um botão "testar conexão" que chama `/saude` e depois `/fila`)**
- [ ] **Step 6: Rodar e ver passar** — `npm test && npm run typecheck && npm run lint && npm run build` → tudo passa e `dist/` tem `manifest.json`, `worker.js`, `popup.html` e `opcoes.html`
- [ ] **Step 7: CI da extensão** — `.github/workflows/extension.yml`: `actions/setup-node` com a versão LTS e cache npm, `working-directory: extension`, passos `npm ci`, `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`
- [ ] **Step 8: Commit**

```bash
git add extension .github/workflows/extension.yml
git commit -m "feat(extension): MV3 extension that visits the queue in background tabs and sends page text"
```

- [ ] **Step 9: Rodada real de captura (com o usuário)**

1. O usuário gera o token (`uv run python -m radar token`), põe no `.env` e sobe a API (`uv run python -m radar api`).
2. O usuário carrega `extension/dist` em `chrome://extensions` (modo do desenvolvedor → "Carregar sem compactação") e cola o token nas opções.
3. O usuário clica em ▶. Esperado: abas abrem no grupo "Radar" sem roubar o foco e fecham sozinhas, o popup mostra "N de N visitados" e `uv run python -m radar visitas` (Tarefa 4) lista as visitas com status `ok`.
Se aparecer desafio, a rodada para: anote no resumo e não repita.

---

### Task 4: Parser da página (core), escrito a partir das capturas

**Files:**
- Create: `backend/src/radar/core/pagina.py`, `backend/tests/paginas.py`
- Modify: `backend/src/radar/cli/main.py` (comando `visitas`)
- Test: `backend/tests/core/test_pagina.py`, `backend/tests/cli/test_visitas.py`

**Interfaces:**
- Consumes: `Achado`, `Regra`, `ResultadoRegra`, `Fonte` (plano 3)
- Produces:
  - `@dataclass(frozen=True) class Link`: `texto: str`, `href: str`
  - `@dataclass(frozen=True) class LeituraPagina`: `achados: tuple[Achado, ...]`, `codigo_edital: str | None`, `tem_link_matricula: bool`, `site_leiloeiro: str | None`, `fotos: tuple[str, ...]`, `pagina_de_detalhe: bool = True`
  - `interpretar_pagina(texto: str, links: Sequence[Link], imagens: Sequence[str]) -> LeituraPagina`
  - Comando `visitas [--limite 20]` (lista id, horário, número, status e tamanho do texto) e `visitas texto ID` (imprime o texto bruto, para estudar o formato)

Regras do parser (fonte `PAGINA` em todos os achados; ajustadas na execução a partir das 10 páginas reais capturadas):
- **Página de detalhe (R18)**: antes de qualquer regra, o parser confere se a página parece a de detalhe de um imóvel: uma linha que começa com `Número do imóvel:` e uma linha de título da seção de despesas (termina em `:` e cita `despesa(s)`). As 10 capturas reais têm as duas. Sem uma delas (texto vazio, aviso de "imóvel não disponível", página de erro da Caixa, conteúdo que ainda não tinha sido desenhado), `pagina_de_detalhe` é `False` e **todas** as regras da página saem `nao_verificado` com a nota `"a página lida não parece a de detalhe do imóvel"`, inclusive `matricula_indisponivel` (nunca um `achou` por falta do link). Os dados dos links (`codigo_edital`, `tem_link_matricula`, `site_leiloeiro`, `fotos`) saem do mesmo jeito.
- O texto é normalizado (`normalizar_texto`) e dividido em frases (por ponto final e por quebra de linha, sem frases vazias); cada regra olha frase a frase. Quando uma regra tem várias frases, vale a mais grave.
- `gravame` (o radar **não interpreta negação**; o pior erro aceitável é um `nao_verificado` a mais, nunca um `passou` falso):
  - nenhuma frase cita um termo de ônus (radicais, que pegam plurais e flexões: `gravame`, `gravad`, `penhor`, `indisponib`, `hipotec`, `usufrut`, `onus`, `onerad`, `aliena... fiduciari`, `arrest`, `sequestr`, `constric`, `bloque(i|ad)` (pega "bloqueio judicial" e "bloqueado"); antes, o texto perde o hífen invisível e os caracteres de largura zero) → `passou` com a nota `"a página não menciona; confira a matrícula"`;
  - alguma frase cita um termo **e** traz a marca do comprador (`por conta do`, `sob responsabilidade do`, `a cargo do` + `comprador`/`adquirente`/`arrematante`, ou `regularizacao ... comprador/adquirente/arrematante`) na própria frase, ou `regularizacao ...` (só essa forma, para uma linha de condomínio logo abaixo não virar marca) na frase seguinte, como na página real → `achou`;
  - qualquer outra citação, negada ou não ("não há gravame", "sem penhora averbada") → `nao_verificado` com a nota `"a página cita ônus; confira a matrícula"`. Negação nunca é red flag (spec 8.4), mas também não vira `passou`.
- `condominio_tributos` (**lista de permissão da seção inteira**, regras R11, R14 e R15: o pior erro aceitável é um `nao_verificado` a mais; toda folga é um modelo inteiro, nenhuma é lista de palavras proibidas). Cada assunto (condomínio; tributos ou IPTU) é avaliado por si, e as frases são cortadas também em cláusulas (`;` e ` - `):
  - menção ao assunto: cláusula com o radical `condomini` (ou `tribut`/`iptu`), em qualquer lugar da página. A única exceção é o título da página (a primeira linha toda em maiúsculas, sem `:`), que traz o nome do prédio ("CONDOMINIO RESIDENCIAL ...");
  - **seção de despesas**: começa numa linha de título que termina em `:` e cita `despesa(s)`, e precisa fechar numa linha igual ao texto de um link da página que seja o link conhecido `corretor... credenciad...`. Se fechar em outro título (linha que termina em `:`), em outro link ou no fim do texto, a seção é desconhecida. Nas 10 páginas reais há um título desses por página, e a seção fecha nesse link nas 10;
  - a seção só é conhecida se as frases dela forem, nesta ordem: (a) uma ou mais frases de assunto ou da CAIXA, onde a frase de assunto é inteira o modelo afirmativo do limite, com um prefixo opcional antes de ` - ` que seja inteiro o modelo de campanha (`imovel participante da campanha` + um nome de uma a quatro palavras que começam com maiúscula), e a frase da CAIXA é inteira o modelo "a CAIXA paga o que exceder o limite"; depois, opcional, (b) uma nota de ônus que seja inteira o modelo `imovel com <ônus> averbado(a)(s)/registrado(a)(s) na matricula`, onde `<ônus>` é uma lista de termos de ônus (gravame, penhora, indisponibilidade, hipoteca, usufruto, ônus, arresto, sequestro, constrição, alienação fiduciária) separados por `/`, `,`, `e` ou `ou`; e, logo depois dela, opcional, (c) a regularização, inteira o modelo `regularizacao` + `por conta`/`a cargo`/`sob responsabilidade` + `do(a)(s)` + comprador/adquirente/arrematante. Qualquer outra frase, em qualquer posição, deixa a seção desconhecida;
  - modelo afirmativo do limite: a cláusula inteira (sem pontuação) é rótulo do assunto + encargo do comprador (`sob/de responsabilidade`, `por conta`, `a cargo` + `do comprador/adquirente/arrematante`, com `debitos/dividas/despesas` opcional antes e `apenas/somente/so` opcional depois) + limite (`ate o limite de`, `ate`, `limitado(s)/(as) a`, `quando o debito for inferior a`, `se forem inferiores a`) + `10%` + `da/do/em relacao ao (valor de) avaliacao (do imovel)`. Nenhuma palavra a mais pode entrar;
  - `passou` só quando a cláusula do assunto casa o modelo **e** está numa seção conhecida. Sem título de seção, com o assunto citado fora dela ou com a seção desconhecida → `nao_verificado`;
  - marca do comprador sem nenhum `10%` na cláusula → `achou`, dentro ou fora da seção; qualquer outra coisa → `nao_verificado`;
  - um assunto que a página não cita → `nao_verificado`. O resultado é o mais grave dos dois: só passa se condomínio **e** tributos casarem o modelo.
- `fracao_ideal`: `fracao ideal`, `nua propriedade` ou `venda de direitos` → `achou`; senão `passou`.
- `matricula_indisponivel`: algum link com `/editais/matricula/` → `passou`; senão, um link cujo texto normalizado começa com `baixar matricula` → `passou` com a nota `"a página oferece o botão; o PDF é conferido no download"`; senão `achou`. Na Venda Online real, o botão "Baixar matrícula do imóvel" abre por JavaScript e o `href` é a própria página com `#`. `tem_link_matricula` segue a mesma regra.
- `ocupado`: o parser não avalia.
- `codigo_edital`: `href` que casa `/editais/([A-Za-z0-9]+)\.pdf` (sem diferenciar maiúsculas), fora de `/editais/matricula/`; o código sai em maiúsculas.
- `site_leiloeiro`: `href` do link cujo texto normalizado é `de seu lance`. `fotos`: imagens com `/fotos/` no caminho, sem repetição (a página real traz a mesma foto duas vezes), na ordem em que aparecem.
- Teste do banco de uso (`tests/core/test_pagina_real.py`): é pulado sem `.env`, com o banco fora do ar, sem visitas `ok` ou quando `RADAR_DATABASE_URL` aponta para um banco `*_teste` (caso do CI). Nunca mostra texto real, só contagens: os textos ficam dentro de um helper que devolve só um `Counter` (nada aparece nem com `pytest -l`). Os textos de `tests/paginas.py` são escritos com palavras próprias; só o vocabulário que o parser procura imita a página real.

Limitações conhecidas do parser (riscos teóricos, nunca vistos nas páginas reais):
- palavra quebrada entre linhas ou com letras espaçadas ("p e n h o r a") escapa dos radicais;
- "ação judicial", "execução fiscal", "inalienabilidade", "servidão" e termos parecidos não são termos de ônus: uma página que só cite esses termos dá `passou` no gravame, com a nota "a página não menciona; confira a matrícula" (o bloqueio judicial é termo de ônus: `bloque(i|ad)` o leva a `nao_verificado`);
- páginas de Leilão SFI e de Licitação Aberta tendem a dar `nao_verificado` em condomínio e tributos até existirem capturas reais delas e os modelos correspondentes;
- a seção de despesas fecha no link conhecido: uma frase que desmente o limite e venha **depois** desse link não é vista pela regra (nas 10 páginas reais, palavras como "pagamento" e "regras" aparecem logo depois do link, então estender a seção quebraria todas elas). Pelo mesmo motivo, o próprio texto do link de fecho não é lido como frase da seção;
- o nome da campanha do prefixo é livre (uma a quatro palavras com maiúscula inicial), e a primeira linha toda em maiúsculas é tratada como título da página, sem contar como menção a condomínio ou tributos;
- `matricula_indisponivel` com `passou` e a nota do botão quer dizer só que a página mostra o botão da matrícula; o PDF é conferido no download (plano 6).
- a regra de projeto é que toda lacuna conhecida erre para um `nao_verificado` a mais, nunca para um `passou` falso; as exceções são as já ditas acima (palavra quebrada ou espaçada, termos que não são de ônus e frase depois do link de fecho), e por isso as notas de gravame sempre mandam conferir a matrícula;
- Toda saída de análise já traz o aviso de estudo e triagem (`AVISO_ESTUDO`: não é assessoria jurídica nem financeira), e as notas de gravame mandam conferir a matrícula.

- [ ] **Step 1: Estudar as capturas reais**

Run: `uv run python -m radar visitas` e `uv run python -m radar visitas texto <id>` em todas as visitas `ok`. Anote, para cada regra, as frases reais que aparecem e as variações.
Depois, escreva em `tests/paginas.py` de 4 a 6 textos **à mão**, com a mesma estrutura e o mesmo vocabulário, mas com ids, endereços e valores trocados e sem nenhum nome: `PAGINA_SEM_ONUS`, `PAGINA_GRAVAME_COMPRADOR`, `PAGINA_CONDOMINIO_SEM_LIMITE`, `PAGINA_LIMITE_10`, `PAGINA_TRECHO_ESTRANHO` (cita gravame numa frase que não casa nada) e `LINKS_SFI` (com edital, matrícula, "Dê seu lance" e fotos). Se as frases reais pedirem padrões diferentes dos listados acima, ajuste os padrões e escreva a mudança no resumo da tarefa.

- [ ] **Step 2: Escrever os testes que falham**

```python
def _achado(leitura, regra):
    return next(a for a in leitura.achados if a.regra == regra)

def test_sem_mencao_a_gravame_passa_com_nota():
    a = _achado(interpretar_pagina(PAGINA_SEM_ONUS, LINKS_SFI, []), Regra.GRAVAME)
    assert a.resultado == ResultadoRegra.PASSOU and a.nota == "a página não menciona; confira a matrícula"

@pytest.mark.parametrize("frase", ["Não há gravame averbado.", "Sem penhora averbada na matrícula."])
def test_negacao_nao_e_red_flag(frase):  # o radar não interpreta negação: nunca achou, nunca passou
    assert _achado(interpretar_pagina(frase, LINKS_SFI, []), Regra.GRAVAME).resultado == ResultadoRegra.NAO_VERIFICADO

def test_gravame_por_conta_do_comprador():
    assert _achado(interpretar_pagina(PAGINA_GRAVAME_COMPRADOR, LINKS_SFI, []), Regra.GRAVAME).resultado == ResultadoRegra.ACHOU

def test_trecho_que_o_parser_nao_reconhece():
    assert _achado(interpretar_pagina(PAGINA_TRECHO_ESTRANHO, LINKS_SFI, []), Regra.GRAVAME).resultado == ResultadoRegra.NAO_VERIFICADO

def test_condominio():
    assert _achado(interpretar_pagina(PAGINA_CONDOMINIO_SEM_LIMITE, LINKS_SFI, []), Regra.CONDOMINIO_TRIBUTOS).resultado == ResultadoRegra.ACHOU
    assert _achado(interpretar_pagina(PAGINA_LIMITE_10, LINKS_SFI, []), Regra.CONDOMINIO_TRIBUTOS).resultado == ResultadoRegra.PASSOU
    assert _achado(interpretar_pagina("Imóvel residencial.", LINKS_SFI, []), Regra.CONDOMINIO_TRIBUTOS).resultado == ResultadoRegra.NAO_VERIFICADO

def test_links():
    leitura = interpretar_pagina(PAGINA_SEM_ONUS, LINKS_SFI, ["https://venda-imoveis.caixa.gov.br/fotos/F100000000000121.jpg"])
    assert leitura.codigo_edital == "EL00000000CPAEX"
    assert leitura.tem_link_matricula and leitura.site_leiloeiro == "https://leiloeiro-exemplo.com.br/lote/1"
    assert leitura.fotos == ("https://venda-imoveis.caixa.gov.br/fotos/F100000000000121.jpg",)

def test_sem_link_da_matricula():
    sem = [l for l in LINKS_SFI if "/matricula/" not in l.href]
    assert _achado(interpretar_pagina(PAGINA_SEM_ONUS, sem, []), Regra.MATRICULA_INDISPONIVEL).resultado == ResultadoRegra.ACHOU
```

- [ ] **Step 3: Rodar e ver falhar** — `uv run python -m pytest tests/core/test_pagina.py -v` → FAIL
- [ ] **Step 4: Implementar `interpretar_pagina` e o comando `visitas`**
- [ ] **Step 5: Teste opcional fora do CI**: `tests/core/test_pagina_real.py`, marcado com `@pytest.mark.skipif` quando não houver visitas no banco de uso. Ele roda o parser sobre todas as visitas reais e falha se alguma regra der `nao_verificado` em mais da metade delas. Isso aponta frases que o parser ainda não entende. (Ele lê o banco de uso, mas só lê.)
- [ ] **Step 6: Rodar e ver passar; commit**

```bash
git add backend/src/radar backend/tests
git commit -m "feat(core): detail page parser for stage 2 rules, written from captured pages"
```

---

### Task 5: Etapa 2, estados e reprocessamento

**Files:**
- Create: `backend/migrations/versions/0004_leitura_visitas.py`
- Modify: `backend/src/radar/core/estado.py`, `backend/src/radar/adapters/banco/{modelos.py, repositorio.py}`, `backend/src/radar/servicos/{verificacao.py, avaliacao.py}`, `backend/src/radar/api/{app.py, esquemas.py}`, `backend/src/radar/cli/main.py`, `backend/src/radar/core/textos.py`, `backend/src/radar/mcp/servidor.py`
- Test: `backend/tests/core/test_estado.py`, `backend/tests/servicos/test_verificacao.py`, `backend/tests/api/test_app.py`, `backend/tests/cli/test_visitas.py`, `backend/tests/adapters/banco/test_migracao.py`, `backend/tests/mcp/test_servidor.py`

**Interfaces:**
- Consumes: `interpretar_pagina` (Tarefa 4), `aplicar_etapa1`, `combinar` (plano 3)
- Produces:
  - `visitas` ganha `achados` JSON (lista de `{regra, resultado, fonte, nota}`), `codigo_edital` String(40) nula, `tem_link_matricula` Boolean nula, `site_leiloeiro` Text nula, `fotos` JSON nula, `reprocessada_em` timestamptz nula
  - `@dataclass(frozen=True) class Verificacao`: `visitada_em: datetime`, `status: StatusVisita`, `achados: tuple[Achado, ...]`
  - `decidir_estado(etapa1: ResultadoEtapa1, saiu_da_lista: bool, verificacao: Verificacao | None, regras: ConfiguracaoRegras) -> EstadoImovel`:
    saiu → `SAIU_DA_LISTA`; não passou → `FORA_DO_FUNIL`; sem verificação → `CABE_NO_CAIXA`; status diferente de `ok` → `NAO_VERIFICADO`; regra ligada com `achou` (nos achados da etapa 1 e da visita, combinados) → `RED_FLAG`; regra ligada com `nao_verificado` → `NAO_VERIFICADO`; senão `VERIFICADO`. `estado_etapa1` do plano 3 fica como está e `decidir_estado` delega a ele nos três primeiros casos (saiu, não passou, sem verificação), para existir uma só fonte desse trecho.
  - `registrar_visita(fabrica, visita, agora) -> RespostaVisita` — grava a visita com a leitura (status `ok`); visita `ok` cuja página não parece a de detalhe (R18) é gravada como `erro`, com o texto bruto e o erro `"a página lida não parece a de detalhe do imóvel"`, e por isso volta para a fila e não apaga a última leitura `ok`; a resposta traz os achados dela (todos `nao_verificado`, com essa nota). Devolve `RespostaVisita(id: int, estado: EstadoImovel, achados: tuple[Achado, ...])`; a rota `POST /visitas` passa a devolver `{"id", "estado", "achados"}`
  - `reprocessar_visitas(fabrica, agora) -> int` — reaplica `interpretar_pagina` em todas as visitas `ok` e devolve quantas mudaram
  - `ultimas_verificacoes(sessao) -> dict[str, Verificacao]` — por imóvel, a última visita `ok`; sem nenhuma `ok`, a última de qualquer status (a mesma regra da fila: só a visita `ok` tira o imóvel dela)
  - O MCP (`imoveis_que_cabem`) passa a usar `avaliar_com_estado`: o `estado` de cada item deixa de ser fixo e vira o estado real, em rótulo legível, com `verificacao_antiga` e os `achados_da_visita` que não passaram ou que trazem nota. O MCP continua só de leitura: não importa `cli`, `gravar_*` nem `registrar_*` e não reprocessa. `nao_verificado` e o aviso seguem no topo da resposta, com o texto atualizado (ocupação nunca; o resto só nos imóveis visitados).
  - O texto `NAO_VERIFICADO` (`core/textos.py`) muda: ocupação ainda não é verificada; gravame, condomínio/tributos, fração ideal e link da matrícula só são checados nos imóveis visitados. `configuracao` marca essas regras com "(só nos imóveis visitados)" e só `ocupado` com "(ainda não avaliada)".
  - `@dataclass(frozen=True) class ImovelAvaliado`: `resultado: ResultadoEtapa1`, `estado: EstadoImovel`, `verificacao: Verificacao | None`, `verificacao_antiga: bool`; a propriedade `achados_da_visita` devolve os achados da verificação (ou `()`); `dados_mudaram: bool` diz que o CSV mudou depois da última leitura `ok` (o imóvel voltou para a fila, mas o estado ainda é o da página velha): a tabela do `funil` mostra "(dados mudaram)" ao lado do estado e o MCP traz o campo `dados_mudaram`
  - `alertas(resultado, ligadas, visita: Iterable[Achado] = ())` (`core/funil.py`) passa a olhar os achados da etapa 1 e os da visita, combinados: o achado da página numa regra desligada (ex.: gravame no Agressivo, condomínio no Equilibrado) aparece como alerta em vermelho na tabela do `funil` e no campo `alertas` do MCP (spec 8.3)
  - `avaliar_com_estado(sessao, configuracao: Configuracao, agora: datetime) -> list[ImovelAvaliado]` — inclui quem saiu da lista (com estado `SAIU_DA_LISTA`)
  - Rótulos: `ROTULO_ESTADO` (MCP) chama o estado de "verificado pelo radar"; a tabela do `funil` usa rótulos curtos ("a verificar", "verificado*" com legenda, "red flag", "não verificado", "(antiga)") e cabe em 120 colunas sem reticências. O texto `FICA_COM_VOCE` (ocupação, matrícula atualizada do cartório, valor de mercado) sai no rodapé do `funil` e no campo `fica_com_voce` do MCP.
  - Comando `visitas reprocessar` → `"12 visitas reprocessadas, 3 mudaram de resultado."`; `funil` ganha a coluna "Estado" e o rótulo "verificação antiga"

- [ ] **Step 1: Escrever os testes que falham**

```python
# test_estado.py
@pytest.mark.parametrize(("achados", "esperado"), [
    ((), EstadoImovel.VERIFICADO),
    ((Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.PAGINA),), EstadoImovel.RED_FLAG),
    ((Achado(Regra.CONDOMINIO_TRIBUTOS, ResultadoRegra.NAO_VERIFICADO, Fonte.PAGINA),), EstadoImovel.NAO_VERIFICADO),
    ((Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.PAGINA),
      Achado(Regra.CONDOMINIO_TRIBUTOS, ResultadoRegra.NAO_VERIFICADO, Fonte.PAGINA)), EstadoImovel.RED_FLAG),
])
def test_mais_grave_vence(achados, esperado):
    passou = aplicar_etapa1([imovel()], preferencias(), custos(), regras())[0]
    v = Verificacao(T1, StatusVisita.OK, achados)
    assert decidir_estado(passou, False, v, regras()) == esperado

def test_regra_desligada_nao_tira():
    passou = aplicar_etapa1([imovel()], preferencias(), custos(), regras(ligadas=frozenset()))[0]
    v = Verificacao(T1, StatusVisita.OK, (Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.PAGINA),))
    assert decidir_estado(passou, False, v, regras(ligadas=frozenset())) == EstadoImovel.VERIFICADO

def test_desafio_vira_nao_verificado():
    passou = aplicar_etapa1([imovel()], preferencias(), custos(), regras())[0]
    assert decidir_estado(passou, False, Verificacao(T1, StatusVisita.DESAFIO, ()), regras()) == EstadoImovel.NAO_VERIFICADO

# test_verificacao.py
def test_visita_com_gravame_vira_red_flag(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = registrar_visita(fabrica, visita(texto=PAGINA_GRAVAME_COMPRADOR, links=LINKS_SFI), AGORA)
    assert r.estado == EstadoImovel.RED_FLAG

def test_reprocessar_usa_o_parser_atual(fabrica, tmp_path, monkeypatch):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(texto=PAGINA_SEM_ONUS, links=LINKS_SFI), AGORA)
    monkeypatch.setattr("radar.servicos.verificacao.interpretar_pagina", lambda *a: LEITURA_COM_GRAVAME)
    assert reprocessar_visitas(fabrica, AGORA + HORA) == 1
    with fabrica() as s:
        [av] = [a for a in avaliar_com_estado(s, ler_configuracao(s), AGORA + HORA) if a.resultado.passou]
    assert av.estado == EstadoImovel.RED_FLAG
```

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/core/test_estado.py tests/servicos/test_verificacao.py -v` → FAIL
- [ ] **Step 3: Implementar (migração `0004`, revisada)**
- [ ] **Step 4: Rodar tudo e ver passar; reprocessar as visitas reais; commit**

Run: `uv run python -m pytest -v` → PASS; `uv run python -m alembic upgrade head`; `uv run python -m radar visitas reprocessar`; `uv run python -m radar funil` → a coluna "Estado" mostra verificado, red flag ou não verificado para quem foi visitado.
```bash
git add backend/migrations backend/src/radar backend/tests
git commit -m "feat: stage 2 rules, property states with most-severe-wins and visit reprocessing"
```

---

### Task 6: API no Docker Compose e documentação

**Files:**
- Create: `backend/Dockerfile`, `backend/.dockerignore`
- Modify: `compose.yaml`, `backend/README.md`, `AGENTS.md`, `extension/README.md` (novo)

- [ ] **Step 1: Escrever o Dockerfile**

Base `python:3.14-slim` com `uv` copiado de `ghcr.io/astral-sh/uv`; `uv sync --locked --no-dev`; `CMD ["uv", "run", "--no-dev", "python", "-m", "radar", "api", "--host", "0.0.0.0"]`. O comando `api` ganha a opção `--host` (padrão `127.0.0.1`); com `0.0.0.0`, só dentro do container. No `compose.yaml`, o serviço `api` fica em `profiles: ["api"]`, com `env_file: .env`, `RADAR_DATABASE_URL` montada no `environment:` com `${RADAR_DB_SENHA}` e apontando para o host `banco` (vence o valor do `.env`), `RADAR_API_PORTA: "8765"` também fixado no `environment:` (o container escuta na porta publicada, qualquer que seja a do `.env`), `ports: ["127.0.0.1:8765:8765"]`, `./dados` montado em `/dados` (o `compose.yaml` fica na raiz) e `depends_on: banco` com `condition: service_healthy`. Como a URL do banco do container é montada com `RADAR_DB_SENHA`, o `.env.example` avisa que a senha só pode ter letras, números, `-` e `_`.

- [ ] **Step 2: Verificar**

Run (na raiz): `docker compose --profile api up -d --build`, depois `curl http://127.0.0.1:8765/saude`
Expected: `{"ok":true}`. Se a porta 8765 já estiver em uso (um `radar api` rodando), pare-o antes. Desligue só a API com `docker compose --profile api stop api` e `docker compose --profile api rm -f api`: `down` também derrubaria o banco.

- [ ] **Step 3: Documentar**

`extension/README.md`: instalar o Node, `npm ci`, `npm run build`, carregar `dist/` no Chrome, colar o token, o que a extensão faz e o que ela nunca faz (spec, seção 9). `backend/README.md`: `token`, `api`, `visitas`. `AGENTS.md`: tire a extensão do TODO, ponha os comandos de `extension/` (`npm test`, `npm run typecheck`, `npm run lint`, `npm run build`) e, em "Armadilhas", registre que abas num grupo recolhido não carregam.

- [ ] **Step 4: Verificação final e commit**

Run: backend (`pytest`, `ruff`, `mypy`) e extensão (`npm test`, `npm run typecheck`, `npm run lint`) → tudo passa.
```bash
git add backend/Dockerfile backend/.dockerignore compose.yaml backend/README.md AGENTS.md extension/README.md backend/src/radar/cli
git commit -m "build: API container behind an optional compose profile; extension and API docs"
```

---

## Fora deste plano

- Download e leitura do edital a partir do `codigo_edital`; matrícula: plano 6.
- Página do Radar dentro da extensão, botão "verificar de novo" e anotações: plano 7 (a coluna `reverificar_em` já existe).
- Tailwind e shadcn/ui: entram no plano 7, junto com a tela.
