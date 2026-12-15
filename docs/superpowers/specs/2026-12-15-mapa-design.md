# Mapa dos imóveis — design

- **Data:** 15/12/2026
- **Status:** o que está marcado **(autor)** foi decidido pelo autor na conversa de 15/12/2026; o resto é **[proposta]**, decisão de quem escreveu a spec, e pode ser trocado.

## 1. Por que

A lista de Imóveis é uma tabela. Ela responde "quanto custa" e "quanto sobra", mas não "onde fica". Para quem compra imóvel de leilão, **a localização decide** e o autor quer **bater o olho e ver onde estão os imóveis, e quais deles valem**.

O Radar já guarda a coordenada de cada imóvel: ela sai do CNEFE (endereços do IBGE), na medição da nota de localização. Hoje, 881 dos 1291 imóveis têm ponto (531 achados pelo número, 230 pelo número vizinho, 120 só pela rua); 410 não foram achados. O mapa só **mostra** o que já existe; não mede nada novo.

## 2. Objetivos, não objetivos, antiobjetivos

**Objetivos**

1. Na tela Imóveis, uma **alternância "Tabela | Mapa"** **(autor deixou a escolha com quem escreve a spec)**. O mapa mostra um ponto por imóvel que tem coordenada.
2. **Sem pagar e sem chave:** nenhuma API paga, nenhum cartão, nenhuma cota **(autor)**. O Google Maps continua só no link "Google Maps ↗" do detalhe, que é grátis.
3. **Por padrão o mapa mostra todos** os imóveis com ponto; uma **chave "só os que passaram na etapa 1"** deixa só os que passaram **(autor)**.
4. Os **filtros da lista** (as abas Todos, Cabe no caixa, Red flag… e "só acompanhados") valem também para o mapa **(autor)**.
5. Quem não tem ponto **não entra no mapa**: fica numa lista ao lado, com o motivo, e cada item abre o detalhe **(autor)**.
6. Clicar num ponto mostra **preço e sobra**, com link para o detalhe **(autor)**.
7. Cores: **verde** para os melhores e as novidades, **vermelho** para red flag, **cinza** para o resto. O ponto achado **só pela rua** aparece **vazado**, para avisar que a posição é aproximada **(autor)**.

**Não objetivos**

- Mapa do Google, Street View, rotas, medir distância, desenhar áreas.
- Achar o endereço dos 410 que não foram achados (nada de geocodificar na internet): é outro trabalho, e mandaria endereços para um serviço de fora.
- Biblioteca de agrupamento (`markercluster`); ver 6.4.
- Lembrar a posição e o zoom do mapa ao voltar do detalhe **[proposta]**.
- Mapa no celular, modo escuro **[proposta]**.
- Mexer na tabela, no detalhe ou na nota de localização.

**Antiobjetivos** (falhou, mesmo que funcione)

- **Ponto inventado:** imóvel sem coordenada medida aparece num lugar qualquer (centro da cidade, do estado). Nunca.
- Ponto de **medição velha** (o endereço mudou depois): hoje o imóvel nesse caso fica sem nota, e então fica sem ponto também.
- Vermelho para algo que não é risco.
- A página decidir o que é "melhor", "novo" ou "passou": isso o servidor diz.
- Mandar dados dos imóveis (preço, número, endereço) para fora do computador. Só o **mapa de fundo** vem da internet.
- Depender de chave, conta ou cartão.

## 3. Restrições

- Do `AGENTS.md`: a página não calcula regra de negócio, dinheiro chega como texto, vermelho só para risco, TDD no backend e no frontend, `core` sem framework, banco ou HTTP, sem dado inventado, rodapé "estudo e triagem" em todas as telas (a moldura já faz isso).
- A extensão não carrega script de fora: o Leaflet entra pelo `npm` e vai dentro do `dist/`.
- O mapa de fundo é o do OpenStreetMap: grátis para uso leve e pessoal, **com o crédito "© OpenStreetMap contributors" visível no canto**. A política de tiles do OSM pede identificação do aplicativo (Referer ou User-Agent): ver o risco em 7.
- Vale a atribuição já usada em `ATRIBUICAO_MAPAS` no backend para os dados de localização; o crédito do mapa de fundo é à parte.

## 4. Abordagens

**A. Como entregar as coordenadas**

1. **Dentro de `GET /imoveis`:** cada item ganha `ponto` (latitude e longitude, ou `null`) e `precisao_ponto`. **Escolhida.** O mapa usa a mesma lista e os mesmos filtros que a tabela, sem outra chamada e sem divergir.
2. **Rota própria `GET /imoveis/mapa`:** separada, mais enxuta. Descartada: teria que repetir os filtros no servidor e poderia divergir da tabela.

**B. Como mostrar a alternância**

1. **Alternância dentro da lista.** **Escolhida:** os filtros e a lista já moram em `Lista.tsx`; o mapa só troca a visão.
2. **Aba nova ao lado de Imóveis:** descartada. Teria filtros próprios, que podem divergir dos da tabela.

