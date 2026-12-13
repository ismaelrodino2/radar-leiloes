# Plano 11: Localização I — mapas, medição e calibração — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cada imóvel ganha os números de localização medidos em mapas públicos (comércio a pé, renda do setor, distância da vila, enchente de 2024, setor rural, cidade procurada) e uma nota calculada no `core`. O comando `radar mapas calibrar` mostra a nota dos lugares de referência do autor e diz se a nota separa os lugares bons dos ruins. É o plano 1 da seção 9 da spec: as regras do funil (plano 12) e a tela (plano 13) esperam o resultado da calibração.

**Architecture:** O `core` ganha `localizacao.py` (faixas, pontos, nota e a conferência da calibração, só com números) e `geocodificacao.py` (lê o endereço da Caixa e escolhe o ponto entre os endereços do CNEFE, com distância calculada em Python puro). Os mapas vão para o PostGIS, no schema `mapas`. A conversão de gpkg, shp e pbf roda num container do GDAL (`ogr2ogr` grava CSV com a geometria em WKT), e o Python carrega esses CSV com `COPY`. As consultas espaciais ficam em `adapters/mapas/consultas.py`, em SQL. `servicos/localizacao.py` junta geocodificação e medição, para `localizar` e `mapas calibrar`.

**Tech Stack:** o de sempre (Python 3.13, SQLAlchemy, pg8000, Typer, httpx) mais a imagem `postgis/postgis:18-3.6` e o container `ghcr.io/osgeo/gdal:ubuntu-small-3.13.4`. Nenhuma biblioteca de geometria em Python (shapely, GDAL e pyogrio trazem DLLs que o Windows daqui bloqueia).

**Spec:** `docs/superpowers/specs/2026-12-13-localizacao-design.md` (seções 3, 5, 6.1 a 6.4, 6.6, 7, 8 e 10). As seções 6.5 e 6.7 (regras e tela) ficam para os planos 12 e 13.

## Decisões deste plano (o usuário confirma ao revisar)

1. **Fontes conferidas em 13/12/2026** (listagens dos servidores, sem baixar os arquivos):
   - CNEFE: `https://ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/Censo_Demografico_2022/Arquivos_CNEFE/CSV/UF/43_RS.zip` (dicionário `Dicionario_CNEFE_Censo_2022.xls` na pasta acima). `NV_GEO_COORD`: 1 original, 2 apartamentos do mesmo número, 3 estimada, 4 face de quadra, 5 localidade, 6 setor. **Só entram os níveis 1 a 3**: os outros são aproximação larga demais.
   - Renda: `https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios_Rendimento_do_Responsavel/Agregados_por_setores_renda_responsavel_BR_20260508_csv.zip`, mais o de municípios (`Agregados_por_municipios_..._csv.zip`) e o dicionário (`dicionario_de_dados_renda_responsavel_20260508.xlsx`), na mesma pasta.
   - Setores: `https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_de_setores_censitarios__divisoes_intramunicipais/censo_2022/setores/gpkg/UF/RS/RS_setores_CD2022.gpkg`.
   - Favelas: `https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Favelas_e_comunidades_urbanas_Resultados_do_universo/arquivos_vetoriais/poligonos_FCUs_shp.zip` e `FCUs_nao_setorizadas_shp_20260410.zip` (mesma pasta).
   - Enchente: a v1.4 é o registro Zenodo 14617475 (o DOI da spec é a v1.1): `https://zenodo.org/records/14617475/files/cheias_rhguaiba_2024_db_v14.gpkg?download=1` (217,6 MB). Mancha: camada `analise_ada_inundacao_20240506` (observada, não a `..._simulada_...`). Cobertura: camada `rhguaiba_bacia`.
   - Comércio: `https://download.geofabrik.de/south-america/brazil/sul/sul-latest.osm.pbf` (416 MB), renovado no máximo a cada 30 dias.
   - Cidade procurada, pela API de agregados do IBGE (JSON pequeno): tabela 4709, variável 10605 (taxa de crescimento geométrico 2010–2022, em %) para `N6[N3[43]]` e para `N3[43]`; tabela 4711, variável 1000617 (percentual do total), classificação `3[60003]` (particular permanente não ocupado, uso ocasional), para `N6[N3[43]]`. A mesma API dá o nome e o código IBGE de cada município ("Aceguá - RS"), e é daí que sai a ligação entre a cidade do CSV e o código.
2. **Os três critérios da cidade procurada** (cortes iniciais, ajustados na calibração): gente chegando = taxa de crescimento do município pelo menos **0,5 ponto percentual ao ano** acima da do RS; casa de veraneio = **20 %** ou mais dos domicílios de uso ocasional (o RS tem 8,61 %); renda alta = renda média do responsável no município pelo menos **1,2 vez a mediana** das rendas médias dos municípios do RS (a mediana dos municípios é a régua "do RS", do mesmo jeito que a mediana dos setores é a régua da cidade).
3. **Geocodificação contra o bairro, com trava de 300 m em tudo.** O grupo de busca são os endereços do CNEFE da mesma rua no município cuja localidade bate com o bairro do CSV; se nenhum bate, a rua no município inteiro. Em todas as precisões (número, número vizinho, rua), os pontos usados precisam caber num raio de 300 m do ponto médio; senão, "não achado". Assim uma "RUA UM" que existe em dois loteamentos nunca vira ponto no lugar errado. Número vizinho: mesma paridade, diferença até 100, o mais perto (no empate, o menor).
4. **Sinal sem fonte carregada é "não verificado", nunca zero.** `medir` olha `mapas.fontes`: sem a fonte de comércio carregada, `comercio` é `None` (e não 0, que seria "nada no OSM").
5. **Calibração num banco separado antes do merge.** A conferência dos arquivos reais e a calibração (Task 11) rodam num PostGIS de teste em outra porta (5433), nunca no banco compartilhado. A troca da imagem do banco de verdade e a migração 0011 ficam para depois do merge, com o aviso ao usuário.
6. **Medir de novo** quando o endereço (hash de cidade, bairro e endereço normalizados) ou a versão dos mapas muda. A versão dos mapas é o maior `carregada_em` de `mapas.fontes`, em ISO.

## Global Constraints

