# Extensão do Radar de Leilões (Chrome)

Ao clicar em ▶ no popup, a extensão pede a fila ao servidor local, abre a página de detalhe de cada imóvel numa aba de fundo (uma por vez), lê o texto visível e envia ao servidor. Quem interpreta o texto e decide o estado do imóvel é o servidor; a extensão não decide nada.

## Instalar

1. Instale o Node.js (versão LTS).
2. Em `extension/`: `npm ci` e `npm run build`. Isso gera a pasta `dist/`.
3. No Chrome, abra `chrome://extensions`, ligue o "Modo do desenvolvedor", clique em "Carregar sem compactação" e escolha `extension/dist/`.
4. Gere um token com `uv run python -m radar token` (em `backend/`), ponha em `RADAR_API_TOKEN` no `.env` e cole o mesmo valor nas opções da extensão.
5. Suba a API (`uv run python -m radar api`, ou `docker compose --profile api up -d --build` na raiz) e clique em ▶ no popup.

Depois de mudar o código, rode `npm run build` de novo e use "Recarregar" em `chrome://extensions`.

## Desenvolver

`npm test`, `npm run typecheck` e `npm run lint` devem passar sem erro nem aviso antes de qualquer commit.

`npm run test:e2e` compila e abre a extensão num navegador de verdade (Playwright), para conferir que o popup, a página do Radar e as opções abrem sem erro. Usa o Edge, que já vem no Windows: o Chrome de marca não carrega extensão por linha de comando. Para outro navegador, defina `RADAR_E2E_NAVEGADOR` (por exemplo `chromium`, depois de `npx playwright install chromium`). O teste não visita a Caixa, que manda navegador automático para uma página anti-robô, nem fala com o `radar api`.

## A página do Radar

A janelinha (popup) mostra, quando o servidor responde e há ao menos uma oportunidade nova, um bloco verde com o número delas (o mesmo número do ícone, de `GET /inicio/contagem`); sem servidor ou sem configuração o bloco some, sem mensagem de erro. Os botões "abrir o Radar" e "▶ verificar fila" funcionam sempre. O botão "abrir o Radar" abre `radar.html` numa aba. Ela só funciona com a API no ar (`uv run python -m radar api`, em `backend/`) e com o token igual ao `RADAR_API_TOKEN` nas opções da extensão. A página mostra o que a API devolve e não calcula regra de negócio. O rodapé de todas as telas repete: estudo e triagem, não assessoria jurídica nem financeira.

As telas são endereçadas por hash, então dá para guardar o link: `#/` (lista), `#/imovel/<número>` (detalhe) e `#/configuracoes`.

- **Lista (`#/`)**: no topo, os 3 melhores (pela sobra) e as novidades desde a abertura anterior (a API decide quem é novo; sem novidade, "Nada novo desde [data].") e o ícone da extensão mostra quantas oportunidades novas há (atualiza a cada 30 minutos; o "!" de um desafio vence o número). Abaixo, os imóveis em abas por estado (todos, verificado pelo radar, cabe no caixa, não verificado, red flag, fora do funil, saiu da lista), com a chave "só acompanhados". Cada linha mostra preço, caixa necessário, sobra, desconto, estado e o motivo: em vermelho, as red flags (regra ligada que achou problema, na etapa 1, na visita ou numa anotação sua; a fonte aparece ao parar o mouse em cima), depois o que não passou na etapa 1 e os alertas (regra desligada que achou problema). Clicar abre o detalhe.
- **Detalhe (`#/imovel/<número>`)**: no topo, a faixa de red flag (só quando há), o cabeçalho (endereço, selos, preço) e 4 respostas de cara: Localização, Vale mesmo?, Entrada e Financiamento (neutras; vermelho só para risco; sem nota ou sem valor de mercado, o cartão diz que não tem). Abaixo, abas que guardam todo o resto, sem sumir nada: por que interessa, preço e desconto (o da Caixa e, se você anotou o valor de mercado, o desconto real ao lado), o caixa decomposto com a origem de cada parcela, as red flags em vermelho com a fonte, as regras conferidas (a que deu red flag fica marcada), "o que continua com você", dados do edital (datas do leilão, leiloeiro, site, link do PDF do edital), link da página e da matrícula, histórico de preço, fotos e anotações. Dá para:
  - "acompanhar" ou "deixar de acompanhar" o imóvel (um imóvel que saiu da lista abre com o estado "saiu da lista", com histórico e anotações);
  - anotar o valor de mercado do jeito brasileiro (`250.000` ou `250.000,00`), ou apagá-lo;
  - anotar com data e marcar "está ocupado" ou "está desocupado": a anotação mais recente que marcou algo vale para a regra de ocupação e aparece ao lado do dado da fonte, nunca no lugar dele;
  - "verificar de novo": registra o pedido, e a extensão visita o imóvel na próxima rodada (o botão só aparece para imóvel que a fila visita: ativo e que passa na etapa 1);
  - "abrir a matrícula guardada": o PDF vem pela API, com o token, e abre em outra aba.