**C. Pontos que caem no mesmo lugar** (vários imóveis no mesmo prédio ou na mesma rua, "só pela rua")

1. **Juntar os pontos de mesma coordenada num só, com o número de imóveis** e, no clique, a lista deles. **Escolhida** **[proposta]**: resolve o empilhamento exato sem biblioteca nova.
2. Biblioteca de agrupamento (`markercluster`): resolve também os pontos vizinhos, mas é mais uma dependência. Fica para depois, se a proposta 1 não bastar.
3. Não tratar: o clique escolheria só o de cima e os outros ficariam escondidos. Descartada (esconde dado).

**D. Mapa de fundo**

1. **OpenStreetMap com Leaflet.** **Escolhida** **(autor sugeriu)**.
2. Outro provedor grátis de mapa: só se o teste do risco (7) mostrar que o OSM recusa a página da extensão.

## 5. O que muda no servidor

- **`GET /imoveis`** (e os itens que usam `ImovelSaida`: `POST /inicio`): cada item ganha
  - `ponto`: `{ lat, lon }` ou `null`;
  - `precisao_ponto`: `"numero"`, `"numero_vizinho"`, `"rua"` ou `null`;
  - `motivo_sem_ponto`: `null` quando há ponto; senão `"nao_achado"` (a medição não achou o endereço, o que inclui imóvel de estado sem mapa) ou `"nao_medido"` (nunca medido, ou medido para outro endereço: o `localizar` ainda não rodou). A página só traduz para texto: "endereço não achado no mapa" e "ainda sem medição de localização" **[decisão de quem escreveu a spec, depois da revisão]**;
  - `passou_na_etapa1`: booleano (o detalhe já tem; a lista ainda não). A página **não deduz** isso de `estado` nem de `motivos` **[proposta]**.
- **De onde vem o ponto:** a medição gravada (`medicoes_localizacao`) que já passa pela checagem do hash do endereço em `dados_de_localizacao`. Ponto só sai de medição válida e achada; `nao_achado` e medição de outro endereço dão `null`. Onde o ponto entra no modelo (por exemplo, um campo `ponto` em `AvaliacaoLocalizacao`) é decisão do construtor, desde que o `core` continue sem banco nem HTTP.
- **Sem mapa de outro estado:** imóvel de outro estado já fica "não achado"; continua assim e cai na lista dos sem ponto.
- **A cópia do IPEA:** se o endereço veio da cópia do IPEA (precisão reduzida, `enderecos_reserva`), o ponto pode ser o da quadra. O popup repete o texto de precisão que a API já dá no detalhe (`texto_precisao`). O ponto continua cheio ou vazado pela precisão; o aviso fica no texto **[proposta]**.
- Nenhuma tabela nova, nenhuma migração, nenhuma coleta nova.

## 6. O que muda na página do Radar

### 6.1 A alternância

- No alto da seção "Todos os imóveis", ao lado das abas de estado: **"Tabela | Mapa"**. O padrão é a tabela.
- A visão escolhida vai na **URL** (por exemplo `#/?ver=mapa`), para que voltar do detalhe volte ao mapa e não à tabela **[proposta]**.
- No mapa, o bloco de destaques do topo da tela fica escondido, para dar espaço **[proposta]**.

### 6.2 O mapa

- Leaflet com mapa de fundo do OSM, centrado de modo que caibam todos os pontos mostrados (`fitBounds`); se não há ponto nenhum, a mensagem "Nenhum imóvel com ponto no mapa aqui." e a lista dos sem ponto.
- Pontos desenhados como **círculos do próprio Leaflet** (nada de imagem de marcador), em **canvas**, para 1291 pontos andarem leve.
- Crédito do OpenStreetMap no canto, sempre visível.

### 6.3 Cores e formas **(autor)** com meu detalhamento **[proposta]**

| Imóvel | Aparência |
|---|---|
| Passou na etapa 1 e sem red flag (aqui entram "os melhores" e as novidades) | verde (`--marca`) |
| Red flag | vermelho (risco) |
| O resto (não passou, não verificado…) | cinza |
| Achado só pela rua | o mesmo, mas **vazado** (contorno sem preenchimento) |

- Quem manda no "verde" é o servidor (`passou_na_etapa1` e `red_flags`); a página só combina. **[decisão de quem escreveu a spec, depois da revisão]** Não existe uma regra separada de "os melhores": quem passou na etapa 1 sem red flag já é a oportunidade, e as novidades são sempre escolhidas entre quem passou (spec do visual, 6.2), então já caem no verde. Uma novidade que ao mesmo tempo é red flag fica **vermelha**: risco antes de entusiasmo. `GET /imoveis` já preenche `novidade` (a mesma regra da tela inicial), mas o mapa **não depende dela** para a cor.
- O popup mostra o selo "novo" ou "caiu X%" quando o item tem `novidade`, com o que a lista já devolve.
- O vermelho nunca aparece no mapa fora de red flag.
- Uma legenda pequena com as três cores e o ponto vazado.

