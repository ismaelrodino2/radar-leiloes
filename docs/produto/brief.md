---
title: "Radar de Leilões"
template: brief
version: 1.4.0
status: final
created: "2026-12-11"
updated: "2026-12-11"
sources:
  - docs/contexto-projeto.md
---

# Radar de Leilões

## Resumo executivo
O Radar de Leilões é um software que varre todo dia imóveis de leilão e de venda direta e mostra só os que cabem no bolso de quem procura. Ele começa pela lista oficial da Caixa no RS. Hoje, quem compra em leilão gasta horas em dezenas de sites e refaz para cada imóvel a mesma conta: entrada, ITBI, registro, comissão e o risco de dívidas. Os agregadores pagos já calculam esse custo imóvel a imóvel, mas nenhum anuncia usar o cálculo para filtrar a lista.

Esse filtro é o centro do produto. O usuário informa o caixa que tem, as cidades, a faixa de preço e se precisa financiar. Um funil em código, sem IA, descarta o que não cabe. Três perfis de investidor sugerem quais riscos tiram o imóvel da lista, e o usuário liga ou desliga cada regra. Na fase 2, a IA entra só nos poucos imóveis que sobram e lê a matrícula para apontar penhora e gravame. Assim o custo diário de IA fica perto de zero.

A v1 cobre a Caixa no RS, ainda sem IA: coleta, histórico de preço, funil, cálculo do caixa necessário, red flags por regra, painel e e-mail diário. Ela terá cumprido o papel se rodar 30 dias sem intervenção, substituir a busca manual, evitar pelo menos uma compra ruim e servir de portfólio. O produto é estudo e triagem, não assessoria jurídica nem financeira.

## Problema
Quem quer comprar imóvel em leilão precisa abrir dezenas de sites todo dia e ler editais e matrículas para saber duas coisas: se a oportunidade cabe no bolso e se esconde alguma armadilha. Isso toma horas. A conta mais repetitiva é a do caixa necessário: entrada, ITBI, registro, comissão do leiloeiro e o risco de dívidas de condomínio e IPTU. Ela se repete para cada imóvel e decide quase tudo.

A saída óbvia, um agente de IA navegando nos sites, até funciona, mas gasta muitos tokens por dia.

## Solução
Um software que varre imóveis de leilão e venda direta atrás de oportunidades. Ele roda sozinho todo dia, em quatro passos:

| Passo | O que faz | Quem faz |
|---|---|---|
| 1. Coleta | Busca imóveis em fontes públicas de leilão e venda direta | Código |
| 2. Funil | Filtra pelas preferências do usuário e, principalmente, por se o caixa dele cobre o caixa necessário | Código, sem IA |
| 3. Análise | Lê matrícula e edital só dos poucos que sobraram, extrai os dados e aponta red flags | IA barata ou local |
| 4. Aviso | Avisa imóvel novo, queda de preço e red flag | Código |

**Filtros fixos.** Numa tela de preferências, o usuário configura caixa disponível, cidades, faixa de preço, desconto mínimo e se aceita financiar. Os quatro primeiros são filtros que sempre valem.

**Perfil de investidor e regras.** Cada red flag vira uma regra com um switch. Com a regra ligada, o imóvel sai do funil. Com a regra desligada, o imóvel passa, mas o achado continua aparecendo nele como alerta. Três perfis, Conservador, Equilibrado e Agressivo, são sugestões de ponto de partida: escolher um perfil liga um conjunto de regras, e o usuário liga ou desliga cada regra depois. Exemplo: quem costuma ligar para o prédio e confirmar a ocupação pode desligar "imóvel ocupado" e continuar no perfil Equilibrado.

| Regra | Conservador | Equilibrado | Agressivo |
|---|---|---|---|
| Gravame, penhora ou indisponibilidade averbada na matrícula, com regularização por conta do comprador | ligada | ligada | desligada, em vermelho |
| Imóvel ocupado | ligada | ligada | desligada, em vermelho |
| Fração ideal, nua propriedade ou leilão de direitos | ligada | ligada | desligada, em vermelho |
| Matrícula indisponível | ligada | ligada | desligada, em vermelho |
| Condomínio e tributos por conta do comprador, até 10% da avaliação | ligada | desligada | desligada |
| Não aceita financiamento quando o usuário precisa financiar | ligada | desligada | desligada |

Três achados são só informativos, não têm switch e nunca eliminam o imóvel:
- modalidade com disputa (Venda Online) em vez de Venda Direta;
- área muito pequena;
- vaga de garagem: o radar nem sempre sabe se existe, então o aviso é "vaga não informada; confirme se existe e se tem matrícula própria".

A regra do caixa é o centro do produto e também fica fora dos switches: o imóvel cujo caixa necessário, já com a reserva de 10% para dívidas, passa do caixa disponível sai do funil. No perfil Agressivo, o caixa disponível ganha uma folga configurável, por exemplo de 10%, e o que cabe só graças à folga aparece em vermelho.

O usuário recebe um e-mail diário e tem um painel web com os imóveis que passaram no funil, o caixa necessário de cada um, as red flags e o link para a fonte. O produto só coleta, pesquisa e analisa: nunca dá lance, se habilita ou paga. Toda análise avisa que é estudo e triagem, não assessoria jurídica nem financeira.