- O `core` não importa banco, HTTP, mapas nem bibliotecas de geometria: recebe números (e pontos como `lon`/`lat` em `float`).
- O funil continua como está: este plano não cria regra nem muda `aplicar_etapa1`. Nenhuma IA.
- Nunca inventar dado: cada parcela diz o número e a fonte com o ano; sem dado, "não verificado". Sem endereço achado, não há nota.
- Faixas padrão da spec 6.4: comércio ≥ 100: +2, 30–99: +1, 10–29: 0, 1–9: −1, 0: −1 ("nada no OSM"); shopping (`shop=mall`) vale 10. Renda relativa ≥ 1,5: +2, 1,1–1,5: +1, 0,8–1,1: 0, 0,5–0,8: −1, < 0,5: −2. Vila dentro: −3, até 100 m: −2, 100–300 m: −1, mais longe: 0. Enchente dentro: −1, fora: 0, sem mapa: 0 (escrito). Setor rural: −2, urbano: 0. Cidade: 2+ critérios: +2, 1: +1, 0: 0. Limite padrão: nota ≤ −2 é fraca. Comércio a até 1.000 m em linha reta.
- Atribuição: "Mapas: © colaboradores do OpenStreetMap (ODbL); IBGE, Censo 2022; IPH/UFRGS (CC BY 4.0)." e o `AVISO_TRIAGEM` de `core/resumo.py` em toda saída com nota.
- Downloads com o `USER_AGENT` de `adapters/download_caixa.py`, um arquivo por vez, 5 s de pausa entre arquivos, gravação atômica (`.tmp` e troca). Nada da Caixa é baixado por este plano.
- Arquivos em `dados/mapas/` (convertidos em `dados/mapas/convertidos/`); referências em `dados/localizacao/referencias.toml`. Nada disso entra no git. Testes só com geometrias e endereços inventados.
- Conversão de formatos só dentro de container (`RADAR_GDAL_COMANDO`), nunca um `.exe` do GDAL no Windows.

## Review Focus

1. **Rua com o mesmo nome em dois lugares da cidade** (loteamentos com "RUA UM"): sem bairro que bata, os pontos não cabem em 300 m e o resultado é "não achado", nunca um ponto no lugar errado. Teste na Task 2.
2. **Número estranho no CSV** ("N. SN", "N. S/N", "N. 0", "N. 12A", "N. 12-B"): sem número vira busca pela rua; "12A" e "12-B" leem 12; "0" conta como sem número. Teste na Task 2.
3. **Cidade com grafia diferente da do IBGE** ("SANTANA DO LIVRAMENTO" e "Sant'Ana do Livramento", hífen, acento): `chave_cidade` casa as duas; cidade que não casa dá "não achado", nunca erro. Testes nas Tasks 2 e 6.
4. **Mapas carregados pela metade** (só o OSM, ou nenhum): sinal de fonte ausente é `None`; `localizar` sem o CNEFE nem os municípios não mede nada e diz por quê. Testes nas Tasks 6 e 8.
5. **Download interrompido no meio de um arquivo grande:** o `.tmp` é apagado, o arquivo antigo continua inteiro e a próxima execução baixa de novo. Teste na Task 9.

---

## Estrutura de arquivos

```
compose.yaml                                    # (muda) banco com postgis/postgis:18-3.6
.github/workflows/backend.yml                   # (muda) serviço com a mesma imagem
.env.example                                    # (muda) RADAR_GDAL_COMANDO
backend/
  referencias.exemplo.toml                      # lugares de referência de exemplo (públicos)
  migrations/env.py                             # (muda) ignora spatial_ref_sys do PostGIS
  migrations/versions/0011_localizacao.py       # PostGIS, schema mapas, medicoes_localizacao
  src/radar/
    core/localizacao.py                         # faixas, nota, calibração
    core/geocodificacao.py                      # ler_endereco, chaves, escolher_ponto
    adapters/mapas/__init__.py
    adapters/mapas/download.py                  # FONTES, baixar_fontes
    adapters/mapas/conversao.py                 # CONVERSOES, converter (ogr2ogr no container)
    adapters/mapas/osmconf_radar.ini            # campos do OSM que a conversão lê
    adapters/mapas/carga.py                     # carregar_* (COPY no schema mapas)
    adapters/mapas/consultas.py                 # municipio_por_nome, candidatos, medir
    adapters/mapas/referencias.py               # ler_referencias
    adapters/banco/{modelos.py, repositorio.py} # (muda) medições
    adapters/ambiente.py                        # (muda) gdal_comando
    servicos/localizacao.py                     # medir_endereco, localizar
    servicos/mapas.py                           # carregar_mapas
    cli/main.py                                 # (muda) mapas baixar|carregar|calibrar, localizar
  tests/core/{test_localizacao.py, test_geocodificacao.py}
  tests/adapters/mapas/{test_download.py, test_conversao.py, test_referencias.py}
  tests/adapters/banco/{test_carga_mapas.py, test_consultas_mapas.py, test_medicoes_banco.py}
  tests/servicos/{test_localizacao.py, test_mapas.py}
  tests/cli/test_mapas_cli.py
```

---

### Task 1: Nota de localização (core)

**Files:**
- Create: `backend/src/radar/core/localizacao.py`
- Test: `backend/tests/core/test_localizacao.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Ponto`: `lon: float`, `lat: float`
  - `class PrecisaoEndereco(StrEnum)`: `NUMERO = "numero"`, `NUMERO_VIZINHO = "numero_vizinho"`, `RUA = "rua"`, `NAO_ACHADO = "nao_achado"`
  - `class Sinal(StrEnum)`: `COMERCIO`, `RENDA`, `VILA`, `ENCHENTE`, `SETOR`, `CIDADE` (valores em minúsculas)
  - `class Faixa(StrEnum)`: `COMERCIO_MUITO`, `COMERCIO_BOM`, `COMERCIO_ALGUM`, `COMERCIO_POUCO`, `COMERCIO_NADA`, `RENDA_MUITO_ALTA`, `RENDA_ALTA`, `RENDA_MEDIA`, `RENDA_BAIXA`, `RENDA_MUITO_BAIXA`, `VILA_DENTRO`, `VILA_ATE_100`, `VILA_ATE_300`, `VILA_LONGE`, `ENCHENTE_DENTRO`, `ENCHENTE_FORA`, `ENCHENTE_SEM_MAPA`, `SETOR_RURAL`, `SETOR_URBANO`, `CIDADE_DOIS_OU_MAIS`, `CIDADE_UM`, `CIDADE_NENHUM`
  - `PONTOS_PADRAO: Mapping[Faixa, int]` (valores das Global Constraints), `LIMITE_PADRAO = -2`, e os cortes como constantes (`COMERCIO_CORTES = (100, 30, 10, 1)`, `RENDA_CORTES = (Decimal("1.5"), Decimal("1.1"), Decimal("0.8"), Decimal("0.5"))`, `VILA_CORTES_M = (100, 300)`, `CRESCIMENTO_MINIMO_PP = Decimal("0.5")`, `USO_OCASIONAL_MINIMO_PCT = Decimal("20")`, `RENDA_CIDADE_MINIMA = Decimal("1.2")`)
  - `@dataclass(frozen=True) class SinaisCidade`: `crescimento_vs_uf_pp: Decimal | None`, `uso_ocasional_pct: Decimal | None`, `renda_vs_mediana_uf: Decimal | None`
  - `@dataclass(frozen=True) class SinaisLocalizacao`: `comercio: int | None` (já com o peso do shopping), `renda_relativa: Decimal | None`, `distancia_vila_m: int | None` (0 = dentro), `enchente: bool | None` (`None` = sem mapa), `urbano: bool | None`, `cidade: SinaisCidade | None`
  - `@dataclass(frozen=True) class Medicao`: `precisao: PrecisaoEndereco`, `ponto: Ponto | None`, `sinais: SinaisLocalizacao | None`
  - `@dataclass(frozen=True) class ParametrosLocalizacao`: `limite: int = LIMITE_PADRAO`, `pontos: Mapping[Faixa, int] = PONTOS_PADRAO`
  - `@dataclass(frozen=True) class Parcela`: `sinal: Sinal`, `faixa: Faixa | None` (`None` = não verificado), `pontos: int`, `texto: str`
  - `@dataclass(frozen=True) class AvaliacaoLocalizacao`: `precisao: PrecisaoEndereco`, `nota: int | None`, `parcelas: tuple[Parcela, ...]`, `parcial: bool`, `fraca: bool`
  - `avaliar_localizacao(medicao: Medicao, parametros: ParametrosLocalizacao = ParametrosLocalizacao()) -> AvaliacaoLocalizacao`: parcelas na ordem do `Sinal`; `nota = None` e sem parcelas quando a precisão é `NAO_ACHADO` ou não há sinais; `parcial` quando algum sinal que não é a enchente ficou `None`; `fraca = nota is not None and nota <= limite`. Cidade: conta os critérios com dado; sem nenhum dos três, não verificado.
  - `TEXTO_PRECISAO: Mapping[PrecisaoEndereco, str]`: "Endereço achado pelo número.", "Endereço achado pelo número vizinho (aprox.).", "Endereço achado só pela rua (aprox. pela rua).", "Não verificado: endereço não achado no mapa."
  - `ATRIBUICAO_MAPAS` (o texto das Global Constraints)
  - `class Opiniao(StrEnum)`: `BOM = "bom"`, `MEDIO = "medio"`, `RUIM = "ruim"`
  - `conferir_calibracao(lugares: Sequence[tuple[str, Opiniao, AvaliacaoLocalizacao]], limite: int = LIMITE_PADRAO) -> list[str]`: lista vazia = calibração ok. Problemas, nesta ordem: lugar sem nota (`"Prefeitura: endereço não achado no mapa"`), `bom` na faixa fraca (`"Praça (bom) ficou fraca: nota -2"`), par `bom` com nota ≤ `ruim` (`"Praça (bom, nota 0) não ficou acima de Beco (ruim, nota 0)"`).

