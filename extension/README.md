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
