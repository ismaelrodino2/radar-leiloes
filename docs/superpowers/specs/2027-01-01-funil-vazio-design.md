# Explicar por que o funil ficou vazio

Data: 2027-01-01. Status: implementado na branch `feat/explain-empty-funnel`, a revisar pelo autor.

## Intenção

Quando nada passa, o MCP e o terminal dizem só "Nenhum imóvel passa com as preferências atuais". O usuário não sabe se a lista está fraca, se o filtro está apertado ou se a conta nunca fecharia. Ele fica esperando uma novidade que o próprio filtro impede de aparecer.

Medido na cópia pública da lista gerada em 31/12/2026:

- No RS, 35 de 1200 imóveis aceitam financiamento, e nenhum deles está entre R$ 100 mil e R$ 200 mil. Em 07/12/2026 eram 159, com 45 nessa faixa. PR, SP, MG e SC também têm zero na faixa.
- Com o `preferencias.toml` de exemplo (caixa de R$ 20 mil, preço a partir de R$ 100 mil), nenhum imóvel poderia passar: entrada, ITBI, registro e manutenção já somam R$ 30,5 mil no imóvel mais barato da faixa.

## Objetivos

- Com o funil vazio, mostrar em que passo os imóveis acabaram: região, faixa de preço, financiamento, custo da compra, caixa completo.
- Avisar quando a combinação de caixa e preço mínimo é impossível, qualquer que seja a lista do dia.
- Separar, em cada imóvel, o **custo da compra** (entrada, ITBI, registro e comissão) das **reservas** (dívidas e manutenção). O primeiro é certo; o segundo é precaução.

## Não objetivos

- Mudar a regra do caixa. A reserva de 10% da avaliação e os 12 meses de manutenção continuam no total e continuam decidindo quem passa (decisão do autor, spec de 2026-12-12, seção 8.2).
- Mudar preferências, perfis, banco ou API da página do Radar.
- Ler outras fontes além da Caixa (Santander e Itaú saem por leiloeiros). É assunto de outra spec.

## Como funciona

### Conta (`core/caixa.py`)

- `CaixaNecessario.custo_da_compra` e `CaixaNecessario.reservas`; a soma dos dois é o `total`, que não muda.
- `caixa_minimo_da_faixa(preferencias, custos)`: o menor caixa que qualquer imóvel da faixa pode pedir. Usa o preço mínimo, a menor alíquota de ITBI configurada, sem comissão e **sem reserva de dívidas**. A reserva fica de fora porque depende da avaliação, que pode ser menor que o preço (425 de 1200 imóveis do RS em 31/12/2026). Assim o aviso "impossível" nunca é falso.

### Diagnóstico (`core/diagnostico.py`, puro)

`diagnosticar(resultados, preferencias, custos, regras)` conta os passos em sequência, a partir dos motivos que o funil já calculou:

1. imóveis na lista;
2. nos estados e cidades escolhidos;
3. na faixa de preço;
4. que não caem pela regra do financiamento;
5. em que o caixa cobre o custo da compra;
6. em que o caixa cobre também as reservas.

`explicar(diagnostico)` devolve frases prontas. Os passos param no primeiro zero: o que vem depois não diz nada. Se há imóveis no passo 4 e nenhum no 6, uma frase diz o menor caixa pedido e quanto falta. Se sobra alguém no passo 6, a frase diz que outras regras tiraram o resto.

O passo do financiamento vem dos motivos, então com a regra desligada ele não tira ninguém.

### Onde aparece

- **MCP**, `imoveis_que_cabem`: cada item ganha `custo_da_compra` e `reservas`. Com nada aprovado em nenhuma cidade, a resposta ganha `diagnostico`, uma lista de frases. Filtro de cidade sem resultado, com aprovados em outra, continua com a mensagem de hoje.
- **Terminal**, `radar funil`: as mesmas frases abaixo de "Nenhum imóvel passa".

Imóvel que saiu da lista não conta.

## Abordagens consideradas

| | Como | Prós e contras |
|---|---|---|
| A | Tirar as reservas do total, para mais gente passar | Esconde custo real e contraria a regra do produto. |
| **B (escolhida)** | **Manter a regra e explicar o vazio** | Não afrouxa nada, e o usuário decide o que mudar. |
| C | Sugerir sozinho um novo caixa ou preço | Vira palpite de investimento. |

## Como saber que está certo

Testes do `core` com imóveis de motivos conhecidos para cada passo, o limite exato do aviso "impossível" e a folga do perfil. Testes do terminal com CSV de exemplo. Testes do MCP sem banco, trocando a leitura por um dublê, para rodarem em qualquer máquina.
