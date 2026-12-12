# Radar de Leilões: design do produto

- **Data:** 12/12/2026
- **Status:** rascunho para aprovação
- **Entrada:** [contexto do projeto](../../contexto-projeto.md), [brief](../../produto/brief.md), [PRD](../../produto/prd.md) e [reconhecimento da Caixa](../../produto/recon-caixa-2026-12-12.md)

Este documento substitui o recorte em releases do PRD (v1.0 e v1.1). O produto é descrito inteiro, incluindo a IA. Ele é construído em planos curtos e em sequência (seção 15). Nas seções, **[decisão do autor]** marca o que o autor decidiu na conversa, e **[proposta]** marca o que foi preenchido no design e pode ser corrigido.

## 1. Intenção

Quem compra imóvel em leilão gasta horas abrindo sites e refazendo, imóvel a imóvel, a mesma conta: quanto dinheiro precisa ter na mão e se existe alguma armadilha. O radar faz essa triagem sozinho e mostra só o que cabe no caixa do usuário e passou nas regras de risco dele.

O primeiro usuário é o próprio autor: investidor iniciante no RS, com cerca de R$ 20 mil de caixa e aberto a financiar imóveis de R$ 100 a 200 mil. Esse é um perfil de exemplo, configurável, não uma regra do produto.

O projeto também serve para o autor aprender Python, engenharia de IA e o fluxo do Superpowers, e para virar portfólio. É um projeto de teste: o autor não sabe se vai vender. Simplicidade vale mais que cerimônia **[decisão do autor]**.

## 2. Objetivos, não objetivos e anti-objetivos

**Objetivos**
- Achar sozinho, todo dia, os imóveis da Caixa no RS que cabem no caixa do usuário.
- Verificar esses poucos imóveis a fundo com um clique (play) e separar os que têm red flag.
- Avisar por e-mail o que mudou, com o link de cada imóvel.
- Usar IA só no fim do funil, para ler matrícula e edital.
- Código de nível profissional: TDD, tipos, CI, README com problema, arquitetura e decisões.

**Critérios de sucesso** (do brief)
- O e-mail diário chega por 30 dias seguidos sem intervenção.
- O autor para de abrir o site da Caixa à mão para garimpar.
- O radar faz o autor descartar pelo menos um imóvel que ele compraria, por causa de uma red flag.
- O repositório fica bom para mostrar numa entrevista.

**Não objetivos (por agora)**
- Outros sites de leiloeiros (vem depois, um conector por plataforma, ver seção 16).
- Login, multiusuário, deploy na nuvem, notificação push ou WhatsApp.
- Estimativa automática do valor de mercado.

**Anti-objetivos (o produto falhou se fizer isso, mesmo funcionando)**
- Dar lance, se habilitar, pagar, aceitar termos ou fazer login em nome do usuário.
- Disfarçar automação para passar por um anti-robô, ou resolver um desafio de "confirme que é humano".
- Mostrar dado de imóvel que não veio da fonte, ou chutar um campo que a fonte não deu.
- Rodar IA sobre a lista inteira.
- Parecer assessoria jurídica ou financeira. Toda análise diz que é estudo e triagem.

## 3. Restrições

- Repositório público. Nenhum material do curso entra nele; as regras são escritas com palavras próprias.
- Segredos só em `.env` (ignorado pelo git), documentados em `.env.example`.
- Dados coletados (CSV, HTML, PDFs) ficam em `dados/`, ignorado pelo git.
- `core` não importa framework, banco, HTTP nem IA. I/O fica em `adapters`, HTTP em `api`.
- LangChain só na camada de modelo, atrás da interface `DocumentAnalyzer`.
- Coleta pelo servidor com `httpx`, rate limit e User-Agent identificável.
- Roda na máquina do autor (Windows, 16 GB de RAM, sem GPU), pronto para nuvem: containers e configuração por ambiente.
- TDD sempre, no backend e na extensão.

## 4. O que as fontes oferecem (verificado em 12/12/2026)

Detalhes no [reconhecimento](../../produto/recon-caixa-2026-12-12.md).