- [ ] **Step 1: Escrever os testes que falham**

```python
def sinais(**muda):
    base = dict(comercio=42, renda_relativa=Decimal("0.7"), distancia_vila_m=80, enchente=True,
                urbano=True, cidade=SinaisCidade(Decimal("0"), Decimal("5"), Decimal("1")))
    return SinaisLocalizacao(**(base | muda))

def test_exemplo_da_spec_soma_menos_tres():
    a = avaliar_localizacao(Medicao(PrecisaoEndereco.NUMERO, Ponto(-51.2, -30.0), sinais()))
    assert a.nota == -3 and a.fraca and not a.parcial
    assert [(p.sinal, p.pontos) for p in a.parcelas] == [
        (Sinal.COMERCIO, 1), (Sinal.RENDA, -1), (Sinal.VILA, -2), (Sinal.ENCHENTE, -1),
        (Sinal.SETOR, 0), (Sinal.CIDADE, 0)]
    assert a.parcelas[2].texto == "Vila a 80 m (IBGE 2022)"

def test_renda_sem_dado_deixa_nota_parcial_e_nao_soma():
    a = avaliar_localizacao(Medicao(PrecisaoEndereco.RUA, Ponto(0, 0), sinais(renda_relativa=None)))
    assert a.parcial and a.nota == -2
    assert a.parcelas[1] == Parcela(Sinal.RENDA, None, 0, "Renda do setor: não verificado (sem dado publicado)")

def test_sem_mapa_de_enchente_vale_zero_e_aparece_escrito():
    a = avaliar_localizacao(Medicao(PrecisaoEndereco.NUMERO, Ponto(0, 0), sinais(enchente=None)))
    assert a.parcelas[3].faixa is Faixa.ENCHENTE_SEM_MAPA and not a.parcial
    assert a.parcelas[3].texto == "Sem mapa de enchente para esta cidade"

def test_endereco_nao_achado_nao_tem_nota():
    a = avaliar_localizacao(Medicao(PrecisaoEndereco.NAO_ACHADO, None, None))
    assert a.nota is None and a.parcelas == () and not a.fraca
```

Mais testes: os limites de cada faixa nos dois lados do corte (`comercio` 99 e 100, 0 → "Nada no OSM a até 1 km (OpenStreetMap)" com −1; renda 1,5 e 1,4999; vila 0 → "Dentro de favela ou comunidade urbana (IBGE 2022)", 100 e 101, 300 e 301); cidade com dois critérios (+2), um (+1), nenhum (0) e todos `None` (não verificado, nota parcial); nenhuma faixa `CIDADE_*` de `PONTOS_PADRAO` é negativa (cidade parada não é cidade ruim); `ParametrosLocalizacao(pontos=PONTOS_PADRAO | {Faixa.ENCHENTE_DENTRO: 0})` muda a nota; `conferir_calibracao` com os três tipos de problema e com tudo certo (`[]`); `medio` nunca gera problema.

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/core/test_localizacao.py -v` → FAIL (módulo não existe)
- [ ] **Step 3: Implementar `core/localizacao.py`** (números com vírgula nos textos, como em `core/formato.py`; distância da vila com separador de milhar: "Vila mais próxima a 1.250 m (IBGE 2022)")
- [ ] **Step 4: Rodar e ver passar; ruff e mypy no arquivo; commit**

```bash
git add backend/src/radar/core/localizacao.py backend/tests/core/test_localizacao.py
git commit -m "feat(core): location score from measured map signals"
```

---

### Task 2: Ler o endereço e escolher o ponto (core)

**Files:**
- Create: `backend/src/radar/core/geocodificacao.py`
- Test: `backend/tests/core/test_geocodificacao.py`

**Interfaces:**
- Consumes: `Ponto`, `PrecisaoEndereco`, `Medicao` (Task 1); `normalizar_texto` (`core/texto.py`)
- Produces:
  - `chave_cidade(nome: str) -> str`: `normalizar_texto`, tira `" - rs"` do fim, troca o que não é letra nem dígito por espaço, sem o apóstrofo (`"sant'ana"` → `"santana"`), espaços colapsados
  - `chave_logradouro(texto: str) -> str`: como `chave_cidade`, e expande abreviações. No primeiro token, o tipo: `av`→`avenida`, `r`→`rua`, `rod`→`rodovia`, `est`→`estrada`, `tv`/`trav`→`travessa`, `al`→`alameda`, `pc`/`pca`→`praca`, `lg`→`largo`, `bc`→`beco`. Em qualquer token, títulos: `dr`→`doutor`, `cel`→`coronel`, `gen`/`gal`→`general`, `mal`→`marechal`, `prof`→`professor`, `sto`→`santo`, `sta`→`santa`, `sen`→`senador`, `dep`→`deputado`, `pres`→`presidente`, `eng`→`engenheiro`, `ver`→`vereador`, `pe`→`padre`, `cap`→`capitao`, `ten`→`tenente`, `maj`→`major`, `des`→`desembargador`, `min`→`ministro`
  - `@dataclass(frozen=True) class EnderecoLido`: `logradouro: str` (chave), `numero: int | None`
  - `ler_endereco(texto: str) -> EnderecoLido | None`: divide por vírgula; a primeira parte é o logradouro (vazia → `None`); o número é a primeira parte que casa `^N[º°O]?\.?\s*(\d+)` (sem acento, maiúsculas); `SN`, `S/N` e `0` dão `None`; complementos (apto, bloco, lote, quadra) são ignorados
  - `@dataclass(frozen=True) class Candidato`: `numero: int | None`, `localidade: str` (chave), `ponto: Ponto`
  - `RAIO_MAXIMO_M = 300`, `DIFERENCA_VIZINHO = 100`
  - `distancia_m(a: Ponto, b: Ponto) -> float` (haversine, raio 6.371.000 m)
  - `escolher_ponto(numero: int | None, bairro: str, candidatos: Sequence[Candidato]) -> tuple[PrecisaoEndereco, Ponto | None]`: regras da decisão 3; o ponto é a média de lon e lat dos candidatos escolhidos

- [ ] **Step 1: Escrever os testes que falham** (pontos inventados perto de `Ponto(-51.20, -30.03)`; 0,001° de latitude ≈ 111 m)

```python
def test_le_rua_numero_e_ignora_complementos():
    assert ler_endereco("RUA DAS ACACIAS, N. 117, APTO 203, BLOCO B") == EnderecoLido("rua das acacias", 117)

