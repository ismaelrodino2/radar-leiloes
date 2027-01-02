# Mega Leilões como segunda fonte

Data: 2027-01-01. Status: aprovada em 01/01/2027, com as propostas da seção "Decisões do autor". Etapa 1 implementada na branch `feat/property-source`; etapas 2 a 5, na `feat/mega-source`.

## Intenção

O Radar só lê a Caixa, e a Caixa quase não tem imóvel financiável agora. Na lista de 31/12/2026, nenhuma casa ou apartamento financiável do RS, PR, SP, MG e SC cabe num caixa de exemplo de R$ 70 mil. O autor quer mais opções e mais novidades, sem deixar a IA pesada.

O Santander vende por leiloeiros, com financiamento próprio. O Mega Leilões publica esses lotes em páginas abertas. Ele seria a segunda fonte e o molde para as próximas.

## Objetivos

- Os imóveis do Santander no Mega passam pelo mesmo funil e aparecem na mesma lista, no e-mail e no MCP.
- O caixa usa um preço realista, não o lance inicial.
- O autor sabe a data do leilão a tempo de estudar o lote.
- A IA não roda mais do que hoje: continua só no PC, só para quem passou no funil.

## Não objetivos

- Zuk e outros leiloeiros, e outros vendedores do Mega (Itaú, judiciais). Cada um tem regras próprias e vem depois.
- Resumo semanal e "quem chegou mais perto" no e-mail. É útil, mas vale também para a Caixa: outra spec.
- Mudar a regra do caixa para os imóveis da Caixa.
- Estimar valor de mercado.

## Anti-objetivos

- Dar lance, se habilitar, fazer login ou enviar formulário.
- Insistir ou se disfarçar se o site bloquear.
- Guardar dado pessoal do antigo dono. A descrição do lote traz CPF.
- Mostrar o lance inicial como se fosse o preço de compra.

## O que foi verificado em 01/01/2027

Com `httpx`/`curl`, User-Agent do projeto e poucos acessos.

| Ponto | Resultado |
|---|---|
| Acesso | Páginas abertas, HTTP 200 em menos de 1 s, sem login nem desafio |
| `robots.txt` | Libera tudo, menos login e as páginas de lances e habilitados |
| Regulamentos | Busca por termos como robô, automação e reprodução: nada encontrado. Não prova permissão |
| Lotes do Santander | 206 em `/vendedores/santander`, 48 por página (5 páginas) |
| Na lista | Número do lote, link, tipo, cidade, UF, lance, data e etiqueta "desocupado" |
| Só na página do lote | Endereço, valor alvo, avaliação, áreas, matrícula e cartório, ocupação, dívidas, pagamento |
| Matrícula | PDF aberto, link na página do lote (um caso conferido, 388 KB) |
| Edital | Um só para o leilão inteiro |

Os lotes de casa e apartamento lidos até agora usam o mesmo modelo de texto. Lance inicial e valor alvo guardam a mesma proporção neles (80%), o que é observação, não regra do site.

**O leilão ML35453 (12/01/2027), como exemplo.** Conta de 20% de entrada, 5% de comissão, 3% de ITBI, 1,5% de registro e R$ 6 mil de manutenção, sem reserva de dívidas. Valor alvo estimado por lance ÷ 0,8.

| Etapa | Lotes |
|---|---|
| No leilão | 192 |
| Casas e apartamentos no RS, PR, SP, MG e SC | 94 |
| Cabem em R$ 70 mil pelo lance inicial | 41 |
| Cabem em R$ 70 mil pelo valor alvo, e financiam | 28 |
| Destes, desocupados | 2 |

## Abordagens

| | Como | Prós e contras |
|---|---|---|
| **A (proposta)** | **Ler a lista do Santander no Mega e abrir só os lotes novos que interessam** | Leve e sem IA. Depende do HTML do site. |
| B | A extensão abre as páginas no Chrome | Não há desafio a vencer, e exigiria o PC ligado. |
| C | IA navegando no site | Cara, e inventa campo. Contraria o princípio do projeto. |

## Como funciona

### 1. Coleta

