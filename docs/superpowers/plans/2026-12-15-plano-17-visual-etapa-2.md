# Visual etapa 2: detalhe, janelinha, ícone e o resto — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O detalhe do imóvel responde de cara localização, vale mesmo?, entrada e financiamento. A janelinha, as Opções, as Configurações e os Lugares evitados ganham o estilo novo, e a extensão ganha ícone.

**Architecture:** O servidor manda no detalhe três campos novos, tirados da fonte e das preferências, mais o endereço. A página só mostra o que recebe. `Detalhe.tsx` vira faixa de red flag, cabeçalho, 4 respostas (componente novo `Respostas.tsx`) e abas com tudo o que já existe. A janelinha lê a contagem que o ícone já usa (`GET /inicio/contagem`). O ícone nasce de um SVG versionado, convertido em PNG por um script que usa o Playwright que já é dependência.

**Tech Stack:** FastAPI, Pydantic, pytest (backend). React 19, Tailwind v4, shadcn/ui (`Tabs`, `Card`, `Button`, `Input`, `Label`, `Badge`, já no projeto), Vitest e Testing Library, Playwright no Edge (extensão).

**Spec:** `docs/superpowers/specs/2026-12-14-visual-design.md`, seções 2, 3, 5, 7 e 9 (Etapa 2). Mockups fora do git, para consulta visual: `C:/Users/User/radar-leiloes/.superpowers/brainstorm/417-1797302867/content/detalhe.html` e `extensao.html`. Nos mockups, os cartões verdes do detalhe e a foto grande **não valem** (spec 7.1).

## Global Constraints

- Base shadcn/ui + Tailwind v4 que já existe; nenhuma biblioteca visual nova (nem pacote npm novo).
- Vermelho (`destructive`) só para risco (red flag, alertas, "cabe só pela folga", localização fraca) e erros de validação. Verde (`marca*`) só para o que o servidor já escolheu como oportunidade (melhores, novidades, selo NOVO e "caiu", e o bloco de oportunidades da janelinha). **Nenhum dos 4 cartões de resposta fica verde.**
- A página não calcula regra de negócio: dinheiro chega como texto e é só formatado. A página não deduz financiamento nem "passou" de textos nem de `motivos`; usa `aceita_financiamento`, `financiamento_preferido` e `passou_na_etapa1` da API.
- Toda análise mostra "Estudo e triagem, não assessoria jurídica nem financeira." (rodapé do Radar e da janelinha, texto exato).
- Nunca inventar dado: sem nota, sem valor de mercado ou sem foto, a tela diz que não tem e não preenche.
- Nada do que o detalhe mostra hoje pode sumir; só muda de lugar.
- TDD no backend e no frontend. Código, textos e nomes em português; commits em inglês, sem Co-Authored-By.
- Este PC bloqueia `.exe` sem assinatura: backend sempre com `uv run python -m ...`. Testes de banco rodam um de cada vez (o TRUNCATE é compartilhado).

## Review Focus

1. Imóvel sem nota de localização (`localizacao.nota` nulo): o cartão Localização mostra só o `texto_precisao`, nunca "0" ou "nota 0".
2. Servidor fora do ar ou extensão sem configuração ao abrir a janelinha: o bloco verde some sem mensagem de erro, e "abrir o Radar" e "▶ verificar fila" continuam funcionando.
3. Imóvel com alerta e sem red flag: os alertas aparecem em vermelho, sem a faixa de red flag.
4. Financiamento: com `financiar` desligado, não aparece "você financia". Quando "não aceita" vem sem a regra nos `red_flags` nem nos `alertas` (regra desligada), o cartão fica neutro.
5. "anotar o valor de mercado", clicado com outra aba aberta, abre a aba Preço e caixa e põe o foco no campo do valor.

---

### Task 1: Campos novos do detalhe na API

**Files:**
- Modify: `backend/src/radar/api/esquemas.py` (`DetalheImovelSaida`)
- Modify: `backend/src/radar/api/montagem.py` (`montar_detalhe`)
- Modify: `backend/src/radar/api/app.py` (`detalhe_atualizado` passa as preferências)
- Modify: `extension/src/radar/api.ts` (`DetalheImovel`), `extension/tests/radar/dados.ts` (detalhe de exemplo)
- Test: `backend/tests/api/test_imoveis.py`, `backend/tests/api/test_montagem*.py` se existir teste de `montar_detalhe` (senão só a API)

