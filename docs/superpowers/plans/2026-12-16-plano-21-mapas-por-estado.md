# Plano 21: mapas por estado e ponto pelo Nominatim

Spec: `docs/superpowers/specs/2026-12-16-mapas-por-estado-design.md`. Branch `feat/maps-per-state-nominatim`. TDD em cada tarefa: teste visto falhando, código mínimo, `ruff`, `mypy` e `pytest` verdes.

## Tarefa 1: migração 0019

- `mapas.enderecos` sai; `medicoes_localizacao.enderecos_reserva` sai.
- `uf` em `mapas.fontes` e `mapas.referencias` (na chave primária; linhas antigas = RS), em `mapas.municipios` (única com `chave`), `favelas`, `comercio`, `enchente`, `enchente_cobertura`. Sai o índice `comercio_geom`.
- Tabela `geocodificacoes (chave varchar(64) PK, precisao, lon, lat, consultado_em)`.
- Teste: upgrade e downgrade no banco de teste (o `conftest` já sobe até a `head`).

## Tarefa 2: regra pura do Nominatim (`core/geocodificacao.py`)

- `ResultadoGeocoder` (lon, lat, categoria, número da casa, cidade, ISO da UF) e `precisao_do_geocoder(numero, uf, cidade, resultados) -> (PrecisaoEndereco, Ponto | None)`.
- `NOMES_UF` em `core/municipios.py`.
- Sai `escolher_ponto`, `Candidato`; sai `enderecos_reserva` do core e das regras.

## Tarefa 3: adapter do Nominatim (`adapters/nominatim.py`)

- `Nominatim(cliente, url, intervalo_s=1.1, dormir, relogio)`: `buscar(numero, logradouro, cidade, uf) -> list[ResultadoGeocoder]`; espera entre consultas; `GeocoderFalhou` em erro de rede ou status diferente de 200.
- `RADAR_NOMINATIM_URL` no `Ambiente` e no `.env.example`.
- Testes com `httpx.MockTransport`.

## Tarefa 4: cache e lock (`adapters/banco/repositorio.py`)

- `geocodificacao_gravada(sessao, chave)`, `gravar_geocodificacao(...)`; `trava_geocoder(engine)` com `pg_try_advisory_lock`.

## Tarefa 5: `servicos/localizacao.py`

- `medir_endereco` consulta o cache, depois o geocodificador; sem resposta (falha ou sem lock) não grava medição.
- `localizar(fabrica, agora, todos, geocodificador)`: o resumo conta os pendentes do geocodificador.
- Imóvel de UF sem mapa: não consulta.

## Tarefa 6: download por estado

- `fontes_para(ufs)`: setores, agregados do IBGE por UF; renda e favelas nacionais; OSM por região; enchente só com RS. Sem CNEFE.

## Tarefa 7: conversão por estado

- `conversoes_para(uf)`: setores (ou cópia), favelas (recorte do estado), comércio (recorte do estado no pbf da região), enchente (RS). Saídas em `convertidos/<UF>/`.

## Tarefa 8: carga por estado

- `carregar_*` recebem a UF e apagam só o estado; setores simplificados; comércio e favelas só dentro dos setores do estado; referências por estado.
- `carregar_mapas(engine, pasta, agora, ufs, so=...)`: cada estado e fonte na sua transação; um estado que falha não apaga os outros e o erro é relatado no fim.

## Tarefa 9: consultas e API

- `_cidade` usa as referências da UF do município; `ufs_com_mapa(conexao)`; `montar_item` recebe as UFs com mapa.

## Tarefa 10: CLI e documentação

- `mapas baixar` e `mapas carregar` usam os estados da configuração (`--uf` para escolher); `localizar` usa o Nominatim.
- AGENTS.md, README se citar o CNEFE.

## Tarefa 11: rodar de verdade

- Baixar, carregar os quatro estados, medir o tamanho do banco, `localizar --todos` em segundo plano, conferir o mapa da página.