def test_abreviacoes_viram_nome_inteiro():
    assert ler_endereco("AV. CEL. JOAO INVENTADO, N. SN") == EnderecoLido("avenida coronel joao inventado", None)

@pytest.mark.parametrize("numero", ["N. SN", "N. S/N", "N. 0"])
def test_sem_numero(numero):
    assert ler_endereco(f"RUA X, {numero}").numero is None

@pytest.mark.parametrize("numero,esperado", [("N. 12A", 12), ("N. 12-B", 12), ("Nº 40", 40)])
def test_numero_com_letra(numero, esperado):
    assert ler_endereco(f"RUA X, {numero}").numero == esperado

def test_cidade_com_apostrofo_casa():
    assert chave_cidade("SANTANA DO LIVRAMENTO") == chave_cidade("Sant'Ana do Livramento - RS")

def test_numero_exato_no_bairro():
    c = [Candidato(117, "centro", Ponto(-51.2, -30.03)), Candidato(117, "outro bairro", Ponto(-51.1, -30.2))]
    assert escolher_ponto(117, "Centro", c) == (PrecisaoEndereco.NUMERO, Ponto(-51.2, -30.03))

def test_rua_repetida_longe_sem_bairro_nao_acha():
    c = [Candidato(10, "loteamento a", Ponto(-51.20, -30.03)), Candidato(10, "loteamento b", Ponto(-51.25, -30.10))]
    assert escolher_ponto(10, "bairro que nao existe", c) == (PrecisaoEndereco.NAO_ACHADO, None)
```

Mais testes: número vizinho da mesma paridade a 100 (acha) e a 101 (não), paridade diferente ignorada, empate fica com o menor; sem número, rua curta no bairro (ponto médio, `RUA`) e rua comprida (> 300 m do ponto médio: `NAO_ACHADO`); número sem exato nem vizinho cai para `RUA`; lista vazia → `NAO_ACHADO`; `distancia_m` de 0,001° de latitude entre 110 e 112 m.

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/core/test_geocodificacao.py -v` → FAIL
- [ ] **Step 3: Implementar `core/geocodificacao.py`**
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git add backend/src/radar/core/geocodificacao.py backend/tests/core/test_geocodificacao.py
git commit -m "feat(core): parse Caixa addresses and pick a point among census addresses"
```

---

### Task 3: PostGIS, schema `mapas` e tabela de medições

**Files:**
- Create: `backend/migrations/versions/0011_localizacao.py`
- Modify: `compose.yaml`, `.github/workflows/backend.yml`, `backend/migrations/env.py`, `backend/src/radar/adapters/banco/modelos.py`, `backend/tests/conftest.py`, `backend/tests/adapters/banco/test_migracao.py`

**Interfaces:**
- Produces:
  - Imagem `postgis/postgis:18-3.6` no `compose.yaml` (mesmo volume `/var/lib/postgresql`) e no serviço do CI
  - `migrations/env.py`: `incluir_objeto(objeto, nome, tipo, refletido, comparado) -> bool`, que devolve `False` para a tabela `spatial_ref_sys` (do PostGIS); passado como `include_object` ao `context.configure` e usado pelo `test_migracao` no `compare_metadata`
  - Migração 0011: antes de tudo, se `postgis` não está em `pg_available_extensions`, falha com `RuntimeError("O banco não tem PostGIS. Troque a imagem do serviço banco para postgis/postgis:18-3.6 (compose.yaml) e rode docker compose up -d banco.")`. Depois `CREATE EXTENSION IF NOT EXISTS postgis`, `CREATE SCHEMA IF NOT EXISTS mapas` e as tabelas (geometria em SRID 4326, índice GiST em cada `geom`):
    - `mapas.fontes(nome text PK, arquivo text, linhas int, carregada_em timestamptz)`
    - `mapas.referencias(chave text PK, valor numeric)` (chaves `crescimento_uf_pct` e `mediana_renda_municipios`)
    - `mapas.municipios(codigo varchar(7) PK, nome text, chave text UNIQUE, crescimento_pct numeric(6,2), uso_ocasional_pct numeric(5,2), renda_media numeric(12,2), mediana_renda_setores numeric(12,2))`
    - `mapas.setores(codigo varchar(16) PK, municipio varchar(7) com índice, urbano boolean, renda_media numeric(12,2), geom geometry(MultiPolygon,4326))`
    - `mapas.favelas(id serial PK, geom geometry(Geometry,4326))`
    - `mapas.enchente(id serial PK, geom geometry(Geometry,4326))` e `mapas.enchente_cobertura(id serial PK, geom geometry(Geometry,4326))`
    - `mapas.comercio(id serial PK, peso smallint, geom geometry(Point,4326))`, com mais um índice GiST em `(geom::geography)`
    - `mapas.enderecos(id bigserial PK, municipio varchar(7), logradouro text, numero int, localidade text, lon float8, lat float8)`, índice em `(municipio, logradouro)`
    - `public.medicoes_localizacao(numero varchar PK FK imoveis.numero, endereco_hash varchar(64), precisao varchar(20), lon float8, lat float8, comercio int, renda_relativa numeric(6,3), distancia_vila_m int, enchente boolean, urbano boolean, cidade_crescimento_pp numeric(6,2), cidade_uso_ocasional_pct numeric(5,2), cidade_renda_relativa numeric(6,3), versao_mapas varchar(40), medido_em timestamptz)`; o downgrade apaga a tabela e o schema `mapas`, e deixa a extensão
  - `MedicaoLocalizacaoModelo` em `modelos.py`, igual à tabela (as tabelas de `mapas` não têm modelo: são lidas com SQL)
  - `conftest.engine` apaga também `mapas` (`DROP SCHEMA IF EXISTS mapas CASCADE`) antes do `DROP SCHEMA public CASCADE`; a fixture `fabrica` trunca também `medicoes_localizacao`; nova fixture `mapas_vazios(engine)` trunca as tabelas de `mapas` com `RESTART IDENTITY`

- [ ] **Step 1: Subir um PostGIS de teste separado** (nunca o banco compartilhado): `docker run -d --name radar-postgis-teste -e POSTGRES_USER=radar -e POSTGRES_PASSWORD=teste -e POSTGRES_DB=radar_teste -p 127.0.0.1:5433:5432 postgis/postgis:18-3.6`, e rodar os testes com `RADAR_DATABASE_URL_TESTE=postgresql+pg8000://radar:teste@127.0.0.1:5433/radar_teste` no ambiente do comando
- [ ] **Step 2: Escrever os testes que falham** em `test_migracao.py`: `test_migracao_0011_cria_schema_mapas` (as tabelas acima existem em `inspect(engine).get_table_names(schema="mapas")` e `medicoes_localizacao` no `public`), `test_migracao_0011_sobe_desce_e_sobe` (no modelo das outras) e o `compare_metadata` existente passando com `include_object`
- [ ] **Step 3: Rodar e ver falhar**
- [ ] **Step 4: Implementar** a migração, o modelo, o `env.py`, o `conftest.py`, o `compose.yaml` e o CI
- [ ] **Step 5: Rodar toda a suíte de banco no PostGIS de teste e ver passar; commit**