**Interfaces:**
- Produces (API, `GET /imoveis/{numero}` e toda rota que devolve o detalhe):
  - `endereco: str`, de `Imovel.endereco`, como veio do CSV.
  - `aceita_financiamento: bool`, de `Imovel.aceita_financiamento`.
  - `financiamento_preferido: str | None`: com `preferencias.financiar` verdadeiro, `texto_decimal(preferencias.percentual_financiado)` (ex.: `"80.00"`); senão `None`.
  - `passou_na_etapa1: bool`, de `item.resultado.passou`.
- `montar_detalhe(detalhe, regras, matricula_local, confianca_minima=..., novidade=None, *, preferencias: Preferencias)`. O nome do parâmetro novo é obrigatório e vai como keyword; o tipo é o `Preferencias` do `core`.
- TS: em `DetalheImovel` entram `endereco: string`, `aceita_financiamento: boolean`, `financiamento_preferido: string | null` e `passou_na_etapa1: boolean`. O `detalhe` de exemplo em `dados.ts` ganha valores realistas.

- [ ] **Step 1: Write the failing tests** em `test_imoveis.py`:
  - `test_detalhe_traz_financiamento_endereco_e_etapa1`: com `LINHA_OK` e as preferências do fixture, `d["passou_na_etapa1"] is True`, `d["aceita_financiamento"]` igual ao da linha do CSV, `d["financiamento_preferido"]` igual ao `percentual_financiado` gravado em texto com 2 casas, e `d["endereco"]` igual ao endereço da linha.
  - `test_detalhe_sem_financiar_nao_tem_percentual`: grava `financiar = false` na configuração e confere `d["financiamento_preferido"] is None`.
  - `test_detalhe_de_quem_nao_passou_diz_que_nao_passou`: com um imóvel que não passa, `d["passou_na_etapa1"] is False`.
- [ ] **Step 2: Run** `uv run python -m pytest tests/api/test_imoveis.py -q -k "financiamento or nao_passou"` (em `backend/`). Expected: FAIL (KeyError).
- [ ] **Step 3: Implement** os campos e a passagem de `configuracao.preferencias` em `app.py`.
- [ ] **Step 4: Run** os testes do passo 2 (PASS). Depois `uv run python -m pytest -q`, `uv run ruff check .`, `uv run ruff format --check .` e `uv run python -m mypy src tests`.
- [ ] **Step 5: Update the TS types** e `dados.ts`; `npm run typecheck` e `npm test` em `extension/` passam.
- [ ] **Step 6: Commit** `feat: detail carries address, financing and stage 1 result`.

### Task 2: Detalhe com faixa de red flag, cabeçalho e abas

**Files:**
- Modify: `extension/src/radar/telas/Detalhe.tsx`
- Modify: `extension/src/radar/telas/Localizacao.tsx` (sem o título de cartão, porque vira conteúdo de aba)
- Test: `extension/tests/radar/Detalhe.test.tsx`, `extension/tests/radar/Localizacao.test.tsx`

**Interfaces:**
- Consumes: os campos da Task 1. Da etapa 1: `SeloNovidade` (`src/radar/inicio.tsx`), `AvisoLance`, `Preco`, `SeloEstado` e `LinkExterno` (`src/radar/componentes.tsx`). `Tabs`, `TabsList`, `TabsTrigger` e `TabsContent` de `@/components/ui/tabs`.
- Produces: as abas são **controladas** em `Detalhe` (`const [aba, setAba] = useState<AbaDetalhe>("por-que")`). `type AbaDetalhe = "por-que" | "preco" | "localizacao" | "regras" | "leilao" | "historico" | "anotacoes" | "fotos"`, exportado de `Detalhe.tsx`. O campo do valor de mercado mantém `id="valor-mercado"`. Entre o cabeçalho e as abas, um espaço com `data-respostas` recebe as 4 respostas na Task 3; nesta task ele fica vazio.

Ordem, de cima para baixo (spec 7.1):

