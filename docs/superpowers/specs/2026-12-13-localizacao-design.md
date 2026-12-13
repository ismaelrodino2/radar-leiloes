# Localização do imóvel: design

- **Data:** 13/12/2026
- **Status:** aprovado pelo autor em 13/12/2026
- **Parte de:** [design do produto](2026-12-12-radar-leiloes-design.md) (seções 8 e 10). Parte da branch `feat/plan-10-ai-langgraph`.
- **Entrada:** conversa de brainstorming de 13/12/2026 e a conferência das fontes de mapa feita no mesmo dia (seção 5).

Como na spec do produto, **[decisão do autor]** marca o que o autor decidiu na conversa e **[proposta]** marca o que foi preenchido no design e pode ser corrigido.

## 1. Intenção

Muitos imóveis passam no funil, mas ficam em lugares onde o autor nunca compraria para reformar e revender: em vila, em área que alaga, num lugar deserto ou longe de tudo. Hoje ele só descobre isso abrindo cada imóvel no Google Maps. O objetivo é **parar de perder tempo com imóvel em lugar ruim**, sem precisar dar instruções a cada vez.

Ele julga um lugar por quatro coisas: a aparência da rua (se "tem cara de vila"), a vizinhança (uma rua bonita perde valor perto de uma vila), a enchente de maio de 2024 e a proximidade de um aglomerado de comércio (centro, shopping, restaurantes, academias). Nada disso é sim ou não. O Menino Deus, em Porto Alegre, alagou em 2024 e continua valorizado, porque tem renda alta e muito comércio perto **[decisão do autor]**.

Cidade pequena não quer dizer ruim. Algumas cidades são procuradas: "as pessoas querem ir pra lá", e o imóvel é valorizado. Gramado (turismo) e Santa Cruz do Sul (organizada, com universidade) são os exemplos no RS, e Campos do Jordão e Poços de Caldas fora dele. O autor não sabe dizer se é pelo turismo, pela segurança, pela universidade ou pela infraestrutura, só que a procura existe **[decisão do autor]**.

O bairro não basta. Em Porto Alegre, a Av. Farrapos (ruim), a Av. Cristóvão Colombo (boa) e a Av. Independência (muito boa) ficam a poucas quadras uma da outra **[decisão do autor]**.

O produto pode virar SaaS. Por isso **o radar tem que funcionar sem o usuário montar lista nenhuma** **[decisão do autor]**.

## 2. Objetivos, não objetivos e anti-objetivos

**Objetivos**
- Uma **nota de localização** por imóvel, calculada só com mapas públicos, que funciona sem nenhuma configuração.
- A nota aparece **aberta** no detalhe do imóvel: cada sinal com o número medido e quanto ele somou ou tirou.
- Um botão **"ver no Google Maps"** em cada imóvel, para o usuário julgar a aparência em segundos.
- Um botão **"nunca mais este bairro"** e outro **"nunca mais esta cidade"**: a lista pessoal se monta sozinha, com um clique, quando o usuário vê um lugar ruim.
- Dois switches no funil, no mesmo modelo das regras que já existem.
- Tudo roda local, sem consultar serviço externo a cada imóvel. Os mapas são baixados de tempos em tempos por um comando.

**Não objetivos (fica para depois)**
- Rota a pé de verdade (motor de rotas). A primeira versão usa distância em linha reta (seção 6.2) **[decisão do autor]**.
- Criminalidade. A SSP-RS só publica por município, sem licença declarada. Violência sozinha também engana: o centro tem muito crime e é onde todo mundo quer morar **[decisão do autor]**.
- Preço do m² pelo ITBI de Porto Alegre. A fonte existe e tem licença CC BY, mas só cobre uma cidade.
- Níveis "só com ressalva" e "ok" na lista pessoal. Por enquanto existe só "nunca".
- Geocodificação por serviço online (Nominatim) para os endereços que a base local não achar.
- Outros estados além do RS. As fontes do IBGE são nacionais, então o sinal de cidade procurada já serve para o dia em que o radar sair do RS.

