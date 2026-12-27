# Radar na nuvem, de graça

Data: 2026-12-27. Status: aprovada em 27/12/2026.

## Intenção

O autor quer que o Radar se atualize e possa ser consultado por um assistente de IA (MCP) **sem deixar o PC ligado** e **sem pagar nada**. O uso é pessoal: só ele acessa. Quando quiser verificar a fila, usa a extensão no próprio Chrome.

## Objetivos

- A lista de imóveis, a localização e o e-mail diário rodam na nuvem.
- O MCP responde com o PC desligado, só para a conta do autor.
- Se a lista parar de atualizar, o autor fica sabendo sem precisar procurar.
- Custo zero, dentro dos planos gratuitos.

## Não objetivos

- Contas para outras pessoas, MCP público ou venda do produto.
- API do Radar na nuvem: a extensão continua falando com o `radar api` do PC.
- IA na nuvem: a leitura das matrículas continua no PC, com o Ollama.

## Anti-objetivos

- Contornar o bloqueio da Caixa (troca de IP, navegador disfarçado). A nuvem nunca acessa a Caixa.
- Mostrar lista velha como se fosse nova.
- Colocar senha, e-mail ou preferência do autor no repositório ou nos registros do GitHub, que são públicos.

## O que foi verificado em 27/12/2026

- **A Caixa recusa o GitHub.** Um download do CSV de SC pelo GitHub Actions voltou com HTTP 403.
- **Há uma cópia pública:** `xnetinho/caixa-imoveis`, um CSV por estado em `data/{UF}/imoveis.csv`. Em 9 arquivos (gerados de 21 a 23/12; RS, SC, SP e MG), os 14.075 registros bateram com os baixados pelo autor. A cópia tem a mesma codificação da Caixa (Latin-1).
- **Ela já falhou:** não atualizou entre 27/11 e 03/12. O projeto não tem licença declarada.
- **O banco cabe:** 469 MB (440 MB de mapas); o Neon dá 1 GB grátis, com PostGIS.

## Abordagens

| | Lista vem de | Prós e contras |
|---|---|---|
| **A (escolhida pelo autor)** | **Cópia no GitHub, com o PC de reserva** | Grátis e sem PC. Depende de um terceiro, por isso os avisos e a reserva. |
| B | Só o PC | Fonte direta, mas perde a vantagem de estar na nuvem. |
| C | Coletor pago (Apify) | Passa do plano grátis e troca de IP para vencer o bloqueio. |

## Como fica

| Parte | Onde roda | PC ligado? |
|---|---|---|
| Lista, localização e e-mail | GitHub Actions | não |
| Banco (o único, com a configuração) | Neon | não |
| MCP | hospedagem do FastMCP | não |
| Fila, página do Radar, matrículas e IA | PC | só na hora de usar |

### 1. A lista vinda do GitHub

- Origem nova da coleta, `github`, ao lado de `download` e `arquivo`. O MCP e o histórico mostram de onde veio cada lista.
- O arquivo entra como está, em Latin-1. Se a cópia passar a sair em UTF-8, o texto é convertido; se algum caractere não couber, a coleta falha em vez de trocar o caractere.
- Os estados do dia são lidos na mesma rodada: o intervalo de 60 minutos e a pausa protegem a Caixa e não se aplicam aqui.
- Lista com a mesma data de geração da guardada, ou mais antiga, é "sem mudança", não falha. Isso acontece quando o PC já baixou uma mais nova.
- Lista com menos da metade dos imóveis ativos do estado é recusada e vira aviso: protege contra arquivo cortado, que marcaria centenas de imóveis como "saiu da lista".

### 2. Como o autor fica sabendo que parou

Hoje o aviso de saúde olha só **quando a coleta rodou**. Com a cópia, isso não basta: se o autor dela parar, o arquivo velho continua lá, a leitura dá certo e o Radar diria "tudo bem". A regra nova olha a **data de geração da lista**.

| O que parou | Quem avisa |
|---|---|
| A lista não muda | E-mail do Radar, no topo: "a lista do RS é de 24/12; a cópia no GitHub parece ter parado" |
| O arquivo sumiu, veio cortado ou ilegível | E-mail do Radar, no mesmo lugar |
| A rodada do GitHub quebrou | E-mail do próprio GitHub, que avisa quem criou o agendamento |
| O agendamento foi desligado e nada roda | Faixa na página do Radar: "sem atualização desde tal dia" |