1. Link "← Imóveis" (`hashDe({ tela: "lista" })`).
2. **Faixa vermelha** (`role="alert"`), só quando `red_flags.length > 0`. Cada red flag mostra o rótulo e a origem, como hoje (`rotuloRegra`, `origemDoAchado`, `avisoDaFonte`). Os alertas ("alerta: …") vêm logo abaixo, em vermelho, e aparecem também sem red flag.
3. **Cabeçalho:**
   - Selos: `SeloNovidade`; "✓ bate com o que você pediu" (verde suave, só quando `passou_na_etapa1`); `SeloEstado`; "verificação antiga" e "os dados mudaram", como hoje.
   - Título "Cidade – UF". Linha com o bairro e o endereço. Linha com a modalidade e o número.
   - Preço grande (`text-3xl font-extrabold tabular-nums`) com o rótulo da API e o `AvisoLance`.
   - Botões: acompanhar ou deixar de acompanhar; "página da Caixa ↗" (`d.link`); "Google Maps ↗" (`d.localizacao.google_maps`); "verificar de novo" (só com `pode_verificar`); `BotaoEmail`.
   - O aviso das escritas (`aviso`) fica logo abaixo.
4. Espaço das respostas (Task 3).
5. **Abas**, com rótulos exatos:
   - "Por que": por que interessa, por que não passou, o que continua com você e informativos.
   - "Preço e caixa": preço, desconto e valor de mercado; parcelas do caixa, total e sobra.
   - "Localização": o componente `Localizacao` inteiro, com os "nunca mais".
   - "Regras".
   - "Leilão e documentos".
   - "Histórico de preço".
   - "Anotações".
   - "Fotos": a aba só existe com pelo menos uma foto segura. As fotos têm o texto alternativo "foto N do imóvel em Cidade – UF".
   
   A aba inicial é "Por que". O toast continua igual.

- [ ] **Step 1: Write the failing tests** em `Detalhe.test.tsx`:
  - `mostra a faixa de red flag com a origem e os alertas abaixo`: um `role="alert"` contém "red flag: não aceita financiamento" e a origem.
  - `alerta sem red flag aparece em vermelho sem a faixa`: sem `role="alert"` de red flag, e o texto "alerta: …" com a classe `text-destructive` (Review Focus 3).
  - `cabeçalho mostra cidade, endereço, preço grande e os links`: heading "Porto Alegre – RS"; o endereço; o link "página da Caixa ↗" com o `href` de `d.link`; o link "Google Maps ↗" com o `href` de `google_maps`.
  - `selo bate com o que você pediu só quando passou na etapa 1`: o selo aparece com `true` e some com `false`.
  - `abas guardam tudo o que o detalhe mostrava`: clica em cada aba e confere um texto de cada seção de hoje (histórico, edital, anotação, regra, parcela do caixa, nunca mais).
  - `aba Fotos só existe com foto`.
  
  Os testes que já existem são ajustados para clicar na aba certa (`userEvent.click(screen.getByRole("tab", { name: "Histórico de preço" }))`), sem perder nenhuma conferência.
- [ ] **Step 2: Run** `npx vitest run tests/radar/Detalhe.test.tsx` (FAIL).
- [ ] **Step 3: Implement** a reorganização. Use `Tabs` com `value` e `onValueChange`.
- [ ] **Step 4: Run** `npm test`, `npm run typecheck` e `npm run lint` (PASS).
- [ ] **Step 5: Commit** `feat: detail with red flag strip, header and tabs`.

### Task 3: As 4 respostas do detalhe

**Files:**
- Create: `extension/src/radar/telas/Respostas.tsx`
- Modify: `extension/src/radar/telas/Detalhe.tsx` (põe `<Respostas>` no espaço da Task 2)
- Test: `extension/tests/radar/Respostas.test.tsx`, `extension/tests/radar/Detalhe.test.tsx`

**Interfaces:**
- Consumes: `DetalheImovel` (Task 1) e `AbaDetalhe` (Task 2). `formatarPontos`, `formatarPercentual`, `formatarReais` e `rotuloDesconto` (`formato.ts`). `Sobra` (`componentes.tsx`).
- Produces: `export function Respostas({ d, aoAnotarValor }: { d: DetalheImovel; aoAnotarValor: () => void })`. No `Detalhe`, `aoAnotarValor` faz `setAba("preco")` e depois põe o foco em `#valor-mercado`.

Quatro cartões neutros, lado a lado (`grid sm:grid-cols-2 lg:grid-cols-4`), nesta ordem, cada um com `role="region"` e `aria-label` igual ao título:

