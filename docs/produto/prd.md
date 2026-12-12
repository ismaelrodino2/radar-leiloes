---
title: "Radar de Leilões — PRD"
template: prd
label: "Initiative PRD"
version: 1.5.0
status: draft
created: "2026-12-12"
updated: "2026-12-12"
sources:
  - _bmad-output/initiative-radar-leiloes/brief-radar-leiloes/brief-radar-leiloes.md
  - docs/contexto-projeto.md
---

# Radar de Leilões — PRD

## Table of Contents

## Problem and users

Quem lê: o autor e os agentes que fatiam, arquitetam e constroem a v1. Este PRD parte do [brief](../brief-radar-leiloes/brief-radar-leiloes.md) e do [contexto do projeto](../../../docs/contexto-projeto.md).

**O problema.** Quem quer comprar imóvel em leilão abre dezenas de sites todo dia. Para cada imóvel, refaz a mesma conta do caixa necessário: entrada, ITBI, registro, comissão e reserva para dívidas de condomínio e IPTU. Essa conta decide quase tudo e toma horas. Essa "garimpagem" é o principal custo de quem atua na área. Os agregadores pagos (R$ 40 a 75 por mês) calculam o custo imóvel a imóvel, mas nenhum anuncia usar esse custo para filtrar a lista. Um agente de IA que navega nos sites resolve, mas gasta tokens demais por dia.

**O que é.** Um radar que coleta todo dia os imóveis da Caixa no RS, descarta em código o que não cabe no caixa e nas preferências do usuário e avisa por e-mail o que mudou. A v1 não usa IA. O produto é estudo e triagem, não assessoria jurídica nem financeira.

**Para quem.**
- **Primeiro usuário:** o autor, investidor iniciante no RS, com cerca de R$ 20 mil de caixa e aberto a financiar imóveis de R$ 100 a 200 mil. Esse é um perfil de exemplo, não uma regra do produto. O trabalho dele: saber rápido o que cabe no bolso e o que esconde armadilha.
- **Depois:** outras pessoas que compram em leilão, se o produto virar SaaS na fase 4.
- **Não é para:** quem quer lance ou habilitação automáticos, nem quem procura parecer jurídico.

**Por que agora.** O autor está começando a investir e quer um projeto real para aprender Python e engenharia de IA e para mostrar no portfólio.

## OKRs
<!-- open -->

## Scope and non-goals

A v1 cobre a Caixa no RS, sem IA, rodando na máquina do autor. Não há prazo: é um projeto pessoal, no ritmo do autor. A v1 sai em dois releases, para que o fluxo de ponta a ponta rode cedo:

| Release | Épicos | O que fica de fora até lá |
|---|---|---|
| **v1.0** | E01 Coleta e histórico, E02 Funil "cabe no meu caixa", E03 Red flags e perfis, E04 E-mail diário, E06 Operação e pronto para nuvem | Simulação de cenários (basta o contador ao vivo) e sugestão do melhor horário de coleta (horário fixado à mão) |
| **v1.1** | E07 Acompanhar e anotar, E05 Matrículas, simulação de cenários, sugestão do melhor horário de coleta | — |

**Na v1 (v1.0 mais v1.1):**
- Coleta do CSV da Caixa no RS algumas vezes ao dia (por exemplo, a cada 6 horas), com poucos acessos e User-Agent identificável. O radar processa o CSV só quando o hash muda.
- Leitura da página de detalhe de cada imóvel.
- Histórico de preço por imóvel e detecção do imóvel que sai da lista.
- Preferências (caixa disponível, cidades, faixa de preço, desconto mínimo, se precisa financiar), três perfis de investidor e um switch por regra.
- Funil determinístico e cálculo do caixa necessário, com a regra do caixa e a folga do perfil Agressivo.
- Red flags por regra, lidas da página de detalhe, e os achados só informativos.
- Desconto sobre a avaliação da Caixa, com o aviso "desconto sobre a avaliação do banco, confira o valor de mercado".
- Acompanhar imóveis e anotar o que o autor apurou: valor de mercado, que recalcula o desconto real, e verificações com data.
- Download das matrículas dos imóveis filtrados.
- Painel web em Next.js.
- E-mail num horário fixo de manhã com o que mudou desde o último envio, com destaque para os imóveis acompanhados.
- Sugestão do melhor horário de coleta, calculada a partir do histórico de mudanças do CSV.
- Execução agendada na máquina do autor. O app sai pronto para nuvem: containers e configuração por ambiente, sem domínio pago e sem deploy.