**Anti-objetivos (seria fracasso mesmo funcionando)**
- **IA julgando lugar.** Um modelo "achando" algo sobre um bairro inventa dado, e o `AGENTS.md` proíbe isso. IA olhando foto de rua é cara, lenta no PC só com CPU, e o Google limita o uso das imagens do Street View **[decisão do autor]**.
- **Esconder imóvel por falta de dado.** Na dúvida, o radar mostra o imóvel: esconder um imóvel bom é pior do que mostrar um ruim **[decisão do autor]**.
- **Nota sem o porquê.** Um número solto, sem a decomposição, não ajuda a decidir.
- **Lista pronta de "bairros ruins"** feita pelo projeto. Seria opinião nossa apresentada como dado.
- **Versionar a lista pessoal ou os lugares de referência.** O repositório é público.

## 3. Restrições

- O `core` não importa banco, HTTP, mapas nem bibliotecas de geometria. Ele recebe os **números já medidos** e calcula a nota. Todo o I/O de mapas fica em `adapters`.
- O funil continua determinístico. A IA não participa desta parte.
- Nunca inventar dado: cada sinal mostra o número da fonte, com a fonte e o ano. Sem dado, o sinal aparece como "não verificado", e nunca como zero.
- A lista pessoal ("nunca") fica no banco. Nunca em `backend/preferencias.toml`, que é versionado. Os limites e os pesos da nota não são pessoais e podem ter padrão no TOML **[proposta]**.
- Downloads com User-Agent identificável e intervalo entre arquivos. Os arquivos ficam em `dados/mapas/`, que o git ignora.
- Toda tela que mostra a nota leva o aviso "estudo e triagem, não assessoria jurídica nem financeira" e as atribuições das fontes (seção 5).
- O Windows deste PC bloqueia `.exe` e DLL sem assinatura (já aconteceu com o psycopg). Evitar bibliotecas de geometria com DLL própria rodando no Windows (seção 6.1).

## 4. Abordagens consideradas

| | Abordagem | A favor | Contra |
|---|---|---|---|
| **A** | Tudo local, com distância em linha reta | simples; sem internet na hora de rodar; sem limite de consultas; serve para o SaaS (o 1 GB fica no servidor) | erra o tempo a pé quando um rio, um morro ou a freeway obriga a dar a volta |
| B | Igual à A, mais um motor de rota a pé local (OSRM ou GraphHopper) | tempo a pé certo | mais um programa; o `osrm-bindings` traz DLL, que o Windows daqui pode bloquear; GraphHopper exige Java 25 |
| C | Serviços online (Nominatim, OpenRouteService, Overpass) | não baixa nada | o Nominatim limita script diário a 4 consultas por minuto (300 imóveis levam mais de 1 h); Overpass desencoraja uso por aplicação; dependência externa; não serve para o SaaS |

**Escolhida: A** **[decisão do autor]**. A B pode substituir a medida de distância depois, sem mexer no resto (o `core` só recebe números). A C foi descartada.

## 5. Fontes (conferidas em 13/12/2026)

