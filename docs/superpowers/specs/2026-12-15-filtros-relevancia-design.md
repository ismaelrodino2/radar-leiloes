# Filtros e ordenação por relevância na lista

Data: 2026-12-15. Status: aprovado pelo usuário no desenho (aba "Quase passou", "Ordenar por" e filtro "Novos"), com liberdade para os detalhes.

## Intenção

A lista de Imóveis é "preto no branco": quase tudo cai em "Fora do funil", sem diferença entre quem falhou por um critério só e quem falhou por cinco, e não dá para ordenar nem ver só o que é novo. O usuário quer navegar com gradação: algo que passou em tudo menos o caixa vale mais atenção do que algo que falhou em tudo. Hoje, com R$ 40 mil de caixa, 0 de 5779 imóveis passam na etapa 1; sem gradação a lista não ajuda em nada.

## Objetivos

- Uma aba **"Quase passou"**: imóveis reprovados por **um motivo só** (qualquer um: caixa, preço, cidade, financiamento...). Quando o motivo é o caixa, o card diz **quanto falta**. Precisamente: "quase passou" = estado `fora_do_funil` com exatamente um motivo de reprovação da etapa 1 (o item ainda pode trazer red flag vinda das anotações do próprio usuário).
- Um seletor **"Ordenar por"**: Relevância (padrão), Novos primeiro, Menor caixa necessário, Maior desconto.
- Uma chave **"só novos"**: o que entrou (ou voltou) na lista desde a última abertura do Radar, em qualquer estado, menos "Saiu da lista" (quem entrou e já saiu não é novo).
- Os dados vêm só da fonte: motivos, caixa, desconto e histórico já existentes. Nada é inventado.

## Não objetivos

- Nada de nota escondida de relevância: é uma regra de ordem, simples e escrita na tela.
- Sem ordenar por queda de preço agora: a queda só é medida para quem passou na etapa 1 (hoje ninguém). Fica para quando fizer sentido.
- Sem mudança de funil, de regras ou de preferências.
- Sem salvar a ordem escolhida entre visitas.

## Anti-objetivos

- A página contar motivos ou decidir "quase passou": isso é do servidor (regra do projeto: a página só mostra o que a API devolve).
- Mudar a ordem padrão de quem passou: o topo continua como é hoje.

## Abordagens consideradas

| | Como | Prós e contras |
|---|---|---|
| A | Tudo no front, contando `motivos` na página | Simples, mas põe regra de negócio na página e quebra a convenção. |
| **B (escolhida)** | **O servidor define "quase passou", "novo" e a ordem; a API ganha parâmetros e campos; a página só os chama** | Segue a convenção; testável sem tela. |
| C | Uma nota numérica de relevância | Esconde a lógica e vira "mais uma nota" para calibrar. |

## Como funciona

### Regras (servidor)

- **quase_passou:** estado `fora_do_funil` e exatamente **um** motivo de reprovação (`resultado.motivos`).
- **falta_caixa:** se quase_passou e o motivo é o caixa, o valor que falta (a sobra é negativa); senão `None`.
- **novo_na_lista:** o número teve evento `ENTROU` ou `VOLTOU` no histórico desde a última abertura do Radar (mesma janela de `novidades_atuais`: marca anterior, ou 24 h sem marca), em qualquer estado, menos "Saiu da lista" (quem entrou e já saiu não é novo).
- **Ordens** (empate final pelo número):
  - `relevancia` (padrão): estado como hoje (`ORDEM_DOS_ESTADOS`), depois **menos motivos primeiro**, depois menor caixa necessário. Só muda a ordem dentro de "Fora do funil".
  - `novos`: novos antes, depois como em `relevancia`.
  - `menor_caixa`: menor caixa necessário, sem olhar o estado.
  - `maior_desconto`: maior desconto primeiro (o desconto real, se houver; senão o do CSV).

### API

`GET /imoveis` ganha `ordem` (as quatro acima), `quase_passou` (bool) e `novos` (bool), que combinam com `estado`, `cidade` e `acompanhados`. Cada item ganha `quase_passou`, `falta_caixa` e `novo_na_lista`. `POST /inicio` devolve os mesmos campos, com `novo_na_lista` falso (o início já tem `novidade`). O mapa usa a mesma lista.

### Página

- Aba "Quase passou" depois de "Cabe no caixa". Ela chama `quase_passou=true`.
- "Ordenar por" é um seletor ao lado de Tabela | Mapa; "só novos" é uma chave ao lado de "só acompanhados". Trocar qualquer um volta ao "Carregando...", como os filtros de hoje.
- No card: um selo "novo" no imóvel; em "Quase passou" com caixa, "falta R$ X no caixa" na coluna do motivo.
- A lista vazia diz por quê: "Nenhum imóvel passou em tudo menos um critério" na aba nova e "nada novo desde a última abertura" no filtro.

## Decisões minhas (o usuário pode trocar)

- "Quase passou" = qualquer motivo único, com o motivo escrito (o usuário pediu a minha escolha).
- Seletor nativo do navegador (o projeto não tem o componente Select do shadcn; evito uma dependência nova).
- Sem queda de preço na ordem, pelo motivo acima.

## Como saber que está certo

Testes de backend com imóveis de motivos conhecidos (um, dois, nenhum), de quedas e de novos; a ordem de cada `ordem` e a combinação com os filtros antigos. Testes de tela com a API de mentira: a aba, o seletor e a chave mandam os parâmetros certos, e o selo e o texto "falta R$" aparecem. Conferência final no Edge com a API real.