```bash
git add compose.yaml .github/workflows/backend.yml backend/migrations backend/src/radar/adapters/banco/modelos.py backend/tests
git commit -m "feat(db): PostGIS, maps schema and location measurements table"
```

---

### Task 4: Carga dos mapas de polígonos e pontos

**Files:**
- Create: `backend/src/radar/adapters/mapas/__init__.py`, `backend/src/radar/adapters/mapas/carga.py`
- Test: `backend/tests/adapters/banco/test_carga_mapas.py`

**Interfaces:**
- Consumes: tabelas da Task 3
- Produces (todas recebem uma `Connection` já numa transação, apagam o que havia na tabela e devolvem quantas linhas gravaram; o COPY usa o cursor do pg8000, `conexao.connection.dbapi_connection.cursor().execute("COPY ... FROM STDIN WITH (FORMAT csv, HEADER true)", stream=arquivo)`, numa tabela temporária, e depois um `INSERT ... SELECT` com `ST_GeomFromText(wkt, 4326)`; polígono passa por `ST_MakeValid`):
  - `carregar_setores(conexao, csv: Path) -> int`: colunas do CSV convertido `WKT,codigo,municipio,situacao`; `urbano = situacao` começa com "urbana" (sem acento, sem caixa); geometria com `ST_Multi`
  - `carregar_renda_setores(conexao, linhas: Iterable[tuple[str, Decimal | None]]) -> int`: atualiza `setores.renda_media` e recalcula `municipios.mediana_renda_setores` (`percentile_cont(0.5)` dos setores com renda) — só para municípios que já existem
  - `ler_renda(zip_csv: Path, coluna_codigo: str, coluna_renda: str) -> Iterator[tuple[str, Decimal | None]]`: CSV `;` dentro do zip; valor vazio, `X` ou `.` (sigilo) vira `None`; vírgula decimal aceita
  - `carregar_favelas(conexao, csvs: Sequence[Path]) -> int`, `carregar_enchente(conexao, manchas: Path, cobertura: Path) -> tuple[int, int]` e `carregar_comercio(conexao, csvs: Sequence[Path]) -> int` (colunas `WKT,shop,amenity,leisure`; peso 10 para `shop=mall`, 1 para os outros)
  - `registrar_fonte(conexao, nome: str, arquivo: str, linhas: int, agora: datetime) -> None` (upsert em `mapas.fontes`)
  - `NOMES_FONTES = ("enderecos", "municipios", "setores", "renda", "favelas", "enchente", "comercio")`

- [ ] **Step 1: Escrever os testes que falham** (CSV inventados em `tmp_path`: dois quadrados de setor, uma favela, uma mancha, três pontos de comércio com um `shop=mall`)

```python
def test_carrega_setor_urbano_e_rural(mapas_vazios, engine, tmp_path):
    csv = tmp_path / "setores.csv"
    csv.write_text('WKT,codigo,municipio,situacao\n"POLYGON((0 0,0 1,1 1,1 0,0 0))",430000000000001,4300001,Urbana\n'
                   '"POLYGON((1 0,1 1,2 1,2 0,1 0))",430000000000002,4300001,Rural\n', encoding="utf-8")
    with engine.begin() as c:
        assert carregar_setores(c, csv) == 2
        assert c.execute(text("SELECT codigo, urbano FROM mapas.setores ORDER BY codigo")).all() == [
            ("430000000000001", True), ("430000000000002", False)]

def test_renda_em_sigilo_vira_nula(tmp_path): ...
def test_shopping_pesa_dez(mapas_vazios, engine, tmp_path): ...
def test_carregar_de_novo_troca_o_conteudo(mapas_vazios, engine, tmp_path): ...
```

- [ ] **Step 2: Rodar e ver falhar** (com o PostGIS de teste)
- [ ] **Step 3: Implementar `adapters/mapas/carga.py`**
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git add backend/src/radar/adapters/mapas backend/tests/adapters/banco/test_carga_mapas.py
git commit -m "feat(maps): load census tracts, favelas, flood and shops into PostGIS"
```

---

### Task 5: Carga do CNEFE e dos dados por município

**Files:**
- Modify: `backend/src/radar/adapters/mapas/carga.py`
- Test: `backend/tests/adapters/banco/test_carga_mapas.py`

**Interfaces:**
- Consumes: `chave_logradouro`, `chave_cidade` (Task 2)
- Produces:
  - `COLUNAS_CNEFE`: `COD_MUNICIPIO`, `DSC_LOCALIDADE`, `NOM_TIPO_SEGLOGR`, `NOM_TITULO_SEGLOGR`, `NOM_SEGLOGR`, `NUM_ENDERECO`, `LATITUDE`, `LONGITUDE`, `NV_GEO_COORD`; `SEPARADOR_CNEFE = ";"`, `ENCODING_CNEFE = "utf-8"` (conferidos na Task 11)
  - `@dataclass(frozen=True) class LinhaCnefe`: `municipio: str`, `logradouro: str` (chave de tipo, título e nome juntos), `numero: int | None`, `localidade: str` (chave), `lon: float`, `lat: float`
  - `ler_cnefe(zip_csv: Path) -> Iterator[LinhaCnefe]`: lê em fluxo, sem descompactar no disco; pula `NV_GEO_COORD` acima de 3 e linhas sem coordenada; número 0 ou não numérico vira `None`
  - `carregar_enderecos(conexao, linhas: Iterable[LinhaCnefe]) -> int`: COPY numa tabela temporária e `INSERT ... SELECT municipio, logradouro, numero, localidade, avg(lon), avg(lat) ... GROUP BY 1, 2, 3, 4` (um ponto por número, os apartamentos juntos)
  - `ler_ibge_agregado(json: Path) -> dict[str, tuple[str, Decimal | None]]`: código → (nome sem `" - RS"`, valor), do formato da API de agregados (`resultados[0].series[].localidade.id/nome` e `serie["2022"]`; `"-"`, `"..."` e `"X"` viram `None`)
  - `carregar_municipios(conexao, crescimento: Path, ocasional: Path, renda: Iterable[tuple[str, Decimal | None]]) -> int`: grava `mapas.municipios` (com `chave = chave_cidade(nome)`), `crescimento_uf_pct` (a linha de nível N3 do mesmo JSON) e `mediana_renda_municipios` em `mapas.referencias`

- [ ] **Step 1: Escrever os testes que falham**: um zip com um CSV de 5 linhas inventadas (dois apartamentos no mesmo número, uma linha com `NV_GEO_COORD` 5, uma sem coordenada, uma com `NUM_ENDERECO` 0) vira 2 endereços com o ponto médio dos apartamentos; `ler_ibge_agregado` num JSON inventado no formato da API com um município em sigilo; `carregar_municipios` grava a chave sem acento e as duas referências
- [ ] **Step 2: Rodar e ver falhar**
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git commit -am "feat(maps): load census addresses and municipality figures"
```