- **Quando avisa:** depois de 3 dias úteis (segunda a sexta) sem lista nova. Feriado conta como dia útil, então pode haver um alarme falso em feriado prolongado.
- O aviso se repete no e-mail diário até resolver, como já acontece com as falhas.
- Limite conhecido: o GitHub desliga agendamentos após 60 dias sem atividade no repositório. Nesse caso só a faixa avisa, ao abrir o Radar.

### 3. A reserva no PC

- A tarefa do Windows passa a rodar quando o PC liga: baixa as matrículas pendentes e, só se a lista de um estado estiver velha pela regra acima, baixa o CSV direto da Caixa, com os intervalos atuais.
- O PC não manda o e-mail diário: só o GitHub manda, para não sair dobrado.
- Uma trava no banco impede que o PC e o GitHub gravem coletas ao mesmo tempo.

### 4. A rodada no GitHub

- Três horários por dia (São Paulo): 7h23, 11h23 e 15h23. A cópia costuma sair por volta das 3h18, e as rodadas extras cobrem atraso ou falha.
- Usa os comandos do projeto: lê a lista, localiza os endereços novos e manda o e-mail. Não baixa matrícula.
- As senhas do banco e do e-mail ficam nos segredos do GitHub. O registro só mostra estado, resultado e contagens da lista: nada de assunto do e-mail, endereço de e-mail ou configuração.
- Só roda na branch principal, nunca em pull request.

### 5. O banco no Neon

- Cópia única do banco atual, com os mapas. O banco local fica guardado até o autor confirmar que está tudo certo.
- Conexão sempre cifrada (o `pg8000` precisa de um contexto TLS explícito) e tempo de espera maior que os 5 s atuais, porque o banco grátis dorme e demora a acordar.
- **Limite de tráfego:** o plano dá 5 GB por mês. O ícone da extensão consulta o banco a cada 30 minutos, e só os imóveis ativos somam uns 2 MB por leitura: perto de 3 GB por mês com o Chrome sempre aberto. O `radar api` passa a guardar a contagem e só refaz a conta quando houver coleta ou alteração.
- Backup: uma cópia por semana em `dados/backups/`, feita pela tarefa do PC.

### 6. O MCP

- As mesmas 5 consultas, só leitura, com o aviso de estudo e triagem. O MCP local continua funcionando.
- Usa um usuário do banco que só consegue ler as tabelas de que as consultas precisam.
- Login ligado na hospedagem do FastMCP: só a organização do autor, ou seja, só ele, conecta. Sem o login ligado, não publica.
- O FastMCP atual usa a mesma faixa de versão do SDK do projeto (`mcp>=2.3.0,<3`), então a adaptação deve ser pequena.

## Etapas

Cada uma é entregue e testada sozinha.

1. **Lista do GitHub e avisos.** Já serve no PC, sem nuvem.
2. **Neon e rodada no GitHub.** A partir daqui o PC pode ficar desligado.
3. **MCP publicado.**

## A confirmar durante a construção

- Como guardar a senha do banco na hospedagem do FastMCP: a documentação lida não explica. É o primeiro teste da etapa 3; se não der para guardar com segurança, a etapa para e volta para decisão.
- Se o Nominatim aceita consultas vindas do GitHub. Se recusar, os endereços novos são localizados quando o PC ligar.
- Se o Neon oferece Postgres 18 com PostGIS 3.6, as versões de hoje.

## O que só o autor faz

- Criar as contas no Neon e no FastMCP.
- Colar as senhas nos segredos do GitHub e na hospedagem.
- Se quiser, pedir permissão ao dono de `xnetinho/caixa-imoveis`. Se o Radar virar produto, a permissão passa a ser obrigatória.

## Testes

TDD, sem rede: a cópia do GitHub entra por um dublê. Casos que não podem faltar: acentos; lista igual, mais antiga e cortada; lista parada por 2 e por 3 dias úteis, com fim de semana no meio; falha de um estado sem derrubar os outros; e-mail uma vez por dia; registro sem dados pessoais.