1. **"Localização"**
   - Com nota: a nota grande (`formatarPontos`). Ela fica vermelha, seguida de "localização fraca", quando `localizacao.fraca`. Aparece "provisória" quando `localizacao.aviso_calibracao !== null`.
   - Embaixo, sempre, o `texto_precisao`.
   - Sem nota: só o `texto_precisao`.
2. **"Vale mesmo?"**
   - Com `desconto_real`: "desconto real X%" grande; embaixo, "sobre o valor de mercado que você anotou (R$ X)"; depois, pequeno, `rotuloDesconto(d.desconto, null)`.
   - Sem `desconto_real`: "X%" grande, "sobre a avaliação do banco" e um botão com cara de link, "anotar o valor de mercado", que chama `aoAnotarValor`.
3. **"Entrada"**
   - `formatarReais(caixa_necessario)` grande.
   - Embaixo, "sobra no seu caixa" com o componente `Sobra`, que já põe "cabe só pela folga" em vermelho.
4. **"Financiamento"**
   - "aceita" ou "não aceita" grande, de `aceita_financiamento`.
   - Com `financiamento_preferido`: "você financia N%", com `formatarPercentual`.
   - O cartão fica vermelho (`border-destructive`, texto `text-destructive`) só quando `"nao_aceita_financiamento"` aparece em `d.red_flags[].regra` ou em `d.alertas`.

- [ ] **Step 1: Write the failing tests** em `Respostas.test.tsx`:
  - `as 4 respostas aparecem nesta ordem`: os `getAllByRole("region")` têm os nomes Localização, Vale mesmo?, Entrada e Financiamento.
  - `nenhum cartão é verde`: nenhum elemento dentro das respostas tem classe com `marca`.
  - `sem nota mostra só o texto da precisão`: sem "0" nem "nota" (Review Focus 1).
  - `localização fraca em vermelho e provisória`.
  - `com valor de mercado mostra o desconto real e o valor anotado`.
  - `sem valor de mercado oferece anotar e chama aoAnotarValor`.
  - `cabe só pela folga aparece em vermelho na Entrada`.
  - `financiamento vermelho só com a regra nos red flags ou alertas`: com a regra, `text-destructive`; com `aceita_financiamento: false` e sem a regra, neutro (Review Focus 4).
  - `sem financiar não mostra você financia` (Review Focus 4).
  
  Em `Detalhe.test.tsx`: `anotar o valor de mercado abre a aba Preço e caixa com o foco no campo`. Começa na aba "Regras", clica no link e confere `document.activeElement.id === "valor-mercado"` (Review Focus 5).
- [ ] **Step 2: Run** `npx vitest run tests/radar/Respostas.test.tsx tests/radar/Detalhe.test.tsx` (FAIL).
- [ ] **Step 3: Implement** `Respostas` e a ligação no `Detalhe`. O foco vai depois que a aba aparece: `requestAnimationFrame` ou um efeito que olha a aba.
- [ ] **Step 4: Run** `npm test`, `npm run typecheck` e `npm run lint` (PASS).
- [ ] **Step 5: Commit** `feat: four answer cards on the detail`.

### Task 4: Janelinha nova

**Files:**
- Modify: `extension/src/popup/Popup.tsx`, `extension/src/popup/main.tsx` (importa `../radar/index.css`)
- Test: `extension/tests/Popup.test.tsx`

**Interfaces:**
- Consumes:
  - `lerConfiguracao()` (`src/config.ts`) e `criarApiRadar(url, token).contarOportunidades(): Promise<Contagem>` (`src/api.ts`). `Contagem = { oportunidades_novas: number; melhor: { cidade, uf, sobra } | null }`.
  - `formatarCidade` e `formatarReaisCurto` (`src/radar/formato.ts`).
  - `textoProgresso` (`src/popup/textos.ts`).
  - Os componentes `Button` e `Card`.
- Produces: `Popup` aceita a prop opcional `contar?: () => Promise<Contagem>`, que os testes injetam. O padrão lê a configuração e chama a API.

Layout (`w-80 p-4`), de cima para baixo:

1. A marca "Radar" com o ponto verde, igual à do Radar e com o mesmo `aria-label`.
2. **O bloco verde** (gradiente `from-marca-forte to-marca`, texto branco).
   - Texto "N oportunidades novas", ou "1 oportunidade nova".
   - Com `melhor`: "a melhor: Cidade – UF, sobra R$ X" (`formatarReaisCurto`).
   - O bloco some quando o número é 0 ou quando a contagem falha (sem configuração, servidor fora, erro).