1. Uma vez por dia, lê as páginas da lista do Santander.
2. Descarta pelo que a lista já diz: estado e cidade fora da configuração, terreno, lance acima do preço máximo.
3. Abre a página só dos lotes que sobraram e são novos, ou que mudaram de lance ou de data. Espera 3 s entre pedidos, no máximo 100 lotes por rodada.
4. Bloqueio (3xx inesperado, 403, 429 ou desafio) para a rodada e vira aviso de saúde. Sem nova tentativa no mesmo dia.

No leilão de exemplo, isso dá no máximo 94 páginas na primeira vez (uns 5 minutos) e quase nada nos dias seguintes.

### 2. A lista do Mega não pode apagar a da Caixa

Hoje a coleta compara a lista nova com **todos os imóveis ativos do estado** (`imoveis_ativos(uf)` e `numeros_fora_da_lista(uf)`). Com duas fontes no mesmo estado, a coleta da Caixa marcaria todos os lotes do Mega como "saiu da lista", e vice-versa.

- `imoveis`, `historico_imoveis`, `coletas` e `versoes_csv` ganham `fonte` (`caixa`, padrão para o que já existe, ou `mega`). Toda comparação, aviso de saúde e "última coleta" passa a ser por fonte e estado.
- O número do lote do Mega entra com prefixo (`MEGA-132893`), para nunca colidir com o da Caixa.
- Falha no Mega não derruba a coleta da Caixa nem o e-mail. A proteção contra lista cortada também vale para ele.
- Lote que sai da lista **depois** da data do leilão é "leilão encerrado", não "saiu da lista".

### 3. O preço é o valor alvo

O lance inicial engana: a venda depende da aprovação do banco, e cada lote informa um valor alvo maior.

- `preco` recebe o **valor alvo**; o lance inicial fica guardado à parte e aparece na tela com esse nome.
- Sem valor alvo na página, vale o lance, com o aviso "o preço final pode ser maior". Nunca é estimado.
- Mudança de lance ou de valor alvo entra no histórico e conta como queda de preço.

### 4. Regras lidas da página, sem IA

| Dado | Regra |
|---|---|
| Ocupação | "OCUPADO" ou "DESOCUPADO" na descrição alimenta a regra `OCUPADO`, que já existe, agora **na etapa 1** |
| Financiamento | Casa ou apartamento, com financiamento na página, preço a partir de R$ 90 mil e pelo menos R$ 60 mil financiados |
| Crédito em risco | Ocupado e financiado: alerta "o banco pode negar o crédito" (o edital prevê isso) |
| IPTU e condomínio | Lê se o vendedor quita até o leilão (ver decisão 1) |
| Comissão | Percentual de leiloeiro da configuração |
| Venda condicional | Achado informativo: o banco pode recusar o lance |

Texto que o leitor não reconhece vira "não verificado", nunca um chute. Os valores de R$ 90 mil e R$ 60 mil vêm da página do lote: se ela disser outro número, vale o da página.

### 5. Privacidade

A descrição traz "Contribuinte: CPF". O CPF é removido **antes** de gravar, registrar em log ou mostrar, e o HTML bruto não é guardado. O texto original fica sempre a um clique, no link do lote.

### 6. Datas e avisos

- A data do leilão aparece na lista, no detalhe e no MCP.
- O e-mail diário traz os lotes novos que passaram e um lembrete 3 dias antes do leilão de cada lote **acompanhado**. Quem já tem o lembrete enviado não recebe de novo.

### 7. Onde roda

Na rodada diária que já existe (`ciclo`), uma vez por dia, antes da Caixa e do e-mail. Falta saber se o Mega aceita acesso vindo do GitHub: se recusar, a leitura passa para o PC, sem contornar. O registro público só diz se leu ou falhou: a contagem revelaria as preferências.

## Peso da IA

A IA não roda na rodada diária: só quando o autor chama `radar ia analisar`, no PC, com o modelo local, até 5 documentos por vez, e só para quem passou na etapa 1. Isso não muda. O Mega pesa pouco por quatro motivos:

- **Ocupação, dívidas e financiamento já vêm em texto.** O código lê; a IA não entra.
- **O edital não vai para a IA.** É um só para o leilão inteiro, e o que importa está na página do lote.
- **Sobra só a matrícula**, um documento por imóvel, lido uma vez e guardado. O arquivo é identificado pelo conteúdo: o mesmo PDF num leilão seguinte reaproveita a leitura.
- **A ocupação corta antes.** Com a regra `OCUPADO` ligada, o exemplo deixa **2** matrículas para ler. Desligada, 28, antes do filtro de cidade e de localização.