| Sinal | Fonte | Arquivo | Licença | Observação |
|---|---|---|---|---|
| Achar o endereço no mapa | IBGE, CNEFE 2022 (Cadastro Nacional de Endereços para Fins Estatísticos) | `43_RS.zip` (CSV, 236 MB), de 20/05/2024 | **a conferir à mão** (o site do IBGE bloqueou a leitura automática; o costume é uso livre citando a fonte) | tem `LATITUDE`, `LONGITUDE` e `NV_GEO_COORD` (precisão), logradouro, número, complementos, setor. Retrato de 2022 |
| Renda | IBGE, Censo 2022, renda do responsável por setor censitário | `Agregados_por_setores_renda_responsavel_BR_20260508_csv.zip` (8,9 MB), de 08/05/2026 | a conferir à mão | renda média e mediana por setor |
| Lugar deserto, setores | IBGE, malha de setores 2022 com atributos | `RS_setores_CD2022.gpkg` (55 MB), de 13/11/2024 | a conferir à mão | `SITUACAO` (urbana/rural), `CD_SITUACAO`, `CD_TIPO` (marca favela), população e área |
| Vila | IBGE, Favelas e Comunidades Urbanas 2022 | `poligonos_FCUs_shp.zip` (8,7 MB) e `FCUs_nao_setorizadas_shp_20260410.zip` (0,5 MB) | a conferir à mão | o segundo arquivo traz as favelas pequenas, que a malha de setores perde |
| Enchente de 2024 | IPH/UFRGS, cheias da Região Hidrográfica do Guaíba, v1.4 (Zenodo, DOI 10.5281/zenodo.12593168) | `cheias_rhguaiba_2024_db_v14.gpkg` (~218 MB), de 08/01/2025 | **CC BY 4.0** | cobre Porto Alegre, a região metropolitana, Canoas, Eldorado do Sul e os vales do Taquari, Caí, Pardo, Sinos e Gravataí. **Não** cobre o sul do estado |
| Cidade procurada | IBGE, população por município nos Censos 2010 e 2022, e domicílios de uso ocasional (casa de veraneio ou de fim de semana) no Censo 2022 | tabelas do SIDRA ou agregados por município | a conferir à mão | **existência e formato não conferidos na pesquisa de 13/12**: conferir antes do plano 1. Dado nacional, serve para outros estados no futuro |
| Comércio | OpenStreetMap, extrato Sul da Geofabrik | `sul-latest.osm.pbf` (416 MB, PR+SC+RS), atualizado todo dia | **ODbL** (atribuição; base derivada com a mesma licença) | a completude do OSM no RS não foi medida: zero comércio quer dizer "nada no OSM", não "nada existe" |

Ficaram de fora: a mancha consolidada da SPGG-RS (cobre o estado todo, mas sem licença declarada; entra só se a licença for confirmada), o Copernicus EMSN194 (repete Porto Alegre e Canoas), o Copernicus EMSR720 (só a serra), a SSP-RS (por município) e o ITBI de Porto Alegre (seção 2). O relatório completo da conferência, com URLs, ficou nas notas da sessão e não é versionado.

**Atribuição na tela** **[proposta]:** "Mapas: © colaboradores do OpenStreetMap (ODbL); IBGE, Censo 2022; IPH/UFRGS (CC BY 4.0)."

**Antes de vender (SaaS):** confirmar à mão a licença dos dados do IBGE. Isso não bloqueia o uso pessoal.

## 6. Como funciona

### 6.1 Onde ficam os mapas **[proposta]**

Os mapas vão para o **PostGIS**, trocando a imagem `postgres:18` do `compose.yaml` e do CI por uma imagem PostGIS da mesma versão do Postgres. Os motivos:
- as consultas de distância e de "ponto dentro de polígono" rodam no banco, sem biblioteca de geometria com DLL no Windows (shapely, GDAL e pyogrio trazem DLLs próprias);
- o banco já roda em Docker, e os testes de banco já precisam dele;
- no SaaS, o servidor é o mesmo.

A conversão dos arquivos (gpkg, shp e pbf) para o banco roda **dentro de containers** (por exemplo, `ogr2ogr` de uma imagem do GDAL e `osmium` para filtrar o pbf), nunca no Windows. As tabelas de mapa ficam separadas das tabelas do radar (um schema próprio, `mapas`), com a data e a versão de cada fonte.

### 6.2 Comandos **[proposta]**