| Fonte | Acesso por script do servidor | O que traz |
|---|---|---|
| CSV do RS (`/listaweb/Lista_imoveis_RS.csv`) | aberto | id, cidade, bairro, endereço, preço, avaliação, desconto, aceita financiamento, descrição (tipo, áreas, quartos, vagas), modalidade, link |
| Página de detalhe (`/sistema/detalhe-imovel.asp?hdnimovel=<id>`) | **bloqueada** (Radware); abre no Chrome do usuário | formas de pagamento, regra de condomínio e tributos, aviso de gravame/penhora/indisponibilidade, código do edital, site do leiloeiro, fotos |
| Matrícula (`/editais/matricula/RS/<id com 13 dígitos>.pdf`) | aberto | ônus averbados, área, cadeia de donos. **Imagem escaneada**: precisa de OCR |
| Edital (`/editais/<código>.PDF`), só Licitação Aberta e Leilão SFI | aberto, mas o código só aparece na página de detalhe | **texto de verdade**: datas do 1º e 2º leilão, site do leilão, leiloeiro, regras |
| Ocupação | nenhuma fonte confirma | às vezes no edital; senão, só apuração do usuário |

## 5. Abordagens consideradas

**Como obter o que só existe na página de detalhe**

| Abordagem | Resultado |
|---|---|
| Só CSV, com reserva de 10% e checklist manual | Funciona, mas as regras de perfil quase não têm o que filtrar e o usuário confere tudo à mão. Descartada como solução final; o checklist manual sobrevive para o que nenhuma fonte dá. |
| Extensão passiva (lê só a página que o usuário abriu) | Não burla nada, mas tira a automação, que é o forte do produto. Descartada. |
| Navegador sem tela (Playwright headless) | O Radware detecta; passar exigiria disfarce, o que é burlar. Descartada. |
| **Extensão do Chrome com play, abrindo as páginas em abas de fundo no Chrome do usuário** | **Escolhida [decisão do autor].** O teste descartável leu 7 de 7 páginas sem anti-robô. Respeita o bloqueio porque para no primeiro desafio e não esconde nada. |

**Onde o usuário vê os imóveis**

| Abordagem | Resultado |
|---|---|
| Painel Next.js como tela principal, extensão só com o play | Uma peça a mais para rodar e publicar. Descartada. |
| **Tela dentro da extensão (React)** | **Escolhida [decisão do autor].** Uma peça a menos; tudo centralizado na extensão, que no futuro serve para outros sites de leilão. Custo: o Next.js sai do portfólio, e o e-mail não abre a extensão direto (ver seção 10). |
| As duas | Mesma tela feita duas vezes. Descartada. |

**Escopo do documento:** um spec só, com a IA dentro, sem releases separados **[decisão do autor]**. A ordem dos planos mantém o fluxo sem IA funcionando primeiro.

## 6. Arquitetura

```
┌──────────── Servidor (Python, roda na máquina do autor) ────────────┐
│ agendador → coleta CSV → histórico → etapa 1 do funil → fila        │
│ baixa matrícula e edital · lê edital · IA (OCR + DocumentAnalyzer)  │
│ e-mail · API HTTP local (FastAPI) · Postgres                        │
└────────────────────────────────▲────────────────────────────────────┘
                                 │ HTTP em localhost
┌────────────── Extensão do Chrome (TypeScript) ──────────────────────┐
│ popup: ▶ play, andamento, "abrir o Radar"                          │
│ página do Radar: lista, detalhe, configurações, anotações           │
│ worker: pega a fila, abre abas de fundo, lê o texto, devolve        │
└─────────────────────────────────────────────────────────────────────┘
```

**Servidor**
- Python com `uv`, `ruff`, `mypy`, `pytest`, `pre-commit`; FastAPI; Pydantic v2; SQLAlchemy 2.0 com Alembic; PostgreSQL; `pydantic-settings`; Typer para a CLI.
- Camadas: `core` (regras puras), `adapters` (Caixa, banco, e-mail, PDF, IA), `api` (FastAPI), `cli`.
- Postgres via Docker Compose.

**Extensão** **[proposta]**
- Manifest V3, TypeScript, React, Tailwind e shadcn/ui, empacotada com Vite.
- Três partes: popup (play e andamento), uma página própria da extensão (a tela do Radar) e o worker de fundo (visitas).
- A extensão é fina: envia o texto e os links da página ao servidor, e **toda regra de negócio roda no servidor**, no `core`, testada em Python. A extensão não decide se algo é red flag.
- Pede permissão só para `venda-imoveis.caixa.gov.br` e para o endereço local do servidor.