Não há gasto de token com o modelo local. O custo é tempo: cada documento leva minutos no PC do autor, com limite de 10 minutos por chamada ao modelo no exemplo de configuração.

## Decisões do autor

As três propostas foram aceitas em 01/01/2027.

1. **Reserva de dívidas.** Hoje o caixa separa 10% da avaliação. A página do Santander diz que o vendedor quita IPTU e condomínio até o leilão. **Proposta:** zerar essa reserva só quando a página do lote disser que o vendedor quita **os dois** (ou só o IPTU, em casa sem condomínio). Mantendo os 10%, os 28 do exemplo caem para uns 10 (estimativa). A da Caixa não muda.
2. **Ocupados.** **Proposta:** seguir a regra `OCUPADO` do perfil, como já é. Com ela ligada sobram poucos, mas sem despejo nem risco de crédito negado.
3. **Permissão.** Não achei proibição, mas também não há autorização escrita. Para uso pessoal e leve, a proposta é seguir. Se o Radar virar produto, pedir permissão antes passa a ser obrigatório.

## Etapas

Cada uma é entregue e testada sozinha, com o CI rodado no PC.

1. **Separar por fonte.** Migração com `fonte` e comparações por fonte. Nada muda para quem usa.
2. **Ler o Mega.** Leitor da lista e do lote, remoção do CPF, `radar coletar --fonte mega`.
3. **Funil.** Valor alvo, ocupação na etapa 1, financiamento e dívidas.
4. **Mostrar e avisar.** Página do Radar, MCP, e-mail e lembrete. Inclui a fila da extensão, que só visita a Caixa, e os textos que dizem "Caixa" para todo imóvel.
5. **Ligar na rodada diária.**

Antes da etapa 5, o autor testa as anteriores no PC. A migração é aplicada à mão no banco da nuvem **na hora do merge**: a rodada diária confere se banco e código estão na mesma versão e para se um deles estiver na frente.

## A confirmar durante a construção

- Se o Mega aceita acesso do GitHub Actions.
- Se o modelo do texto é igual em todos os lotes e em outro leilão. A etapa 2 começa lendo uma amostra de leilões diferentes.
- Se a matrícula é texto ou imagem (muda só o OCR).
- Se um imóvel não vendido volta com outro número de lote. Se voltar, matrícula e cartório servem para ligar os dois.
- Se o usuário só de leitura do MCP precisa de permissão nova.

## O que a construção mostrou

- A matrícula é imagem: precisa do OCR, como a da Caixa.
- Só havia um leilão no ar. Os 12 lotes dele que foram conferidos usam o mesmo modelo de texto; outro leilão ainda precisa ser conferido.
- Algumas páginas citam ação judicial. Citada, vira aviso; por conta do arrematante, conta como `GRAVAME`.
- O desconto é calculado sobre o valor alvo, que costuma ficar perto da avaliação: o `desconto_minimo` da configuração pode reprovar boa parte dos lotes.
- O usuário de leitura do MCP não precisa de permissão nova: nenhuma tabela nova.
- Continua sem resposta: se o Mega aceita o GitHub Actions, e se um imóvel não vendido volta com outro número.

## Testes

TDD, sem rede: páginas sintéticas, sem CPF nem dado real. Casos que não podem faltar:

- coleta da Caixa não tira lote do Mega da lista, e vice-versa;
- CPF nunca chega ao banco, ao log nem à tela;
- lote sem valor alvo, sem avaliação ou com texto desconhecido;
- "DESOCUPADO" não é lido como "OCUPADO";
- preço de R$ 89.999,99 e de R$ 90.000,00;
- lista cortada, bloqueio no meio da rodada e falha só no Mega;
- lembrete enviado uma vez só;
- leilão encerrado contra lote retirado antes da data.

## Como saber que deu certo

- Com a configuração do autor, os lotes do Mega que aparecem batem com uma conferência manual de 10 lotes: preço, ocupação, financiamento e data.
- A lista da Caixa continua com os mesmos imóveis antes e depois.
- A rodada diária cresce no máximo uns 5 minutos no primeiro dia e cerca de 1 minuto nos seguintes.
- O número de documentos lidos por IA não passa de um por imóvel aprovado.