- `radar mapas baixar`: baixa os arquivos da seção 5 para `dados/mapas/`, com User-Agent identificável, um arquivo por vez, e pula o que já está baixado e não mudou. O CNEFE, o Censo e a mancha são fixos: são baixados uma vez. O extrato do OSM é atualizado no máximo uma vez por mês.
- `radar mapas carregar`: carrega os arquivos no schema `mapas` e recorta o RS.
- `radar localizar [--todos]`: mede os sinais dos imóveis que ainda não foram medidos, ou cujo endereço mudou, e grava os números no banco. O `coletar` chama este comando no fim, como já faz com as matrículas. Ele mede **todos os imóveis do CSV** (cerca de 1.300), não só os que passam na etapa 1: é consulta local e leva segundos, e assim mudar as preferências não pede uma nova medição.
- `radar mapas calibrar [--arquivo CAMINHO]`: lê os lugares de referência do usuário (seção 6.6) e imprime os sinais e a nota de cada um.

### 6.3 Achar o endereço (geocodificação)

O CSV traz cidade, bairro e um endereço como `RUA DOM PEDRITO, N. 117, PARTE LT 09 CHACARA 02 QD 31`. Não traz CEP nem coordenada. 82 dos 1.291 imóveis de 11/12/2026 vinham sem número (`N. SN`).

1. Separar do endereço o tipo de logradouro, o nome e o número. Os complementos (apto, bloco, lote, quadra) não entram na busca.
2. Normalizar com o mesmo `normalizar_texto` do projeto (sem acento e em maiúsculas), juntando título e nome do logradouro do CNEFE.
3. Procurar no CNEFE, no mesmo município (código IBGE), e guardar a **precisão** alcançada:

| Precisão | Como | Mede a nota? |
|---|---|---|
| Número | logradouro e número batem | sim |
| Número vizinho | logradouro bate e há um número com diferença de até 100 na numeração (no Brasil, a numeração costuma seguir os metros), do mesmo lado da rua **[proposta]** | sim, com "aprox." |
| Rua | logradouro bate, sem número; ponto médio dos endereços dessa rua **no bairro do CSV**. Só vale se esses endereços couberem num raio de 300 m **[proposta]** | sim, com "aprox. pela rua" |
| Não achado | nenhum dos anteriores, ou rua comprida demais | **não**: "não verificado (endereço não achado no mapa)" |

Nunca descer para o nível do bairro: o bairro é grande demais para dizer se o imóvel está perto de uma vila. O resultado fica guardado por imóvel e só é refeito quando o endereço muda ou o CNEFE é recarregado.

### 6.4 Sinais medidos

Cada sinal vira uma **faixa**, e cada faixa vale pontos (de −3 a +2). A nota é a soma dos pontos. Os números abaixo são o padrão **[proposta]**, e os finais saem da calibração (seção 6.6).

**O que o usuário pode mudar** **[proposta]:** o limite da nota e os **pontos** de cada faixa. Os pontos dizem quanto cada coisa importa para ele (por exemplo, a enchente pode passar a valer 0). Os **cortes** das faixas (100 m, 300 m, 1,5 da mediana etc.) são medida, não gosto: ficam fixos depois da calibração e não aparecem nas Configurações.

| Sinal | O que mede | Faixas padrão | Sem dado |
|---|---|---|---|
| **Comércio a pé** | quantos lugares de comércio e serviço existem a até 1.000 m em linha reta (≈ 15 min a pé) **[decisão do autor: "aglomerado"]**: lojas (`shop=*`), restaurantes, cafés, bares, lanchonetes, farmácias, bancos, academias (`leisure=fitness_centre`) e shoppings (`shop=mall`, que vale 10) | ≥ 100: **+2** · 30 a 99: **+1** · 10 a 29: **0** · 1 a 9: **−1** · 0: **−1** ("nada no OSM") | — (o OSM cobre o RS todo) |
| **Renda do setor** | renda média do responsável no setor do imóvel, dividida pela mediana dos setores do mesmo município. Comparar dentro da cidade faz Gramado e Bagé serem medidos pela régua deles | ≥ 1,5: **+2** · 1,1 a 1,5: **+1** · 0,8 a 1,1: **0** · 0,5 a 0,8: **−1** · < 0,5: **−2** | setor sem renda publicada (sigilo): não verificado |
| **Vila** | distância até o polígono de favela ou comunidade urbana mais próximo (IBGE 2022) | dentro: **−3** · até 100 m: **−2** · 100 a 300 m: **−1** · mais longe: **0** | — |
| **Enchente de 2024** | ponto dentro da área inundada observada em maio de 2024 (IPH/UFRGS) | dentro: **−1** · fora: **0** | cidade fora da cobertura do mapa: "sem mapa de enchente para esta cidade", vale 0 e aparece escrito |
| **Lugar deserto** | situação do setor no Censo 2022 | rural: **−2** · urbano: **0** | — |
| **Cidade procurada** | vale para a cidade inteira. Mede o efeito, e não a causa que o autor não sabe explicar, com três critérios: **gente chegando** (crescimento da população de 2010 a 2022, comparado com o do RS), **casa de veraneio** (parte dos domicílios que é de uso ocasional) e **cidade de renda alta** (renda média dos responsáveis no município, comparada com a do RS; sai do mesmo arquivo de renda por setor, sem fonte nova) | **+1** se a cidade cumpre um dos três critérios; **+2** se cumpre dois ou mais; **0** nos outros casos. Os cortes (por exemplo, as 10% de cima) saem da calibração | dado não carregado: não verificado |

