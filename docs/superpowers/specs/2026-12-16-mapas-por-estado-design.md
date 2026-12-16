# Mapas por estado e ponto pelo Nominatim

Data: 16/12/2026. Continua as specs `2026-12-13-localizacao-design.md`, `2026-12-13-varios-estados-design.md` e `2026-12-14-ipea-reserva-design.md`.

## Problema

Só o RS tem mapas. Os imóveis de SP, MG e SC aparecem como "ainda sem mapa deste estado", sem ponto e sem nota de localização. Os mapas do RS estão fixos no código (nomes de arquivo, código 43, recorte do RS), e cada carga apaga a tabela inteira.

O ponto do imóvel vem hoje do CNEFE (endereços do IBGE). Com os quatro estados, o CNEFE sozinho levaria o banco de ~1 GB para ~9 GB (SP tem uns 15 milhões de endereços). O usuário quer fazer deploy depois, então o banco precisa ser pequeno.

## Decisões

1. **O ponto vem do Nominatim**, o geocodificador do OpenStreetMap, em todos os estados, RS incluído **[decisão do usuário]**. O CNEFE sai do download e da carga, e a tabela `mapas.enderecos` é apagada. O usuário aceitou perder um pouco de precisão no número da casa.
2. **Os outros sinais continuam por estado**: setores, renda, favelas, comércio (OSM) e os dados da cidade (crescimento, uso ocasional, renda). Enchente só no RS (UFRGS); nos outros estados o sinal sai "não verificado", porque o ponto fica fora da área coberta.
3. **Mesmas tabelas, cada linha sabe o estado.** `mapas carregar` troca só os estados pedidos; um estado que falha não apaga os outros. Os estados vêm da configuração (`estados` em `configuracao`). Incluir PR depois é só pôr a sigla na configuração.
4. **Um estado nunca é medido no mapa de outro.** Imóvel de estado sem mapa carregado não é consultado no Nominatim e fica "ainda sem mapa deste estado".

Descartadas: recarregar tudo de uma vez (horas a cada carga) e um conjunto de tabelas por estado (duplica as consultas).

## Nominatim

- URL em `RADAR_NOMINATIM_URL` (padrão `https://nominatim.openstreetmap.org`), documentada no `.env.example`, para trocar depois por um Nominatim próprio.
- Política de uso do serviço público: no máximo 1 consulta por segundo (o radar espera 1,1 s entre consultas), User-Agent do projeto (o mesmo da coleta, sem e-mail nem dado pessoal) e cache.
- **Cache no banco**: tabela `geocodificacoes` (chave = hash de UF, cidade, logradouro e número). Cada endereço é consultado uma vez, e o resultado fica guardado, até "não achado". Recarregar os mapas não consulta de novo.
- **Um processo por vez**: um advisory lock do Postgres garante que só um `localizar` consulta o Nominatim (o ciclo diário e um `localizar --todos` manual nunca somam 2 consultas por segundo). Quem não pega o lock mede só o que já está no cache e deixa o resto para a próxima rodada.
- Falha (rede, 429, 403, 5xx): o radar para de consultar naquela rodada, não grava nada para os endereços que faltaram (eles continuam pendentes) e mede o que está no cache.
- Consulta estruturada: `street=<número> <logradouro>`, `city`, `state` (nome do estado), `country=Brasil`, `format=jsonv2`, `addressdetails=1`, `limit=5`.
- **Precisão** (regra pura em `core/geocodificacao.py`): entre os resultados, vale o primeiro da mesma UF (`ISO3166-2-lvl4` = `BR-<UF>`) e da mesma cidade (`city`, `town`, `village` ou `municipality`, comparados por `chave_cidade`). Com o número pedido em `house_number`: `numero`. Sem o número, mas o resultado é uma rua (`category` = `highway`): `rua`. O resto: não achado. Nunca se inventa ponto.
- `numero_vizinho` deixa de ser produzido (fica no enum por causa das medições antigas). Ponto só pela rua continua vazado no mapa e conta como `localizacao_fraca` como hoje.
- Testes nunca chamam o Nominatim: `httpx.MockTransport`.

## Mapas por estado