3. O botão principal "abrir o Radar".
4. O botão "▶ verificar fila" (`variant="outline"`), desligado durante a rodada.
5. Durante a rodada: uma barra de progresso (`role="progressbar"` com `aria-valuenow={feitos}` e `aria-valuemax={total}`) e o `textoProgresso`.
6. A mensagem do fim da rodada, como hoje.
7. O rodapé com "Estudo e triagem, não assessoria jurídica nem financeira." e o link "Opções".

- [ ] **Step 1: Write the failing tests** em `Popup.test.tsx`:
  - `mostra as oportunidades novas e a melhor`: com `contar` devolvendo `{ oportunidades_novas: 3, melhor: { cidade: "PORTO ALEGRE", uf: "RS", sobra: "38450.00" } }`, aparecem "3 oportunidades novas" e "a melhor: Porto Alegre – RS, sobra R$ 38 mil" (confira o formato de `formatarCidade`).
  - `uma oportunidade no singular`.
  - `sem oportunidade o bloco some`.
  - `contagem que falha esconde o bloco e os botões continuam`: `contar` rejeita; não aparece texto de erro, e "abrir o Radar" e "▶ verificar fila" estão habilitados (Review Focus 2).
  - `barra de progresso durante a rodada`.
  - `rodapé com o aviso de triagem e o link Opções`.
  
  Os testes que já existem continuam passando.
- [ ] **Step 2: Run** `npx vitest run tests/Popup.test.tsx` (FAIL).
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `npm test`, `npm run typecheck`, `npm run lint` e `npm run test:e2e`. O e2e procura "Radar de Leilões" como texto ou rótulo; ajuste o e2e só se ele quebrar, mantendo a conferência.
- [ ] **Step 5: Commit** `feat: popup with opportunity block and shadcn style`.

### Task 5: Opções, Configurações e Lugares evitados no estilo novo

**Files:**
- Modify: `extension/src/opcoes/Opcoes.tsx`, `extension/src/opcoes/main.tsx` (importa `../radar/index.css`)
- Modify: `extension/src/radar/telas/Configuracoes.tsx`, `extension/src/radar/telas/LugaresEvitados.tsx`, `extension/src/radar/telas/EscolhaDeCidades.tsx` (só o visual)
- Test: `extension/tests/Opcoes.test.tsx` (novo), `extension/tests/radar/Configuracoes.test.tsx` (continua passando)

**Interfaces:**
- Opções: os mesmos campos (URL do servidor e Token) e os mesmos botões (Salvar e Testar conexão), agora com `Label`, `Input` e `Button`, e a marca no topo. O campo do token continua `type="password"`.
- Configurações e Lugares evitados:
  - Os mesmos campos, textos e comportamento.
  - Títulos de seção com o mesmo estilo dos títulos da tela inicial (`text-xs font-extrabold tracking-wider uppercase`).
  - Cada grupo num `Secao`, com espaçamento consistente (`space-y-6`, largura máxima legível).

- [ ] **Step 1: Write the failing test** `Opcoes.test.tsx`:
  - `opções usam rótulos e salvam url e token`: preenche os campos pelos rótulos "URL do servidor" e "Token", clica "Salvar", confere `chrome.storage.local.set` com `{ url, token }` e o texto "Salvo.".
  - `token fica escondido`: o campo tem `type="password"`.
  
  Use o dublê de `chrome` que os outros testes já usam.
- [ ] **Step 2: Run** `npx vitest run tests/Opcoes.test.tsx`. Ele falha se o rótulo não estiver ligado ao campo; se já passar, registre isso no relatório e siga.
- [ ] **Step 3: Implement** as três telas.
- [ ] **Step 4: Run** `npm test`, `npm run typecheck`, `npm run lint` e `npm run test:e2e` (PASS; o e2e abre `opcoes.html`).
- [ ] **Step 5: Commit** `feat: options, settings and avoided places in the new style`.

### Task 6: Ícone da extensão

**Files:**
- Create: `extension/icones/icone.svg` (fonte versionada)
- Create: `extension/scripts/gerar-icones.mjs`
- Create: `extension/public/icons/icone-16.png`, `icone-32.png`, `icone-48.png` e `icone-128.png` (gerados e versionados)
- Modify: `extension/public/manifest.json`, `extension/package.json` (script `icones`)
- Test: `extension/tests/manifesto.test.ts`

