"""Leitura das cópias do IPEA em Parquet, com arquivos inventados de poucas linhas."""

from decimal import Decimal
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from radar.adapters.mapas.carga import LinhaCnefe, LinhaRenda
from radar.adapters.mapas.ipea import ler_cnefe_ipea, ler_favelas_ipea, ler_renda_ipea
from radar.core.geocodificacao import chave_logradouro
from tests.mapas_exemplo import wkb_quadrado


def gravar(caminho: Path, colunas: dict[str, list[object]]) -> Path:
    pq.write_table(pa.table(colunas), caminho)
    return caminho


def test_cnefe_so_do_rs_com_a_chave_da_rua(tmp_path: Path) -> None:
    caminho = gravar(
        tmp_path / "cnefe.parquet",
        {
            "estado": ["RS", "SP", "RS", "RS"],
            "municipio": ["PORTO ALEGRE", "SAO PAULO", "PORTO ALEGRE", "PORTO ALEGRE"],
            "code_muni": pa.array([4314902, 3550308, 4314902, 4314902], pa.int32()),
            "logradouro": ["AV INDEPENDENCIA", "RUA A", "RUA DAS FLORES", "RUA SEM PONTO"],
            "numero": pa.array([100, 1, None, 5], pa.int32()),
            "localidade": ["INDEPENDÊNCIA", "SE", "CENTRO", "CENTRO"],
            "lon": pa.array([-51.2, -46.6, -51.21, None], pa.float32()),
            "lat": pa.array([-30.03, -23.5, -30.04, None], pa.float32()),
        },
    )
    linhas = list(ler_cnefe_ipea(caminho))
    assert [(e.municipio, e.logradouro, e.numero, e.localidade) for e in linhas] == [
        ("4314902", chave_logradouro("Av. Independência"), 100, "independencia"),
        ("4314902", chave_logradouro("Rua das Flores"), None, "centro"),
    ]
    assert isinstance(linhas[0], LinhaCnefe)
    assert round(linhas[0].lon, 4) == -51.2
    assert round(linhas[0].lat, 4) == -30.03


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
    assert list(ler_renda_ipea(caminho)) == [
        LinhaRenda("430003405000001", 103, Decimal("1987.92")),
        LinhaRenda("430003405000002", 6, None),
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
    assert list(ler_favelas_ipea(caminho)) == [rs.hex()]
