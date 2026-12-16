"""Leitura das cópias do IPEA em Parquet, com arquivos inventados de poucas linhas."""

from decimal import Decimal
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from radar.adapters.mapas.carga import LinhaRenda
from radar.adapters.mapas.ipea import ler_favelas_ipea, ler_renda_ipea
from tests.mapas_exemplo import wkb_quadrado


def gravar(caminho: Path, colunas: dict[str, list[object]]) -> Path:
    pq.write_table(pa.table(colunas), caminho)
    return caminho


def test_renda_dos_setores_do_rs_com_codigo_de_15_digitos(tmp_path: Path) -> None:
    caminho = gravar(
        tmp_path / "renda.parquet",
        {
            "CD_SETOR": [430003405000001.0, 355030805000001.0, 430003405000002.0],
            "CD_UF": pa.array([43, 35, 43], pa.int32()),
            "V06001": pa.array([103, 50, 6], pa.int32()),
            "V06004": [1987.92, 3000.0, None],
        },
    )
    assert list(ler_renda_ipea(caminho, "RS")) == [
        LinhaRenda("430003405000001", 103, Decimal("1987.92")),
        LinhaRenda("430003405000002", 6, None),
    ]
    assert list(ler_renda_ipea(caminho, "SP")) == [
        LinhaRenda("355030805000001", 50, Decimal("3000.0")),
    ]


def test_favelas_do_rs_em_wkb_hex(tmp_path: Path) -> None:
    rs, sp = wkb_quadrado(-51.2, -30.0), wkb_quadrado(-46.6, -23.5)
    caminho = gravar(
        tmp_path / "favelas.parquet",
        {
            "code_muni": [4314902.0, 3550308.0],
            "abbrev_state": ["RS", "SP"],
            "geometry": pa.array([rs, sp], pa.binary()),
        },
    )
    assert list(ler_favelas_ipea(caminho, "RS")) == [rs.hex()]
    assert list(ler_favelas_ipea(caminho, "sp")) == [sp.hex()]