**Depois (o que traz para dentro):**
- **Fase 2 — IA nos documentos:** OCR das matrículas, extração estruturada, red flags sobre o texto extraído e comparação Ollama vs API. [ASSUMPTION: entra quando a v1 rodar estável e as matrículas já estiverem baixadas.]
- **Estimativa automática do valor de mercado** pelo preço por m² da região. [ASSUMPTION: entra quando houver uma fonte pública confiável de preço por m².]
- **Fase 3 — leiloeiros:** um conector por plataforma. [ASSUMPTION: entra quando a Caixa sozinha deixar de trazer oportunidades suficientes.]
- **Fase 4 — SaaS:** login, multiusuário, deploy na nuvem e notificação push no navegador. [ASSUMPTION: entra quando outras pessoas quiserem usar o radar.]
- **Mais à frente:** RAG com pgvector, um chat no painel que consulta o banco de oportunidades e um servidor MCP expondo esse banco.

**Nunca:**
- Lance, habilitação, pagamento, aceite de termos ou login em nome do usuário.
- WhatsApp ou Telegram. A notificação é por e-mail.
- Dado de imóvel inventado, ou parecer jurídico ou financeiro.
- IA rodando sobre a lista inteira.

## Invariants
<!-- open -->

## Shared nouns and seams
<!-- open -->

## Journeys

- **UJ-1 — Configurar o radar:** o autor abre o painel pela primeira vez. Ele informa caixa disponível, cidades, faixa de preço, desconto mínimo e se precisa financiar (E02). Ele escolhe um perfil de investidor e liga ou desliga cada regra (E03). O painel mostra na hora quantos imóveis passam no funil (E02). Depois ele mexe pouco na configuração.
- **UJ-2 — A manhã com o radar:** o radar coleta o CSV da Caixa e processa só se ele mudou (E01, E06). O funil e as regras filtram (E02, E03). De manhã, o autor recebe o e-mail com o que mudou (E04). O e-mail é a porta de entrada: o autor abre o painel quase só quando o e-mail traz algo. Ele abre um imóvel e vê o caixa necessário, as red flags, o histórico de preço e a matrícula (E01, E02, E03, E05). Ele descarta o imóvel ou segue para a página da Caixa por conta própria. Cerca de uma vez por semana, ele também explora o painel sem o e-mail.
- **UJ-3 — Ficar de olho num imóvel:** o autor marca um imóvel para acompanhar (E07). Ele anota o que apurou: o valor de mercado que pesquisou, que recalcula o desconto real (E02, E07), e verificações com data, como "verifiquei: desocupado" (E07). O radar guarda o dado da Caixa ao lado do dado apurado. Nos e-mails seguintes, os imóveis marcados aparecem em destaque quando o preço cai, quando saem da lista (provavelmente vendidos) ou quando surge uma red flag nova (E01, E03, E04).

```mermaid
flowchart LR
  A[Coleta do CSV<br/>E01 · E06] --> B{CSV mudou?}
  B -- não --> Z[Nada a fazer]
  B -- sim --> C[Funil e regras<br/>E02 · E03]
  C --> D[E-mail da manhã<br/>E04]
  D --> E[Detalhe no painel<br/>E01 · E02 · E03 · E05]
  E --> F{Decisão do autor}
  F -- descarta --> G[Fim]
  F -- interessa --> H[Página da Caixa<br/>fora do produto]
```

## Capabilities Matrix
<!-- open -->

## Epic map
<!-- open -->

Épicos provisórios (a confirmar):
- E01 Coleta e histórico da Caixa
- E02 Funil "cabe no meu caixa"
- E03 Red flags e perfis de investidor
- E04 Aviso diário por e-mail
- E05 Matrículas dos imóveis filtrados
- E06 Operação autônoma e pronto para nuvem
- E07 Imóveis acompanhados e anotações (nasceu da UJ-3; checar se é um épico ou dois)

Guardado para os épicos (palavras do autor):
- E02: testar cenários, tipo "e se eu tivesse R$ 30 mil?", e ver na hora quantos imóveis passariam, sem estragar a configuração salva. Se isso complicar a v1, basta o contador ao vivo da UJ-1.
- E07: a anotação "verifiquei: desocupado" leva data e fica ao lado do que veio da Caixa.

## Deferred decisions and risks
<!-- open -->

Captado na conversa:
- Provedor de nuvem (AWS ou GCP, o autor ainda não sabe) e custo mensal aceitável: decisão da arquitetura, antes da fase 4.