- **Configurações (`#/configuracoes`)**: preferências (caixa, faixa de preço, desconto mínimo, estados e, em cada um, as cidades da lista do IBGE (sem nenhuma escolhida, vale o estado todo), financiamento), custos (ITBI padrão e por cidade, registro, comissão, manutenção), perfil (conservador, equilibrado, agressivo) e regras ligadas ou desligadas. O contador "N de M imóveis passam" simula a configuração da tela uns 300 ms depois da última mudança e nunca grava; só o botão "Salvar" grava. Erro de campo aparece ao lado do campo. Valores em reais vão do jeito brasileiro (`30.000` ou `30.000,00`) e o valor lido aparece embaixo ("R$ 30.000,00"); percentuais e área usam ponto (`2.5`). Aplicar um perfil grava na hora e troca regras, folga e área.
- **Tela de erro**: se a API estiver fora do ar, o token estiver errado ou faltar configuração, a página diz o que deu errado e o que fazer (subir a API, conferir o token nas opções, rodar `uv run python -m radar configurar`), em vez de ficar em branco. Um imóvel que o radar não conhece (link velho) mostra "Imóvel não encontrado" com link de volta para a lista.

Vermelho só para risco (red flag, alertas, "cabe só pela folga"); a única exceção são os erros de validação dos formulários.

## Ícone

O mapa dos imóveis (Imóveis, alternância "Mapa") usa Leaflet e o mapa do OpenStreetMap, que a página pede à internet (só os pedaços do mapa; nenhum dado de imóvel sai do computador). O `npm run test:e2e` troca o mapa de fundo por um quadrado liso e a API por uma de mentira; `RADAR_E2E_REDE=1 npm run test:e2e` roda também a sonda que confere que o OpenStreetMap carrega numa página da extensão.

O ícone nasce de `icones/icone.svg` (versionado). `npm run icones` converte o SVG em PNG (16, 32, 48 e 128) em `public/icons/`, com o Playwright que já é dependência. Rode de novo só quando mudar o SVG.

## Link "Abrir o Radar"

O e-mail do radar traz um link `http://radar.localhost/`. Quem abre o Radar é o worker (`src/linkRadar.ts`, com a permissão `webNavigation`): quando uma aba vai para `radar.localhost`, ele troca a aba por `radar.html`. Um redirecionamento de rede direto para a página não serve, porque o Chrome o barra (`ERR_BLOCKED_BY_CLIENT`) quando o clique vem de outro site, como o webmail. A regra `public/regras.json` (`declarativeNetRequest`) só bloqueia o pedido, para ele não chegar a nenhum servidor local, e nenhuma página da extensão fica acessível a sites. O teste `npm run test:e2e` clica no link a partir de um webmail falso, direto e por redirecionamento. O link só funciona no Chrome com a extensão carregada. Se não abrir, deixe `RADAR_LINK_RADAR=` vazio no `.env`: o e-mail passa a dizer para clicar no ícone do Radar no Chrome.

## O que ela faz

- Visita só imóveis que já passaram na etapa 1 do funil, até 10 por clique, com pausa de alguns segundos entre as páginas.
- Abre cada página numa aba sem foco, dentro do grupo aberto "Radar", e fecha a aba depois da leitura. Só abre endereços de `https://venda-imoveis.caixa.gov.br/`.
- Para a rodada no primeiro sinal de anti-robô, sem tentar resolver, e avisa no popup.
- Fala só com o servidor local, em `127.0.0.1`, com o token.

## O que ela nunca faz

- Não faz login, lance, habilitação, proposta, pagamento nem aceite de termos.
- Não esconde que é automação nem troca o User-Agent.
- Não visita a lista inteira nem abre duas páginas ao mesmo tempo.
- Não classifica imóvel: red flag e verificação são regras do servidor.

O que o radar mostra é estudo e triagem, não assessoria jurídica nem financeira.