### 6.4 Pontos de mesma coordenada

Pontos com a **mesma coordenada** (arredondada a 5 casas, uns 1 m) viram **um** círculo com o número de imóveis. A cor segue o mais forte do grupo (vermelho antes de verde, verde antes de cinza). O círculo só fica **vazado** se **todos** do grupo foram achados só pela rua; se algum foi achado pelo número ou pelo número vizinho, fica cheio, e o balão de cada imóvel diz a precisão dele. O clique abre uma lista dos imóveis do grupo, cada um com preço, sobra e link para o detalhe.

### 6.5 O clique

Clicar num ponto abre um balão com: cidade e bairro, **preço** (com o rótulo "lance mínimo" ou "preço"), **sobra**, o texto de precisão do endereço quando for aproximado ("só pela rua", "número vizinho") e o link para o detalhe. A formatação reaproveita `Preco` e `Sobra` que já existem em `componentes.tsx`.

### 6.6 A chave "só os que passaram na etapa 1"

- Uma `Switch` (como a de "só acompanhados"), **desligada por padrão** **(autor)**: o padrão mostra todos.
- Ligada, tira do mapa e da lista dos sem ponto os que não passaram (`passou_na_etapa1` falso). Vale só para o mapa, não para a tabela.
- Fica ao lado do rótulo da legenda, só na visão do mapa.

### 6.7 Os sem ponto

Ao lado do mapa (embaixo, em tela estreita), uma lista "Sem ponto no mapa (N)" com cidade, bairro, número do imóvel (link para o detalhe) e o motivo. Quem diz o motivo é o servidor (`motivo_sem_ponto`, ver seção 5), nunca a página. É a lista dos que **não** foram marcados; nunca com ponto inventado **(autor)**. Os filtros e a chave também valem aqui.

## 7. Riscos

1. **O OSM pode recusar a página da extensão.** Uma página `chrome-extension://` pode pedir o mapa sem o `Referer` que a política do OSM exige, e o mapa viria em branco ou com o aviso de bloqueio. **O primeiro passo do plano é um teste disso, antes de qualquer outra coisa.** Se falhar, o construtor **segue sozinho** trocando o endereço do mapa de fundo por outro provedor grátis que aceite a página (D2), com o crédito dele no canto. Só se **nenhum** serviço grátis aceitar a página é que a decisão volta ao autor: aí a saída seria o servidor do Radar repassar os pedaços do mapa (rota nova, cache e limite próprios, mais permissão no manifesto), que muda o tamanho do trabalho e não se faz sem o aval dele **[decisão de quem escreveu a spec, depois da revisão]**.
2. **Política de uso:** o OSM aceita uso pessoal leve. O mapa não pré-carrega nem baixa em massa; usa o cache do navegador.
3. **Privacidade:** o navegador pede ao OSM os pedaços de mapa da área vista, então o OSM sabe a região, o zoom e o IP. **Nenhum dado de imóvel** vai junto.
4. **Os testes não podem depender da internet:** o teste ponta a ponta (`npm run test:e2e`) troca o mapa de fundo por um quadrado liso. Os testes de tela rodam em jsdom, onde o Leaflet funciona só em parte: a lógica (agrupar, cor, filtrar) fica em funções puras testadas em Node, e a tela ganha um teste de fumaça.

## 8. Testes **[proposta]**

- **Backend:** `ponto` e `precisao_ponto` na lista: achado pelo número, pelo número vizinho, só pela rua, não achado, medição de outro endereço (sem ponto), e item de outro estado. `passou_na_etapa1` na lista.
- **Frontend (funções puras):** agrupar por coordenada, a cor do grupo (vermelho vence verde vence cinza), o preenchimento (vazado só pela rua), os sem ponto e o motivo, a chave.
- **Frontend (tela):** alternar Tabela/Mapa e o `ver` na URL, a chave, o clique abrindo o balão, a lista dos sem ponto.
- **Ponta a ponta:** o mapa abre e mostra os pontos com o fundo liso.

## 9. O que fica para o construtor

- Nome exato dos campos novos, onde o ponto entra no `core`, o formato do `ver` na URL.
- Escolha da versão do Leaflet e como importar o CSS dele no Vite.
- O texto exato dos balões e da legenda, no tom do resto da página.
- Se `POST /inicio` precisa do ponto (ele usa o mesmo `ImovelSaida`): se for custo zero, entra; se não, fica `null` ali.

## 10. Mudança no `AGENTS.md`

Acrescentar: o mapa usa Leaflet com o OpenStreetMap (sem Google e sem chave); o ponto só vem da medição de localização e nunca é inventado; a regra de cor do mapa é a do servidor.
