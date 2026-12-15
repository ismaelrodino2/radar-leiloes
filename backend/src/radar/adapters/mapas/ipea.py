"""Leitura das cópias do Censo 2022 que o IPEA publica em Parquet (geobr, censobr e
padronizacao_cnefe), a reserva de quando o IBGE não responde.

Os arquivos são do Brasil inteiro: o filtro do RS vai para o pyarrow, que pula os grupos de
linhas de outros estados, e a leitura sai em lotes, sem o país inteiro na memória.
"""

import math
from collections.abc import Iterator, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

import pyarrow.dataset as ds

from radar.adapters.mapas.carga import LinhaCnefe, LinhaRenda
from radar.core.geocodificacao import chave_cidade, chave_logradouro

LOTE = 50_000
UF_RS = 43
SIGLA_RS = "RS"


def _linhas(caminho: Path, colunas: Sequence[str], filtro: Any) -> Iterator[dict[str, Any]]:
    dataset = ds.dataset(caminho, format="parquet")
    for lote in dataset.to_batches(columns=list(colunas), filter=filtro, batch_size=LOTE):
        dados = lote.to_pydict()
        for valores in zip(*(dados[c] for c in colunas), strict=True):
            yield dict(zip(colunas, valores, strict=True))


def _codigo(valor: float | int) -> str:
    """Código do IBGE gravado como número real (430003405000001.0) volta a ser texto."""
    return str(int(valor))


def ler_cnefe_ipea(parquet: Path) -> Iterator[LinhaCnefe]:
    """Endereços do RS da cópia agregada por número (`municipio_logradouro_numero_cep_...`)."""
    colunas = ("code_muni", "logradouro", "numero", "localidade", "lon", "lat")
    for linha in _linhas(parquet, colunas, ds.field("estado") == SIGLA_RS):
        lon, lat = linha["lon"], linha["lat"]
        logradouro = chave_logradouro(linha["logradouro"] or "")
        if lon is None or lat is None or not logradouro:
            continue
        yield LinhaCnefe(
            _codigo(linha["code_muni"]),
            logradouro,
            linha["numero"] or None,
            chave_cidade(linha["localidade"] or ""),
            float(lon),
            float(lat),
        )


def _decimal(valor: float | None) -> Decimal | None:
    if valor is None or math.isnan(valor):
        return None
    return Decimal(str(valor))


def ler_renda_ipea(parquet: Path) -> Iterator[LinhaRenda]:
    """Renda do responsável por setor do RS (censobr): as mesmas colunas do IBGE."""
    colunas = ("CD_SETOR", "V06001", "V06004")
    for linha in _linhas(parquet, colunas, ds.field("CD_UF") == UF_RS):
        yield LinhaRenda(_codigo(linha["CD_SETOR"]), linha["V06001"], _decimal(linha["V06004"]))


def ler_favelas_ipea(parquet: Path) -> Iterator[str]:
    """Polígonos das favelas do RS (setorizadas e não setorizadas), em WKB hexadecimal."""
    for linha in _linhas(parquet, ("geometry",), ds.field("abbrev_state") == SIGLA_RS):
        if linha["geometry"]:
            yield bytes(linha["geometry"]).hex()