**Nota de localização** = soma das faixas. Exemplos com os padrões, só para mostrar o degradê (não são medições):
- uma rua no Menino Deus que alagou, com renda alta e muito comércio: −1 + 2 + 2 = **+3**;
- uma rua perto da Farrapos que alagou, a 80 m de uma vila, com renda baixa e algum comércio: −1 − 2 − 1 + 1 = **−3**;
- uma rua perto do centro de Gramado, cidade que cresceu e tem muita casa de veraneio: o sinal de cidade procurada soma até +2. Mas uma vila em Gramado continua perdendo pontos pela vila.

O sinal de cidade procurada nunca tira ponto: cidade parada não é cidade ruim.

**Limite padrão** **[proposta]:** nota **≤ −2** é localização fraca.

Se a renda não tem dado, a nota é calculada com os outros sinais e marcada "nota parcial". Se o endereço não foi achado (6.3), não há nota.

### 6.5 Regras no funil

Duas regras novas, no mesmo modelo de switch da seção 8.3 da spec do produto (ligada tira o imóvel do funil; desligada deixa o achado visível como alerta). As duas rodam na **etapa 1**, porque os dados já estão no banco.

| Regra | Quando acha | Fonte do achado | Conservador | Equilibrado | Agressivo |
|---|---|---|---|---|---|
| `lugar_evitado`: cidade ou bairro marcado "nunca" pelo usuário | a cidade do imóvel, ou o par cidade + bairro, está na lista (comparação normalizada) | anotação sua | ligada | ligada | ligada |
| `localizacao_fraca`: nota abaixo do limite | nota ≤ limite | mapas públicos (nova `Fonte`) | desligada | desligada | desligada |

- `lugar_evitado` vem ligada em todos os perfis: a lista é escolha explícita do usuário, não apetite de risco **[proposta]**.
- `localizacao_fraca` vem **desligada** em todos os perfis: na dúvida, o radar mostra **[decisão do autor]**. Desligada, ela marca o imóvel com o alerta vermelho "localização fraca" e o imóvel continua na lista.
- Sem nota (endereço não achado), a regra dá **"não verificado"**, nunca "achou". O imóvel nunca é reprovado por falta de dado.
- **Nota parcial ou medida aproximada** **[proposta, seguindo "na dúvida, mostra"]:** a regra só dá "achou" quando a nota é completa e o endereço foi achado pelo número ou pelo número vizinho. Se a nota é parcial (falta a renda) ou o endereço foi achado só pela rua, uma nota fraca dá **"não verificado"**, com a nota "localização fraca, medida aproximada". Assim, mesmo com o switch ligado, só sai do funil o imóvel com medição completa e precisa.
- Mudar limites, pesos ou a lista recalcula os estados sem nova coleta nem nova medição, como já acontece com as preferências.