**Interfaces:**
- O desenho é uma casinha com um ponto de radar, branca sobre um quadrado verde `#059669` de cantos arredondados (spec 7.4; o desenho do `extensao.html`). O SVG tem `viewBox="0 0 128 128"` e continua legível em 16 px (traço grosso, sem detalhe fino).
- `npm run icones` roda `node scripts/gerar-icones.mjs`. O script abre o Edge headless pelo `playwright` que já é dependência (`channel: "msedge"`, como o e2e), carrega o SVG numa página, tira screenshot de cada tamanho com fundo transparente (`omitBackground: true`) e grava em `public/icons/`. Nada de `.exe` novo.
- No manifesto: `"icons": { "16": "icons/icone-16.png", "32": ..., "48": ..., "128": ... }` e `action.default_icon` com 16 e 32.

- [ ] **Step 1: Write the failing test** em `manifesto.test.ts`: `manifesto aponta os ícones e os arquivos existem`. Confere as 4 chaves de `icons` e as 2 de `action.default_icon`, e confere que cada arquivo existe em `public/` e começa com a assinatura PNG (`89 50 4E 47`).
- [ ] **Step 2: Run** `npx vitest run tests/manifesto.test.ts` (FAIL).
- [ ] **Step 3: Draw** o SVG, escreva o script e rode `npm run icones`. Abra o PNG de 128 e o de 16 (o Read mostra imagem) e confira que o desenho aparece.
- [ ] **Step 4: Run** `npm test`, `npm run build` (o `dist/` leva `icons/`) e `npm run test:e2e` (PASS).
- [ ] **Step 5: Commit** `feat: extension icon`.

### Task 7: Pendências pequenas da etapa 1, docs e verificação final

**Files:**
- Modify: `extension/src/radar/formato.ts` (sobra negativa curta)
- Modify: `extension/src/radar/inicio.tsx` (motivo do red flag visível no cartão)
- Modify: `extension/src/contagem.ts` (o comentário do `#d90000`)
- Modify: `extension/src/worker.ts` (contar no fim da rodada, também com erro)
- Modify: `AGENTS.md`, `extension/README.md`
- Test: `extension/tests/radar/formato.test.ts`, `extension/tests/radar/Inicio.test.tsx`, `extension/tests/worker.test.ts`

**Interfaces / decisões:**
- `formatarReaisCurto` nunca diminui uma falta: um valor negativo é cortado para longe do zero. `-1999` vira "-R$ 2 mil"; `-1500` vira "-R$ 1,5 mil".
- `CartaoNovidade` com red flag mostra o motivo em texto pequeno, abaixo do selo: `rotuloRegra` de cada red flag, separado por " · ". Hoje o motivo fica só no `title`.
- O comentário de `COR_DESAFIO` diz que é a cor fixa do "!", não "padrão do Chrome".
- O worker conta de novo (`contar()`) quando a rodada termina, com ou sem erro.
- `AGENTS.md`, na seção da extensão:
  - os campos novos do detalhe (`endereco`, `aceita_financiamento`, `financiamento_preferido`, `passou_na_etapa1`);
  - a janelinha lê `GET /inicio/contagem`;
  - o ícone vem de `extension/icones/icone.svg` e é gerado com `npm run icones`.
- `extension/README.md`: o detalhe com as 4 respostas e as abas, a janelinha, `npm run icones`, e a pontuação de "Nada novo desde [data]".

- [ ] **Step 1: Write the failing tests:**
  - `formato.test.ts`: `formatarReaisCurto("-1999.00") === "-R$ 2 mil"` (com o espaço que o `Intl` gera; compare como os testes de hoje comparam).
  - `Inicio.test.tsx`: `cartão de novidade com red flag mostra o motivo`.
  - `worker.test.ts`: `fim da rodada com erro também conta`.
- [ ] **Step 2: Run** os três arquivos (FAIL).
- [ ] **Step 3: Implement** e atualize as docs.
- [ ] **Step 4: Run tudo.** Backend: `uv run python -m pytest -q`, `ruff check`, `ruff format --check` e `mypy src tests`. Extensão: `npm test`, `npm run typecheck`, `npm run lint`, `npm run test:e2e` e `npm run build`.
- [ ] **Step 5: Commit** `fix: stage 1 leftovers and docs for visual stage 2`.