---

### Task 6: Consultas espaciais (medir um ponto)

**Files:**
- Create: `backend/src/radar/adapters/mapas/consultas.py`
- Test: `backend/tests/adapters/banco/test_consultas_mapas.py`

**Interfaces:**
- Consumes: Tasks 1, 2, 4 e 5
- Produces:
  - `fontes_carregadas(conexao) -> set[str]` e `versao_mapas(conexao) -> str | None` (maior `carregada_em` em ISO; `None` sem fonte)
  - `municipio_por_nome(conexao, cidade: str) -> str | None` (por `chave_cidade`)
  - `candidatos(conexao, municipio: str, logradouro: str) -> list[Candidato]`
  - `medir(conexao, ponto: Ponto, municipio: str) -> SinaisLocalizacao`, com o ponto como `ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)`:
    - comércio: `SUM(peso)` com `ST_DWithin(geom::geography, ponto::geography, 1000)` (0 se nada)
    - setor: o que contém o ponto; `urbano` dele; `renda_relativa = renda_media / mediana_renda_setores` do município, com 3 casas (`None` se faltar um dos dois)
    - vila: os 5 polígonos mais perto por `geom <-> ponto`, depois o menor `ST_Distance(geography)`, arredondado em metros (0 dentro)
    - enchente: `None` fora de toda `enchente_cobertura`; senão, se intersecta alguma mancha
    - cidade: `crescimento_pct - crescimento_uf_pct`, `uso_ocasional_pct`, `renda_media / mediana_renda_municipios`
    - cada sinal cuja fonte não está em `fontes_carregadas` é `None` (decisão 4): comércio ← `comercio`; renda ← `renda` e `setores`; vila ← `favelas`; enchente ← `enchente`; setor ← `setores`; cidade ← `municipios`

- [ ] **Step 1: Escrever os testes que falham** (geometrias inventadas perto de lon −51,2 e lat −30,0, carregadas pelas funções das Tasks 4 e 5)

```python
def test_mede_todos_os_sinais(mapas_de_exemplo, engine):
    with engine.connect() as c:
        s = medir(c, Ponto(-51.2000, -30.0000), "4300001")
    assert s.comercio == 12           # 2 lojas + 1 shopping a menos de 1 km
    assert s.distancia_vila_m == 89   # favela começa 0,0008° ao norte
    assert s.enchente is True and s.urbano is True
    assert s.renda_relativa == Decimal("0.700")

def test_sem_fonte_de_comercio_carregada_e_nao_verificado(mapas_sem_comercio, engine): ...
def test_fora_da_cobertura_da_enchente_e_sem_mapa(mapas_de_exemplo, engine): ...
def test_cidade_com_apostrofo_acha_o_codigo(mapas_de_exemplo, engine): ...
def test_cidade_desconhecida_devolve_none(mapas_de_exemplo, engine): ...
```

- [ ] **Step 2: Rodar e ver falhar**
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git add backend/src/radar/adapters/mapas/consultas.py backend/tests/adapters/banco/test_consultas_mapas.py
git commit -m "feat(maps): measure shops, income, favela distance, flood and tract at a point"
```

---

### Task 7: `radar mapas calibrar`

**Files:**
- Create: `backend/src/radar/servicos/localizacao.py`, `backend/src/radar/adapters/mapas/referencias.py`, `backend/referencias.exemplo.toml`
- Modify: `backend/src/radar/cli/main.py`
- Test: `backend/tests/adapters/mapas/test_referencias.py`, `backend/tests/servicos/test_localizacao.py`, `backend/tests/cli/test_mapas_cli.py`

**Interfaces:**
- Consumes: Tasks 1, 2 e 6
- Produces:
  - `medir_endereco(conexao, cidade: str, bairro: str, endereco: str, ponto: Ponto | None = None) -> Medicao`: com `ponto` dado, pula a geocodificação (`PrecisaoEndereco.NUMERO`); senão `municipio_por_nome` → `ler_endereco` → `candidatos` → `escolher_ponto` → `medir`; qualquer passo sem resultado dá `Medicao(NAO_ACHADO, None, None)`
  - `@dataclass(frozen=True) class Referencia`: `nome: str`, `cidade: str`, `bairro: str`, `endereco: str`, `opiniao: Opiniao`, `ponto: Ponto | None`
  - `ler_referencias(caminho: Path) -> list[Referencia]` e `class ReferenciasInvalidas(Exception)` (mensagem pronta: arquivo ausente, TOML inválido, `opiniao` fora de bom/medio/ruim, `lat` sem `lon`). Formato:

```toml
[[lugar]]
nome = "Prefeitura de Porto Alegre"
cidade = "PORTO ALEGRE"
bairro = "CENTRO HISTORICO"
endereco = "PRACA MONTEVIDEO, N. 10"
opiniao = "bom"
# lat = -30.0277   # opcional: com lat e lon, o endereço não é procurado no mapa
# lon = -51.2287
```

  - `mapas_app = typer.Typer(no_args_is_help=True)`, `app.add_typer(mapas_app, name="mapas")`, e `mapas calibrar [--arquivo CAMINHO]` (padrão `dados/localizacao/referencias.toml`): sem mapas carregados, falha com "Mapas não carregados: rode `radar mapas baixar` e `radar mapas carregar`."; para cada lugar imprime nome, opinião, nota (ou "sem nota"), as parcelas (texto e pontos com sinal) e o `TEXTO_PRECISAO`; no fim, os problemas de `conferir_calibracao` ou "Calibração ok: todo bom ficou acima de todo ruim, e nenhum bom ficou fraco.", a `ATRIBUICAO_MAPAS` e o `AVISO_TRIAGEM`. Sai com código 0 nos dois casos.
  - `referencias.exemplo.toml`: só lugares públicos (prefeitura e Mercado Público de Porto Alegre), com o comentário de que o arquivo real vai em `dados/localizacao/` e fica fora do git

- [ ] **Step 1: Escrever os testes que falham**: `ler_referencias` com o arquivo de exemplo e com cada erro; `medir_endereco` (banco de teste com os mapas de exemplo da Task 6) pelo número, por ponto dado e com cidade desconhecida; CLI com `CliRunner` e o `RADAR_DATABASE_URL` do banco de teste: a saída tem a nota, "Calibração ok" ou o problema, a atribuição e o aviso
- [ ] **Step 2: Rodar e ver falhar**
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git commit -am "feat(cli): calibrate the location score against reference places"
```