Arquivos por estado (UF = sigla, `cod` = código IBGE de 2 dígitos):

| Fonte | Arquivo | Escopo |
|---|---|---|
| setores | `<UF>_setores_CD2022.gpkg` (cópia do IPEA: `<cod>census_tract_2022.gpkg`) | estado |
| crescimento, uso ocasional | `ibge_4709_crescimento_<UF>.json`, `ibge_4711_uso_ocasional_<UF>.json` | estado |
| renda de setores e de municípios | os CSV nacionais do IBGE (cópia do IPEA: o Parquet nacional) | país, filtrado pelo código |
| favelas | os shapefiles nacionais do IBGE (cópia do IPEA: o Parquet nacional) | país, filtrado pelo estado |
| comércio | o extrato regional do Geofabrik: `sul-latest` (RS, SC, PR) ou `sudeste-latest` (SP, MG, RJ, ES) | região, recortada pelo estado |
| enchente | o gpkg da UFRGS | só RS |

- O download baixa só o que os estados da configuração precisam, sem repetir arquivo compartilhado (o OSM do Sul serve RS e SC).
- A conversão grava em `convertidos/<UF>/`.
- **Comércio de cada estado**: o recorte do pbf usa o retângulo do estado, e na carga só ficam os pontos que caem dentro dos setores do próprio estado. Assim um ponto perto da divisa nunca conta duas vezes. O comércio do outro lado da fronteira com outro país (Uruguai, Argentina) deixa de contar, o que é uma perda pequena. Por isso os setores carregam antes do comércio.
- **Favelas**: o recorte usa o retângulo do estado, e na carga ficam as que tocam os setores do estado (a mesma regra do comércio).
- A medição não filtra por estado: comércio e favela do estado vizinho, do outro lado da divisa, contam (são reais e estão a pé).

### Banco (migração 0019)

- `mapas.enderecos` sai.
- `mapas.fontes` e `mapas.referencias` ganham `uf` na chave primária. As linhas que existem viram RS.
- `mapas.municipios.chave` deixa de ser única sozinha: passa a ser única com o estado (há "Bom Jesus" no RS e em SC). Coluna `uf`.
- `mapas.favelas`, `mapas.comercio`, `mapas.enchente` e `mapas.enchente_cobertura` ganham `uf`. Setores e municípios sabem o estado pelo código (os dois primeiros dígitos), e a troca de um estado apaga pelo intervalo do código, que usa o índice.
- `medicoes_localizacao.enderecos_reserva` sai (a reserva de endereços do IPEA deixa de existir).
- Nova tabela `geocodificacoes`.

### Réguas por estado

`crescimento_uf_pct` e `mediana_renda_municipios` passam a ser por estado: a cidade de SP é comparada com o crescimento de SP e com a mediana das cidades de SP. O texto "população cresceu acima do RS" vira "acima do estado".

### Quem tem mapa

`UFS_COM_MAPA` fixo sai. O estado tem mapa quando `mapas.fontes` tem os municípios dele carregados. A API lê isso do banco para decidir "ainda sem mapa deste estado".

## Tamanho (para o deploy)

Hoje: ~1 GB, dos quais 860 MB são os endereços do CNEFE do RS. Escolhas:

1. **Sem CNEFE** (decisão 1): o maior ganho. SP sozinho seria ~4 GB.
2. **Setores simplificados** com `ST_SimplifyPreserveTopology` em 0,00002° (uns 2 m): a malha do IBGE tem muito mais vértices do que a medição precisa (o ponto do Nominatim já erra mais que isso). Os setores são a maior tabela que sobra (157 MB só do RS).
3. **Sem o índice `comercio_geom`**: a consulta do comércio usa só o índice de geografia.

Estimativa com os quatro estados: abaixo de 2 GB. O número medido vai no PR.

## Calibração

`radar mapas calibrar` continua só do RS (as referências do usuário são do RS), agora com o ponto do Nominatim quando o lugar não traz lat/lon.

## Fora do escopo

- Enchente fora do RS.
- Consultar de novo endereços "não achados" depois de um tempo (o OSM melhora). Fica para depois.
- Nominatim próprio (só a URL fica pronta para isso).