**Comunicação** **[proposta]**
- A extensão fala com a API em `http://localhost:<porta>`, configurável nas opções da extensão.
- Um token local simples protege a API: gerado pelo servidor, guardado em `.env`, colado uma vez nas opções da extensão. Evita que qualquer página aberta no navegador chame a API local.

## 7. Fluxo de ponta a ponta

**Etapa 1, "Cabe no caixa": automática, no servidor**
1. O agendador baixa o CSV algumas vezes ao dia (padrão: a cada 6 horas).
2. Se o hash do arquivo não mudou, nada acontece.
3. Se mudou: grava a versão, atualiza o histórico de cada imóvel (preço, saída da lista) e aplica a etapa 1 do funil.
4. Quem passa entra na fila de verificação, e o servidor baixa a matrícula dele.

**Etapa 2, "Verificação": no play da extensão**
1. O usuário clica em ▶ (no popup ou na página do Radar).
2. A extensão pede a fila ao servidor e visita um imóvel por vez, numa aba de fundo.
3. Para cada página: lê o texto e os links e envia ao servidor.
4. O servidor interpreta o texto, aplica as regras da etapa 2, baixa e lê o edital (se houver) e grava o resultado.
5. Se aparecer um desafio de anti-robô, a extensão para a rodada e avisa o usuário.

**Quando um imóvel volta para a fila** **[proposta]**
- Entra na fila uma vez, quando passa na etapa 1.
- Volta quando a linha dele no CSV muda (preço, modalidade, financiamento) ou quando o usuário clica em "verificar de novo".
- Uma verificação com mais de 30 dias aparece como "verificação antiga". Ela não volta para a fila sozinha, para manter poucas visitas por play.

**Aviso**
- E-mail diário de manhã e e-mail sob demanda com o resultado da verificação (seção 10).

## 8. Regras de negócio (no `core`)

### 8.1 Preferências do usuário
Caixa disponível, cidades, faixa de preço, desconto mínimo, se precisa financiar e o percentual que pretende financiar. Configuradas na página do Radar e gravadas no servidor.

### 8.2 Caixa necessário
Soma, para cada imóvel:

| Parcela | Como calcula | Fonte do número |
|---|---|---|
| Entrada | preço × (1 − percentual financiado); à vista se o imóvel não aceita financiamento ou o usuário não financia | CSV + preferência |
| ITBI | preço × alíquota da cidade | tabela de alíquotas configurável por cidade **[proposta]** |
| Registro e taxas | percentual configurável sobre o preço | configuração **[proposta]** |
| Comissão do leiloeiro | zero em Venda Online e Venda Direta Online; percentual configurável em Leilão SFI e Licitação Aberta | modalidade do CSV + configuração **[proposta]** |
| Reserva para dívidas | 10% da avaliação, sempre | regra conservadora **[decisão do autor]** |
| Reserva de manutenção | valor mensal configurável × 12 | configuração **[proposta]** |

Os parâmetros configuráveis aparecem na tela como "parâmetro seu", nunca como dado do imóvel. A tela mostra o caixa necessário decomposto por parcela.

**Regra do caixa** (fora dos switches): sai do funil o imóvel cujo caixa necessário passa do caixa disponível. No perfil Agressivo, o caixa disponível ganha uma folga configurável (padrão 10%); o que cabe só por causa da folga aparece em vermelho.

**Leilão SFI** **[proposta]:** o preço do CSV é o lance mínimo do 2º leilão. O caixa necessário usa esse preço, rotulado como "lance mínimo", com o aviso de que o lance final pode ser maior. Depois que o edital é lido, o detalhe mostra também as datas dos dois leilões. Se as duas datas já passaram e o imóvel continua no CSV, ele aparece como "leilão encerrado, aguardando atualização da Caixa".

**Desconto:** calculado sobre a avaliação da Caixa, sempre com o aviso "desconto sobre a avaliação do banco; confira o valor de mercado". Se o usuário anotar um valor de mercado, o desconto real é recalculado sobre ele.

### 8.3 Regras com switch e perfis
Cada regra ligada tira o imóvel do funil; desligada, o achado continua visível como alerta. O perfil é só um ponto de partida: escolher um perfil liga um conjunto de regras, e o usuário mexe em cada uma depois.