### 6.6 Calibração com lugares de referência **[proposta]**

Os limites da seção 6.4 são chute educado. Antes de ligar a nota na tela, o autor escreve de 6 a 10 endereços que ele conhece em `dados/localizacao/referencias.toml`, fora do git, porque são pessoais. Cada endereço vai com o que ele acha do lugar: `bom`, `medio` ou `ruim`. Por exemplo: um no Menino Deus, um na Farrapos, um na Cristóvão Colombo, um na Independência, um na Restinga, um no centro de Viamão, um em Gramado e um em Santa Cruz do Sul (cidades procuradas).

O `radar mapas calibrar` mostra os sinais e a nota de cada um. **Critério de pronto:** todo `bom` tem nota maior que todo `ruim`, e nenhum `bom` fica abaixo do limite. Se não bater, o autor ajusta os limites, e os números finais viram o padrão. O arquivo de exemplo versionado (`referencias.exemplo.toml`) usa endereços públicos neutros, como a prefeitura e a praça central.

Até a calibração, toda nota mostrada (detalhe, lista e e-mail) vem com o aviso "Nota provisória, ainda não calibrada." **[decisão do autor, 13/12/2026]**.

Isto é o primeiro teste de verdade da ideia: se a renda e a distância da vila não separarem a Farrapos da Cristóvão, o design volta para discussão antes de qualquer tela.

### 6.7 Na página do Radar

**Detalhe do imóvel** **[proposta]**:

```
Localização: nota −3, localização fraca                [ver no Google Maps]
  Vila a 80 m (IBGE 2022)                              −2
  Alagou em maio de 2024 (IPH/UFRGS)                   −1
  Renda do setor: 0,7 da mediana da cidade (IBGE 2022) −1
  42 comércios a até 1 km (OpenStreetMap)              +1
  Setor urbano                                          0
  Endereço achado pelo número.
  [nunca mais este bairro]   [nunca mais esta cidade]
Mapas: © OpenStreetMap (ODbL); IBGE, Censo 2022; IPH/UFRGS (CC BY 4.0).
Estudo e triagem, não assessoria jurídica nem financeira.
```

- **"ver no Google Maps"** abre `https://www.google.com/maps/search/?api=1&query=<endereço, bairro, cidade, RS>` numa aba nova. É só um link: o radar não lê nada do Google. Vale também para imóvel não verificado, que é justamente quando mais ajuda.
- **"nunca mais..."** grava na lista e recalcula na hora. Um toast curto diz o que foi feito e oferece "desfazer".
- **Lista:** a nota aparece numa coluna. O alerta vermelho só aparece quando a nota é fraca: vermelho só para risco, como manda o `AGENTS.md`.

**Configurações** **[proposta]**:
- os dois switches novos, junto dos outros;
- "Lugares que você evita": a lista, com "remover" em cada linha;
- "Nota de localização": o limite e as faixas de cada sinal, com o contador ao vivo de quantos imóveis passam, como já existe.

**E-mail diário:** a nota e o alerta "localização fraca" aparecem junto dos outros alertas do imóvel.

## 7. Dados

- **Medição por imóvel** (tabela nova): número do imóvel, hash do endereço medido, precisão, coordenada, cada sinal (número medido e faixa, ou nulo = não verificado), a versão dos mapas usada e a data. Os números ficam guardados, e as faixas e a nota são recalculadas no `core` a cada leitura, para que mudar um limite não exija medir de novo.
- **Lugares evitados** (tabela nova): cidade, bairro (nulo = a cidade inteira), data. Pertence ao usuário. No SaaS, ganha a coluna do dono.
- **Parâmetros da nota:** colunas novas na `configuracao` (o limite e os pontos de cada faixa; os cortes das faixas ficam no código, como constantes calibradas). O `configurar` importa os padrões do TOML. A lista de lugares evitados **nunca** passa pelo TOML.
- **Mapas:** schema `mapas` no PostGIS, uma tabela por fonte, mais uma tabela com a versão e a data de cada fonte carregada.

