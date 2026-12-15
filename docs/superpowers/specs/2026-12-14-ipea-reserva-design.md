# Cópias do IPEA como reserva dos mapas do IBGE: design

- **Data:** 14/12/2026
- **Status:** a decisão "reserva" foi do autor em 14/12/2026; o resto é **[proposta]**.
- **Parte de:** [localização](2026-12-13-localizacao-design.md), seção 5 (fontes).

## 1. Problema

Há dias o `ftp.ibge.gov.br` e o `geoftp.ibge.gov.br` não respondem. Sem eles, `radar mapas baixar` não traz os endereços (CNEFE), os setores, a renda e as favelas, e a nota de localização fica sem os sinais principais. O IPEA publica no GitHub cópias desses mesmos dados do Censo 2022, que respondem.

## 2. Decisão do autor

O IPEA entra como **reserva**. Primeiro o IBGE; se o IBGE não responder, a cópia do IPEA; quando o IBGE voltar, o original troca a cópia, para recuperar a precisão total.

## 3. Fontes de reserva [proposta]

| Fonte do IBGE | Cópia do IPEA | O que muda |
|---|---|---|
| `cnefe` (endereços) | `padronizacao_cnefe` v0.5.0, `municipio_logradouro_numero_cep_localidade.parquet` (Brasil, 461 MB) | precisão reduzida (seção 5) |
| `setores` | `geobr` v1.7.0, `43census_tract_2022.gpkg` (só RS) | códigos vêm como número real: viram texto de 15 dígitos |
| `renda_setores` | `censobr_prep_data` v1.0.0, `2022_tracts_responsavelrenda_v1.0.0.parquet` (Brasil) | nada: mesma coluna `V06004` |
| `favelas` e `favelas_nao_setorizadas` | `geobr_prep_data` v2.0.0, `favelas_2022.parquet` (Brasil, as duas juntas) | nada: as 481 do RS, em WKB |
| `renda_municipios` | não há cópia | calculada pelos setores (seção 6) |
| `dicionario_renda` | não há cópia | é só documentação; não faz falta para carregar |

Os mapas continuam só do RS: o Parquet do Brasil é filtrado na leitura (`estado = 'RS'`, `CD_UF = 43`, `abbrev_state = 'RS'`), sem carregar o país inteiro na memória.

## 4. Download [proposta]

Para cada fonte do IBGE que tem cópia:

1. Se o original já está baixado, nada muda ("já tinha").
2. Senão, tenta o IBGE **sempre**, mesmo que a cópia já esteja na pasta. Conseguiu: grava o original ("baixado").
3. Não conseguiu: se a cópia já está na pasta, fica com ela ("continua a cópia do IPEA"); senão, baixa a cópia ("baixado da cópia do IPEA").
4. No fim, a cópia que não serve mais a nenhuma fonte (todos os originais dela já estão na pasta) é apagada.

Se um servidor do IBGE não conecta, as outras fontes do mesmo servidor vão direto para a cópia na mesma rodada, sem esperar outro timeout. Um erro HTTP (404, 500) não conta como servidor fora.

`renda_municipios` e `dicionario_renda` sem resposta do IBGE saem como "sem cópia", com o que acontece no lugar, e não fazem o comando falhar. O comando sai com 1 só se faltar uma fonte necessária.

## 5. Endereços da cópia: precisão reduzida [proposta]

A cópia guarda endereços até o nível 4 de coordenada (face de quadra) e, em setores pequenos, os níveis 5 e 6; o Radar guarda só até o 3. Então:

- a carga registra a fonte `enderecos` em `mapas.fontes` com o arquivo `IPEA: <nome do parquet>`;
- a medição guarda `enderecos_reserva` (nova coluna em `medicoes_localizacao`);
- o texto da precisão, que a API devolve e a página e a linha de comando só mostram, ganha: "Endereços da cópia do IPEA (precisão reduzida): o ponto pode ser o da quadra, não o do número.";
- a regra `localizacao_fraca` trata esse endereço como impreciso: dá "não verificado", nunca "achou".

Quando o original volta e é carregado, a versão dos mapas muda e `radar localizar` mede tudo de novo, já sem a marca.

As outras cópias (setores, renda, favelas) são os mesmos dados do IBGE e não levam marca.

## 6. Renda da cidade sem o arquivo do IBGE [proposta]

A API de agregados do IBGE não tem a renda do responsável por município de 2022 (conferido em 14/12/2026). Sem o arquivo de municípios, a carga calcula a média ponderada pelos setores: soma de `V06004 × V06001` dividida pela soma de `V06001`, só com os setores que têm renda publicada. É uma **aproximação** (setores em sigilo ficam de fora): `mapas.fontes` registra o arquivo como `aproximação pelos setores: <arquivo>` e o `mapas carregar` diz isso.

## 7. Leitura do Parquet [proposta]

`pyarrow`, como dependência do backend, só em `adapters/mapas/`. A imagem pequena do GDAL não lê Parquet, e a grande custa gigabytes. A geometria das favelas vai em WKB para o PostGIS (`ST_GeomFromWKB`, SIRGAS 2000 para WGS 84), então não entra biblioteca de geometria no Windows. O pyarrow lê os grupos de linhas do RS com filtro e em lotes.

## 8. Créditos

A atribuição dos mapas passa a citar o IPEA: geobr, censobr e padronizacao_cnefe (geocodebr).