| Regra | Etapa e fonte | Conservador | Equilibrado | Agressivo |
|---|---|---|---|---|
| Não aceita financiamento quando o usuário precisa financiar | 1, CSV | ligada | desligada | desligada |
| Gravame, penhora ou indisponibilidade, com regularização por conta do comprador | 2, página; depois também a matrícula via IA | ligada | ligada | desligada, em vermelho |
| Condomínio e tributos por conta do comprador | 2, página | ligada | desligada | desligada |
| Fração ideal, nua propriedade ou venda de direitos | 1, descrição do CSV quando houver; 2, página | ligada | ligada | desligada, em vermelho |
| Matrícula indisponível | 1, download do PDF falhou; 2, página sem link da matrícula | ligada | ligada | desligada, em vermelho |
| Imóvel ocupado | anotação do usuário; depois edital e matrícula via IA | ligada | ligada | desligada, em vermelho |

**Achados só informativos** (sem switch, nunca eliminam): modalidade com disputa (Venda Online) em vez de Venda Direta; área muito pequena (limite configurável, padrão 30 m² **[proposta]**); vaga de garagem não informada ("confirme se existe e se tem matrícula própria").

### 8.4 Como o texto vira regra
- O servidor interpreta frases, não palavras soltas: "não há gravame" não é red flag. O teste mostrou que as palavras variam por imóvel, então o texto traz dado específico de cada um.
- Se a página tem um trecho que o parser não reconhece, o resultado daquela regra é **"não verificado"**, nunca um chute.
- O texto bruto de cada visita fica guardado com data, para reprocessar quando o parser melhorar e para mostrar a fonte.

**Quando a página não menciona o assunto** **[decisão do autor]**

| Assunto | Se a página não menciona | Motivo |
|---|---|---|
| Gravame, penhora, indisponibilidade | a regra passa, com a nota "a página não menciona; confira a matrícula" | nos testes, só 1 de 7 páginas mencionou; o silêncio é o caso comum |
| Condomínio e tributos | "não verificado" | apareceu em 7 de 7 páginas; se sumir, o provável é o parser ter falhado |
| Ocupação | não bloqueia; o imóvel recebe a pendência "ocupação: confira" | nenhuma fonte informa hoje; a regra só elimina quando o usuário anota "ocupado" ou, depois, quando a IA acha a informação |

**Quando as regras discordam:** vale o resultado mais grave. Red flag vence não verificado, que vence verificado.

### 8.5 Estados de um imóvel
| Estado | Quando |
|---|---|
| Fora do funil | reprovou na etapa 1 (guarda o motivo) |
| Cabe no caixa | passou na etapa 1, aguarda verificação |
| Verificado pelo radar | passou na etapa 2 sem red flag nas regras ligadas |
| Red flag | uma regra ligada o tirou do funil na etapa 2 (guarda o motivo) |
| Não verificado | a visita falhou, o site pediu confirmação humana ou o parser não reconheceu algo |
| Saiu da lista | sumiu do CSV (provavelmente vendido) |

Mudar preferências, perfil ou switches recalcula os estados sem nova coleta. "Verificado pelo radar" nunca é chamado de "perfeito": a tela lista o que continua com o usuário (ocupação, matrícula atualizada no cartório, valor de mercado).

## 9. Extensão: regras de navegação **[decisão do autor]**

1. Só visita imóveis que passaram na etapa 1, nunca a lista inteira.
2. Ritmo de pessoa: uma página por vez, com alguns segundos entre elas.
3. Para no primeiro sinal de anti-robô (redirecionamento para fora do site, pedido de confirmação humana), encerra a rodada e avisa. Não tenta resolver nem contornar.
4. Nada escondido: não altera o navegador nem esconde que é automação.
5. Só leitura: nunca faz login, lance, habilitação, proposta ou aceite.

**Abas:** abertas sem roubar o foco, num grupo **aberto** chamado "Radar", e fechadas depois da leitura. O teste mostrou que o Chrome não carrega abas de um grupo recolhido; velocidade vale mais que esconder as abas **[decisão do autor]**.