## 8. Encaixe no código **[proposta]**

- `core/localizacao.py`: `PrecisaoEndereco`, `SinaisLocalizacao` (só números e nulos), `ParametrosLocalizacao` (limites e faixas) e `avaliar_localizacao(sinais, parametros)`, que devolve a nota, as parcelas e se é fraca. É puro e todo testado com números.
- `core/regras.py`: `Regra.LUGAR_EVITADO` e `Regra.LOCALIZACAO_FRACA`, com os perfis da seção 6.5.
- `core/achados.py`: `Fonte.MAPAS = "mapas públicos"`.
- `core/funil.py`: `aplicar_etapa1` recebe as medições e a lista de lugares evitados, do mesmo jeito que hoje recebe `status_matricula`.
- `adapters/mapas/`: download, carga (chamando os containers), geocodificação e as consultas espaciais. Testes de banco com geometrias sintéticas e minúsculas, nunca com os arquivos reais.
- `servicos/localizacao.py`: orquestra o `localizar` e é chamado pelo `coletar`.
- `api`: `POST` e `DELETE` para lugares evitados; a nota e as parcelas no detalhe e na lista; os parâmetros em `/configuracao`.
- A extensão só mostra o que a API devolve. Nenhuma faixa é calculada no TypeScript.
- O MCP, que só lê, pode mostrar a nota. A lista de lugares evitados também pode ser lida por ele, porque roda só local.

## 9. Ordem sugerida dos planos **[proposta]**

1. **Mapas e medição:** PostGIS, `mapas baixar/carregar`, geocodificação, sinais, `localizar`, `core/localizacao.py` (o `calibrar` precisa dele) e `mapas calibrar`. Termina com a calibração feita pelo autor (6.6). **Se a calibração falhar, os planos 2 e 3 esperam uma nova conversa.**
2. **Nota no funil:** as duas regras, as tabelas e a API.
3. **Tela:** detalhe, botões "Google Maps" e "nunca mais", Configurações e e-mail.

O botão "ver no Google Maps" e o "nunca mais" não dependem dos mapas. Se o autor quiser ganho rápido, eles podem vir antes do plano 1.

## 10. Deixado para quem constrói

- A imagem PostGIS exata para Postgres 18 e a do GDAL e do osmium, e se o CI usa a mesma.
- Qual camada do gpkg da UFRGS representa a área inundada máxima observada (o arquivo tem manchas de 06/05 e 08/05, área afetada e simulação). Usar a observada, não a simulada.
- Os nomes exatos dos campos do CSV de renda e a forma de juntar com o código do setor.
- As URLs exatas de download (estão no relatório da conferência das fontes).
- Como ligar o nome da cidade do CSV ao código IBGE do município.
- Quando o bairro da Caixa não bate com o do CNEFE: procurar a rua no município inteiro, mantendo a regra dos 300 m.
- Quando medir de novo depois de recarregar um mapa.
- Como juntar os polígonos de favela com o arquivo das favelas pequenas (podem ser pontos ou polígonos).
- O recorte do RS no extrato Sul.
- A regra exata de "mesmo lado da rua" para o número vizinho (paridade).

## 11. Riscos

- **A renda e a vila podem não separar ruas vizinhas** tão bem quanto o olho do autor. A calibração (6.6) existe para descobrir isso cedo.
- **O CNEFE é de 2022:** loteamentos mais novos não estão lá e ficam "não verificado".
- **O OSM pode ter pouco comércio mapeado** em cidades pequenas. Isso tira pontos de lugares bons. Por isso "zero comércio" vale só −1 e aparece escrito "nada no OSM".
- **A mancha da UFRGS não cobre o sul do estado.** Em Pelotas e Rio Grande, o sinal aparece "sem mapa de enchente".
- **Licença do IBGE não confirmada:** bloqueia a venda, não o uso pessoal.
- **Disco:** cerca de 1 GB de arquivos em `dados/mapas/`, mais o espaço das tabelas no banco.