(Inclua os arquivos novos no `git add` antes do commit.)

---

### Task 8: `radar localizar` e a chamada no `coletar`

**Files:**
- Modify: `backend/src/radar/servicos/localizacao.py`, `backend/src/radar/adapters/banco/repositorio.py`, `backend/src/radar/cli/main.py`
- Test: `backend/tests/adapters/banco/test_medicoes_banco.py`, `backend/tests/servicos/test_localizacao.py`, `backend/tests/cli/test_mapas_cli.py`, `backend/tests/cli/test_coletar.py`

**Interfaces:**
- Consumes: Tasks 3, 6 e 7; `imoveis_ativos` (repositório)
- Produces:
  - `hash_endereco(imovel: Imovel) -> str`: sha256 de `chave_cidade(cidade) | chave_cidade(bairro) | chave_logradouro(endereco)`
  - `medicoes_gravadas(sessao) -> dict[str, tuple[str, str | None]]` (número → hash, versão) e `gravar_medicao(sessao, numero: str, medicao: Medicao, endereco_hash: str, versao_mapas: str, agora: datetime) -> None` (upsert) e `ler_medicao(sessao, numero: str) -> Medicao | None`, no repositório
  - `@dataclass(frozen=True) class ResumoLocalizacao`: `medidos: int`, `ja_medidos: int`, `por_precisao: Mapping[PrecisaoEndereco, int]`, `faltam_fontes: tuple[str, ...]`
  - `localizar(fabrica: sessionmaker[Session], agora: datetime, todos: bool = False) -> ResumoLocalizacao`: sem `enderecos` ou `municipios` carregados, não mede nada e devolve as fontes que faltam; senão mede os imóveis ativos cujo hash ou versão dos mapas mudou (todos, com `todos=True`), em lotes de 100 por transação
  - CLI `localizar [--todos]`: "Localização: 1.291 medidos (900 pelo número, 200 pelo número vizinho, 100 pela rua, 91 não achados); 0 já medidos." ou "Localização: faltam os mapas (enderecos, municipios): rode `radar mapas baixar` e `radar mapas carregar`."
  - `coletar` chama `localizar` no fim, inclusive com `--arquivo` (é consulta local), depois da versão gravada e antes das matrículas; erro do banco na localização é impresso e não derruba a coleta

- [ ] **Step 1: Escrever os testes que falham**: gravar e ler de volta uma medição com todos os sinais e uma `NAO_ACHADO`; `localizar` mede 2 imóveis da fábrica de teste, mede de novo só o que mudou de endereço, mede todos depois de `registrar_fonte` mudar a versão; sem mapas, `faltam_fontes == ("enderecos", "municipios")` e nada gravado; `coletar --arquivo` imprime a linha "Localização: ..."
- [ ] **Step 2: Rodar e ver falhar**
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git commit -am "feat: measure the location of every listed property after each collection"
```

---

### Task 9: `radar mapas baixar`

**Files:**
- Create: `backend/src/radar/adapters/mapas/download.py`
- Modify: `backend/src/radar/cli/main.py`
- Test: `backend/tests/adapters/mapas/test_download.py`, `backend/tests/cli/test_mapas_cli.py`

**Interfaces:**
- Consumes: `USER_AGENT` (`adapters/download_caixa.py`)
- Produces:
  - `@dataclass(frozen=True) class FonteMapa`: `nome: str`, `url: str`, `arquivo: str`, `renovar_dias: int | None` (`None` = baixa uma vez)
  - `FONTES: tuple[FonteMapa, ...]` com as URLs da decisão 1: `cnefe` → `43_RS.zip`; `renda_setores`, `renda_municipios`, `dicionario_renda`; `setores` → `RS_setores_CD2022.gpkg`; `favelas` e `favelas_nao_setorizadas`; `enchente` → `cheias_rhguaiba_2024_db_v14.gpkg`; `osm` → `sul-latest.osm.pbf` (`renovar_dias=30`); `crescimento` → `ibge_4709_crescimento.json` (`localidades=N3[43]|N6[N3[43]]`); `ocasional` → `ibge_4711_uso_ocasional.json`
  - `class StatusDownloadMapa(StrEnum)`: `BAIXADO`, `JA_TINHA`, `ERRO`
  - `baixar_fontes(cliente: httpx.Client, pasta: Path, agora: datetime, fontes: Sequence[FonteMapa] = FONTES, pausa_s: float = 5, dormir: Callable[[float], None] = time.sleep) -> list[tuple[FonteMapa, StatusDownloadMapa, str | None]]`: pula o arquivo que existe e não venceu (`mtime` mais novo que `renovar_dias`); baixa com `cliente.stream` para `arquivo.tmp` e troca no fim; erro (HTTP diferente de 200, rede, disco) apaga o `.tmp`, mantém o antigo e segue para o próximo; pausa só entre downloads de verdade
  - CLI `mapas baixar [--dados-dir]`: avisa antes "Vou baixar cerca de 1 GB de mapas públicos para dados/mapas/." e imprime uma linha por fonte; sai com 1 se alguma deu erro

- [ ] **Step 1: Escrever os testes que falham** (`httpx.MockTransport`, sem rede): baixa e grava; segunda chamada não baixa (`JA_TINHA`) e não dorme; OSM com `mtime` de 31 dias baixa de novo; resposta 500 dá `ERRO` e mantém o arquivo antigo; conexão que cai no meio do corpo (um `httpx.ByteStream` que levanta `httpx.ReadError` depois do primeiro pedaço) não deixa `.tmp` nem estraga o antigo; o User-Agent é o do projeto
- [ ] **Step 2: Rodar e ver falhar**
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git commit -am "feat(maps): download public map sources with resume-safe atomic writes"
```

---

### Task 10: `radar mapas carregar` (conversão no container e carga)

**Files:**
- Create: `backend/src/radar/adapters/mapas/conversao.py`, `backend/src/radar/adapters/mapas/osmconf_radar.ini`, `backend/src/radar/servicos/mapas.py`
- Modify: `backend/src/radar/adapters/ambiente.py`, `backend/src/radar/cli/main.py`, `.env.example`
- Test: `backend/tests/adapters/mapas/test_conversao.py`, `backend/tests/servicos/test_mapas.py`