**O que a visita coleta:** o texto visível da página, o código do edital (link "Baixar edital e anexos"), a presença do link da matrícula, o site do leiloeiro (botão "Dê seu lance", só como informação), os endereços das fotos e o conteúdo de "Formas de pagamento" e "Regras da Venda Online" quando estiverem na página.

## 10. Telas e aviso

**Página do Radar (dentro da extensão)**
- **Lista:** imóveis por estado, com preço, caixa necessário, desconto e motivo.
- **Detalhe:** por que o imóvel é interessante; caixa necessário decomposto; red flags e achados; histórico de preço; fotos; datas do leilão; links para a página da Caixa, a matrícula e o edital; o que ainda falta o usuário conferir; anotações.
- **Configurações:** preferências, perfil, switches e parâmetros de custo, com um contador ao vivo de quantos imóveis passam.
- **Botão "enviar por e-mail":** manda o resultado da última verificação.
- Aviso permanente: estudo e triagem, não assessoria jurídica nem financeira.

**Popup:** ▶ play, andamento ("3 de 5 verificados"), aviso de parada por anti-robô e "abrir o Radar".

**Anotações e acompanhamento**
- Marcar um imóvel para acompanhar.
- Anotar valor de mercado pesquisado (recalcula o desconto real).
- Anotar verificações com data, por exemplo "12/12: liguei, está desocupado". A anotação aparece ao lado do dado da fonte, nunca no lugar dele.

**E-mail diário**
- Horário fixo de manhã, configurável.
- Conteúdo: imóveis novos que cabem no caixa, quedas de preço, imóveis que saíram da lista, red flags novas, e os acompanhados em destaque.
- Cada imóvel traz o essencial (preço, caixa necessário, motivo) e o link da página da Caixa, que funciona até no celular.
- Um link "Abrir o Radar". Primeiro, tentar um endereço normal (ex.: `http://radar.localhost/`) que a extensão intercepta e transforma na página dela. Se não funcionar, o e-mail diz "clique no ícone do Radar no Chrome".
- Se nada mudou, o e-mail diz isso em uma linha **[proposta]**, para o autor saber que o radar está vivo (critério de 30 dias).
- Envio por SMTP configurado em `.env`, atrás de uma interface de notificação trocável **[proposta]**.

## 11. Documentos: matrícula e edital

- **Matrícula:** o servidor baixa o PDF de cada imóvel que passa na etapa 1 e guarda em `dados/`. A tela mostra o PDF e a data da certidão, com o lembrete de tirar uma matrícula atualizada no cartório antes de arrematar.
- **Edital:** quando a extensão devolve o código, o servidor baixa o PDF, extrai o texto (sem OCR) e tira as datas do 1º e 2º leilão e o site do leilão.
- Downloads com o mesmo rate limit e User-Agent identificável da coleta do CSV.

## 12. IA (últimos planos)

- **OCR:** Tesseract em português sobre a matrícula escaneada.
- **`DocumentAnalyzer`:** interface própria; atrás dela, LangChain com `init_chat_model` e saída estruturada em Pydantic. Nenhum outro módulo importa LangChain.
- **Fluxo com LangGraph:** OCR → extração → checagem de confiança → modelo mais forte se a confiança for baixa.
- **Modelos:** Ollama local por padrão; API como reforço.
- **Saída:** ônus da matrícula (gravame, penhora, indisponibilidade, se foram cancelados depois), fração ideal, e menções a ocupação no edital. Alimenta as mesmas regras da seção 8.3; o imóvel passa a mostrar a fonte ("página da Caixa" ou "matrícula, lida por IA").
- **Onde roda:** só nos imóveis que passaram na etapa 1, nunca na lista inteira.
- **Avaliação:** LangSmith para tracing e evals, comparando Ollama e API em custo, tempo e acerto, com um conjunto pequeno de matrículas rotuladas à mão.
- **Dados pessoais** **[proposta]:** a matrícula traz nome e CPF de terceiros. Antes de qualquer envio para fora da máquina (API de modelo ou LangSmith), o texto passa por uma etapa que troca nomes e CPFs por marcadores. O Ollama local recebe o texto completo. As matrículas rotuladas para avaliação ficam em `dados/`, fora do git; o CI usa só exemplos sintéticos.

## 13. Operação