## O que o torna diferente
**Alternativas que existem hoje:**
- olhar à mão o site da Caixa e os sites de leiloeiros;
- agregadores pagos com alertas, mapa e calculadora de custo, na faixa de R$ 40 a R$ 75 por mês. Exemplos: [Leiloário](https://leiloario.com.br/planos), [Spot Leilões](https://www.spotleiloes.com.br/), [Radar Leilão](https://radarleilao.com.br/), [Núcleo Leilões](https://nucleoleiloes.com.br/planos), [Mapa do Leilão](https://mapadoleilao.com.br/);
- ferramentas que já leem o CSV da Caixa: um [produto na Hotmart](https://hotmart.com/pt-br/marketplace/produtos/radar-de-leiloes-caixa/G104773867S) com score de 0 a 100 e [scrapers no Apify](https://apify.com/leadercorp/caixa-leiloes-scraper);
- assessorias e pareceres jurídicos pagos;
- grupos de Telegram e WhatsApp com dicas;
- um agente de IA navegando nos sites, que funciona mas é caro em tokens.

Pesquisa rápida feita em 11/12/2026, só com as páginas de venda dos produtos: são promessas de marketing, não testadas.

**Posicionamento:**
- **HIP-1 — Cabe no meu caixa (diferencial principal):** pelo menos seis concorrentes calculam o custo total por imóvel, mas nenhum anuncia **filtrar a lista** pelo caixa disponível do usuário. O cálculo já é comum; usar o cálculo como filtro, não.
- **HIP-2 — Red flags da matrícula (diferencial futuro, fase 2):** os concorrentes resumem o edital com IA ou vendem parecer de advogado. Ninguém anuncia ler a página da Caixa e a matrícula para marcar penhora, gravame e indisponibilidade. Na v1 as red flags vêm só da página de detalhe.
- **HIP-3 — Histórico de preço (diferencial secundário):** não é inédito, porque o Leiloário vende histórico de preço nos planos pagos.

O custo de IA perto de zero não é diferencial para o usuário, que não enxerga a arquitetura. É um princípio de engenharia: mantém o produto barato e mostra, no portfólio, IA usada só onde é insubstituível.

## Para quem é
- **Quem usa:** quem procura imóvel de leilão e quer saber rápido o que cabe no próprio bolso. Como tudo é configurável, o produto serve a perfis diferentes de cidade, faixa de preço e caixa.
- **Primeiro usuário:** o próprio autor. Hoje é investidor iniciante no RS, com cerca de R$ 20 mil de caixa, aberto a financiar imóveis de R$ 100 a 200 mil. Esse é um perfil de exemplo, não uma regra do produto.
- **Futuro:** outras pessoas que compram em leilão, se o produto virar SaaS.

## Critérios de sucesso
- **SC-1 — Roda sozinho:** o e-mail diário chega por 30 dias seguidos sem nenhuma intervenção.
- **SC-2 — Substitui a busca manual:** o autor para de abrir o site da Caixa à mão.
- **SC-3 — Evita uma compra ruim:** o radar faz o autor descartar pelo menos um imóvel que ele compraria, por causa de uma red flag.
- **SC-4 — Portfólio:** o repositório fica bom o bastante para mostrar numa entrevista.

Desejável, não obrigatório: o radar leva o autor a fazer uma proposta de verdade. Isso depende do crédito dele, não só do produto.

## Escopo
**V1 (MVP sem IA):**
- coleta do CSV da Caixa no RS algumas vezes ao dia (por exemplo, a cada 6 horas), com poucos acessos e User-Agent identificável;
- hash de cada versão do CSV: o radar só processa quando o arquivo mudou;
- histórico de preços por imóvel;
- tela de preferências (cidades, faixa de preço, desconto mínimo, caixa disponível, se aceita financiar), perfis de investidor (Conservador, Equilibrado, Agressivo) e um switch por regra;
- funil determinístico e cálculo do caixa necessário;
- red flags por regra, lidas da página de detalhe;
- desconto calculado sobre a avaliação da Caixa, com o aviso "desconto sobre a avaliação do banco, confira o valor de mercado";
- campo opcional no detalhe do imóvel para o usuário digitar o valor de mercado que pesquisou, que recalcula o desconto real;
- download das matrículas dos imóveis filtrados;
- painel Next.js;
- e-mail num horário fixo de manhã, com o que mudou desde o último envio;
- sugestão do melhor horário de coleta, calculada a partir do histórico de mudanças do CSV.

**Fora da v1:**
- estimativa automática do valor de mercado (preço por m² da região, de fonte pública a pesquisar): roadmap;
- IA nos documentos (OCR, extração estruturada, comparação Ollama vs API): fase 2;
- sites de leiloeiros judiciais e extrajudiciais: fase 3;
- login, multiusuário, deploy, push e WhatsApp: fase 4;
- sempre fora: lance, habilitação, pagamento, aceite de termos ou login em nome do usuário.

## Visão
Fase 2 lê as matrículas escaneadas com OCR e IA e aponta red flags sobre o texto extraído. Uma fase seguinte estima o valor de mercado sozinha, a partir do preço por m² da região. Fase 3 cobre leiloeiros, com um conector por plataforma. Fase 4 abre o produto como SaaS. Mais à frente: RAG com pgvector, um chat no painel que consulta o banco de oportunidades e um servidor MCP expondo esse banco.

## Perguntas em aberto
- **Nome público:** decidir antes de o repositório ficar público. Já existem "Radar Leilão" (radarleilao.com.br, pago) e "Radar de Leilões Caixa" (Hotmart, que também processa o CSV da Caixa). O nome não pode usar "Caixa" nem o nome de um concorrente.
- **Área muito pequena:** o limite em m² fica para o PRD.
- **Confirmação por imóvel:** ideia para o PRD. Um campo no detalhe do imóvel em que o usuário registra o que apurou (por exemplo, "liguei e está desocupado", com data). O alerta sai só daquele imóvel, e o radar guarda o dado da fonte ao lado do dado apurado.
- **Imóvel ocupado na v1:** o brief parte de que a página de detalhe da Caixa informa se o imóvel está ocupado. Confirmar nos primeiros testes de coleta; se a página não informar, o achado só chega com a leitura da matrícula, na fase 2.