**Interfaces:**
- Consumes: Tasks 4, 5 e 9; `dividir_comando` (`adapters/ocr.py`)
- Produces:
  - `Ambiente.gdal_comando: str = 'docker run --rm -v "{pasta}:/mapas" -w /mapas ghcr.io/osgeo/gdal:ubuntu-small-3.13.4 ogr2ogr'` (`RADAR_GDAL_COMANDO`; `{pasta}` vira o caminho absoluto de `dados/mapas`; o processo roda com `cwd` nessa pasta, então os caminhos dos argumentos são relativos e o mesmo vale para um `ogr2ogr` instalado)
  - `RECORTE_RS = (-57.7, -33.8, -49.6, -27.0)` (lon mín., lat mín., lon máx., lat máx.)
  - `@dataclass(frozen=True) class Conversao`: `nome: str`, `entrada: str`, `saida: str` (em `convertidos/`), `argumentos: tuple[str, ...]`
  - `CONVERSOES`: todas com `-f CSV -lco GEOMETRY=AS_WKT -t_srs EPSG:4326 -overwrite`:
    - `setores`: `RS_setores_CD2022.gpkg` com `-sql "SELECT CD_SETOR AS codigo, CD_MUN AS municipio, SITUACAO AS situacao FROM RS_setores_CD2022"` (nomes conferidos na Task 11)
    - `favelas` e `favelas_nao_setorizadas`: `/vsizip/<zip>` com `-spat` do `RECORTE_RS`, só a geometria
    - `enchente`: camada `analise_ada_inundacao_20240506`; `enchente_cobertura`: camada `rhguaiba_bacia`
    - `comercio_pontos` e `comercio_areas`: `sul-latest.osm.pbf`, `--config OSM_CONFIG_FILE osmconf_radar.ini`, `-spat` do recorte, `-dialect SQLite -sql` com `shop IS NOT NULL OR amenity IN ('restaurant','cafe','bar','fast_food','pharmacy','bank') OR leisure = 'fitness_centre'`; nas áreas, `ST_PointOnSurface(geometry)`
  - `converter(pasta: Path, comando: str, conversoes: Sequence[Conversao] = CONVERSOES, executar: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run) -> list[Path]`: copia `osmconf_radar.ini` para a pasta, pula a conversão cuja saída é mais nova que a entrada e falha com `ConversaoFalhou` (mensagem com o fim do `stderr`) quando o comando sai com erro ou o `docker` não existe
  - `carregar_mapas(engine: Engine, pasta: Path, comando: str, agora: datetime, so: Sequence[str] = ()) -> dict[str, int]`: converte e carrega na ordem `municipios`, `setores`, `renda`, `enderecos`, `favelas`, `enchente`, `comercio`, cada uma na sua transação, registrando a fonte; arquivo de entrada ausente dá `ArquivoDeMapaAusente("falta dados/mapas/<arquivo>: rode radar mapas baixar")`
  - CLI `mapas carregar [--so NOME]... [--dados-dir]`: uma linha por fonte ("setores: 12.345 linhas"); no fim lembra de rodar `radar localizar`

- [ ] **Step 1: Escrever os testes que falham**: `converter` com um `executar` falso recebe `docker`, `run`, o volume com o caminho absoluto, `ogr2ogr` e os argumentos da conversão; pula a conversão em dia; erro do comando vira `ConversaoFalhou` com o `stderr`; `carregar_mapas` com um conversor falso que grava os CSV inventados das Tasks 4 e 5 enche o banco de teste e registra as 7 fontes; arquivo de entrada ausente dá a mensagem
- [ ] **Step 2: Rodar e ver falhar**
- [ ] **Step 3: Implementar** (o `osmconf_radar.ini` lista `shop`, `amenity` e `leisure` como atributos em `[points]` e `[multipolygons]`)
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git commit -am "feat(maps): convert map files in a GDAL container and load them into PostGIS"
```

---

### Task 11: Conferir os arquivos reais e calibrar (com o autor)

Sem código novo, a não ser o conserto de constantes que não baterem (com o teste correspondente ajustado antes). **Precisa da permissão do autor para baixar cerca de 1 GB.** Tudo roda contra um banco `radar_calibracao` no PostGIS de teste (porta 5433), nunca no banco compartilhado.

- [ ] **Step 1:** `radar mapas baixar --dados-dir <worktree>/dados`
- [ ] **Step 2: Conferir** o separador, o encoding e as colunas do CNEFE; a coluna do código do setor e a da renda média do responsável no dicionário de renda; os nomes dos campos do gpkg de setores (`ogrinfo -so` no container); as camadas da mancha; se as favelas não setorizadas são pontos ou polígonos. Corrigir as constantes que divergirem, com teste.
- [ ] **Step 3:** `alembic upgrade head` e `radar mapas carregar` no `radar_calibracao`; anotar linhas por fonte e o tempo
- [ ] **Step 4: Montar `dados/localizacao/referencias.toml`** com os lugares da spec 6.6 (Menino Deus, Av. Farrapos, Av. Cristóvão Colombo, Av. Independência, Restinga, centro de Viamão, centro de Gramado, centro de Santa Cruz do Sul), com a opinião **dada pelo autor** para cada um
- [ ] **Step 5:** `radar mapas calibrar` e mostrar o resultado ao autor. Se não passar, o autor decide os cortes novos (Task 1, com teste) ou leva o design de volta à conversa, como manda a spec

---

**Andamento em 13/12/2026:**
- Conferidos com o arquivo real: a mancha da UFRGS (camada `analise_ada_inundacao_20240506`, 18.479 polígonos, todos `DN = 1`; a bacia `rhguaiba_bacia` vem em 3D, por isso a conversão usa `-dim XY`), o extrato Sul do OSM (32.184 comércios no recorte do RS, 7 minutos de conversão) e as duas tabelas da API de agregados do IBGE. Vindo de gpkg, o ogr2ogr chama a coluna da geometria de `geom`: a carga trata a primeira coluna como `wkt`.
- Conferência com um lugar público: no Mercado Público de Porto Alegre deu "alagou" e 824 de comércio a até 1 km.
- Faltam: `ftp.ibge.gov.br` e `geoftp.ibge.gov.br` recusaram conexão o dia todo, então CNEFE, setores, renda e favelas ainda não foram conferidos (separador, encoding, nomes das colunas `CD_SETOR`, `CD_MUN`, `SITUACAO`, `V06004`). O merge foi feito antes, com o OK do autor; a conferência e a calibração podem pedir um PR pequeno de ajuste.

### Task 12: Documentação

**Files:**
- Modify: `AGENTS.md`, `README.md`, `.env.example`

- [ ] **Step 1:** `AGENTS.md`: os comandos `mapas baixar`, `mapas carregar [--so]`, `mapas calibrar [--arquivo]` e `localizar [--todos]`; nas armadilhas, que o banco precisa da imagem PostGIS (e o PostGIS de teste na 5433 enquanto o compartilhado não troca), que os mapas ficam em `dados/mapas/` (cerca de 1 GB) e que a conversão roda no container do GDAL
- [ ] **Step 2:** `README.md`: um parágrafo sobre a nota de localização (mapas públicos, sem IA, com a atribuição)
- [ ] **Step 3: Commit**

```bash
git commit -am "docs: location score commands and map sources"
```

---

## Depois do merge (com o autor)

1. Trocar a imagem do banco compartilhado: `docker compose up -d banco` na pasta principal (mesmo volume, mesmo Postgres 18).
2. `uv run python -m alembic upgrade head` (migração 0011).
3. `radar mapas carregar` no banco de verdade e `radar localizar`.
4. Planos 12 (regras no funil) e 13 (tela), se a calibração passou.