- Docker Compose com Postgres e a API; a CLI roda os mesmos comandos à mão (`coletar`, `verificar-fila`, `enviar-email`, etc.).
- Execução agendada na máquina do autor.
- Configuração por ambiente (`pydantic-settings`), pronta para nuvem sem deploy agora.
- Registro de cada coleta: horário, hash, se mudou e quantos imóveis entraram ou saíram. Isso permite, mais tarde, sugerir o melhor horário de coleta.
- GitHub Actions: lint, tipos e testes do servidor e da extensão.

## 14. Dados de exemplo para os testes **[proposta]**

- O repositório é público e os dados coletados ficam em `dados/`. Por isso, os testes não usam arquivos reais copiados.
- Os exemplos versionados (linhas de CSV, texto de página, texto de edital) são escritos à mão, imitando a estrutura e o vocabulário reais, com ids, endereços e valores trocados e sem nenhum nome ou CPF.
- O plano 5 começa com uma fase só de captura: a extensão envia o texto e o servidor só guarda. O parser é escrito depois, olhando os textos reais guardados em `dados/` e testado com os exemplos escritos à mão.
- Um teste opcional, fora do CI, pode rodar o parser sobre os textos reais em `dados/`.

## 15. Ordem dos planos **[proposta]**

Cada plano é curto e termina com algo que roda.

1. **Ponta a ponta no terminal** [decisão do autor]: baixar o CSV, ler, aplicar a etapa 1 com preferências fixas em arquivo e listar no terminal.
2. **Banco e histórico:** Postgres, versões do CSV por hash, histórico de preço, saída da lista, coleta agendada.
3. **Caixa necessário completo, perfis e switches** da etapa 1, com preferências no banco.
4. **Servidor MCP só de leitura** [decisão do autor]: poucas ferramentas de consulta ao banco do radar (imóveis que cabem no caixa, histórico de preço, últimas coletas), para um assistente de IA responder perguntas como "o que caiu de preço esta semana?". Nunca escreve no banco nem aciona coleta. Reaproveita o `core` e os adapters do banco; o MCP fica numa camada própria, como a `api` e a `cli`.
5. **API e extensão mínima:** token local, fila, play no popup, visita em aba de fundo, envio do texto; parser da página e regras da etapa 2 no servidor.
6. **Matrícula e edital:** downloads, texto do edital, datas do leilão.
7. **Página do Radar:** lista, detalhe, configurações, anotações e acompanhamento.
8. **E-mail:** diário e sob demanda; teste do link "Abrir o Radar".
9. **IA I:** OCR, `DocumentAnalyzer`, extração da matrícula, regras alimentadas pela IA.
10. **IA II:** LangGraph com checagem de confiança, comparação Ollama e API, evals no LangSmith.

## 16. Fica para depois

- Conectores de leiloeiros, um por plataforma, seguindo as mesmas regras de navegação. O botão "Dê seu lance" da Caixa já revela quais plataformas aparecem.
- Estimativa automática do valor de mercado.
- Login, multiusuário, deploy, push, WhatsApp pela API oficial da Meta.
- RAG com pgvector e chat no painel. Um MCP que escreve (anotar, disparar coleta) também fica para depois; o de leitura é o plano 4.
- Nome público (não pode usar "Caixa" nem o nome de um concorrente).

## 17. Deixado para quem constrói

- Estrutura de pastas dentro de `backend/` e `extension/`, nomes de módulos e tabelas.
- Biblioteca de PDF para o edital e de HTML/texto para o parser.
- Como agendar no Windows (agendador do sistema ou agendador dentro do processo).
- Intervalo exato entre visitas (alguns segundos) e tempo máximo de espera por página.
- Layout visual da extensão; o design system é decidido no plano 7.
- Formato do token local e da configuração da extensão.

## 18. Riscos

- **A Caixa muda o layout da página:** o parser devolve "não verificado" em vez de errar, e o texto bruto guardado permite corrigir e reprocessar.
- **O Radware passa a desafiar a extensão:** a rodada para (regra 3). O produto continua útil com a etapa 1, a matrícula e o checklist manual.
- **Parâmetros de custo errados** (ITBI, taxas, comissão): ficam visíveis como parâmetros do usuário, e o aviso de estudo e triagem vale sempre.
- **Matrícula desatualizada:** o produto mostra a data da certidão e recomenda tirar uma nova.
