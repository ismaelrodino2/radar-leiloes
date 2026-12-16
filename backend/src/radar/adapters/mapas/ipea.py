"""Leitura das cópias do Censo 2022 que o IPEA publica em Parquet (geobr e censobr), a reserva de
quando o IBGE não responde.

Os arquivos são do Brasil inteiro: o filtro do estado vai para o pyarrow, que pula os grupos de
linhas de outros estados, e a leitura sai em lotes, sem o país inteiro na memória.
"""

import math
from collections.abc import Iterator, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

import pyarrow.dataset as ds

from radar.adapters.mapas.carga import LinhaRenda, codigo_uf

LOTE = 50_000


def _linhas(caminho: Path, colunas: Sequence[str], filtro: Any) -> Iterator[dict[str, Any]]:
    dataset = ds.dataset(caminho, format="parquet")
    for lote in dataset.to_batches(columns=list(colunas), filter=filtro, batch_size=LOTE):
        dados = lote.to_pydict()
        for valores in zip(*(dados[c] for c in colunas), strict=True):
            yield dict(zip(colunas, valores, strict=True))


def _codigo(valor: float | int) -> str:
    """Código do IBGE gravado como número real (430003405000001.0) volta a ser texto."""
    return str(int(valor))


def _decimal(valor: float | None) -> Decimal | None:
    if valor is None or math.isnan(valor):
        return None
    return Decimal(str(valor))


def ler_renda_ipea(parquet: Path, uf: str) -> Iterator[LinhaRenda]:
    """Renda do responsável por setor do estado (censobr): as mesmas colunas do IBGE."""
    colunas = ("CD_SETOR", "V06001", "V06004")
    filtro = ds.field("CD_UF") == int(codigo_uf(uf))
    for linha in _linhas(parquet, colunas, filtro):
        yield LinhaRenda(_codigo(linha["CD_SETOR"]), linha["V06001"], _decimal(linha["V06004"]))


def ler_favelas_ipea(parquet: Path, uf: str) -> Iterator[str]:
    """Polígonos das favelas do estado (setorizadas e não setorizadas), em WKB hexadecimal."""
    for linha in _linhas(parquet, ("geometry",), ds.field("abbrev_state") == uf.upper()):
        if linha["geometry"]:
            yield bytes(linha["geometry"]).hex()
