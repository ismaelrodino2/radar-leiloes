"""`carregar_mapas` com um conversor falso e arquivos inventados (nada real)."""

import json
import zipfile
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from sqlalchemy import Engine, text

from radar.adapters.mapas.carga import (
    COLUNA_CODIGO_MUNICIPIO,
    COLUNA_CODIGO_SETOR,
    COLUNA_RENDA_MEDIA,
)
from radar.adapters.mapas.conversao import CONVERSOES, Conversao
from radar.adapters.mapas.download import CNEFE_IPEA, FAVELAS_IPEA, RENDA_IPEA, SETORES_IPEA
from radar.servicos.mapas import ArquivoDeMapaAusente, carregar_mapas
from tests.mapas_exemplo import wkb_quadrado

AGORA = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
QUADRADO = '"POLYGON((-51.21 -30.01,-51.21 -29.99,-51.19 -29.99,-51.19 -30.01,-51.21 -30.01))"'
CONVERTIDOS = {
    "setores": f"WKT,codigo,municipio,situacao\n{QUADRADO},430000000000001,4300001,Urbana\n",
    "setores_ipea": (
        f"WKT,codigo,municipio,situacao\n{QUADRADO},430000105000001.0,4300001.0,Urbana\n"
    ),
    "favelas": f"WKT\n{QUADRADO}\n",
    "favelas_nao_setorizadas": 'WKT\n"POINT (-51.2 -30.0)"\n',
    "enchente": f"WKT\n{QUADRADO}\n",
    "enchente_cobertura": f"WKT\n{QUADRADO}\n",
    "comercio_pontos": 'WKT,shop,amenity,leisure\n"POINT (-51.2 -30.0)",bakery,,\n',
    "comercio_areas": "WKT,shop,amenity,leisure\n",
}


def conversor_falso(pasta: Path, conversoes: Sequence[Conversao]) -> list[Path]:
    saidas = []
    for conversao in conversoes:
        saida = pasta / conversao.saida
        saida.parent.mkdir(parents=True, exist_ok=True)
        saida.write_text(CONVERTIDOS[conversao.nome], encoding="utf-8")
        saidas.append(saida)
    return saidas


def _zip(caminho: Path, conteudo: str) -> None:
    with zipfile.ZipFile(caminho, "w") as z:
        z.writestr(caminho.stem + ".csv", conteudo)


def _agregado(caminho: Path, series: list[tuple[str, str, str]]) -> None:
    dados = [
        {
            "resultados": [
                {
                    "series": [
                        {"localidade": {"id": c, "nome": n}, "serie": {"2022": v}}
                        for c, n, v in series
                    ]
                }
            ]
        }
    ]
    caminho.write_text(json.dumps(dados), encoding="utf-8")


def preparar_pasta(pasta: Path) -> None:
    for conversao in CONVERSOES:
        if conversao.nome != "setores_ipea":
            (pasta / conversao.entrada).write_bytes(b"original")
    _zip(
        pasta / "43_RS.zip",
        "COD_MUNICIPIO;DSC_LOCALIDADE;NOM_TIPO_SEGLOGR;NOM_TITULO_SEGLOGR;NOM_SEGLOGR;"
        "NUM_ENDERECO;LATITUDE;LONGITUDE;NV_GEO_COORD\n"
        "4300001;CENTRO;RUA;;DAS FLORES;10;-30.0;-51.2;1\n",
    )
    _zip(
        pasta / "Agregados_por_setores_renda_responsavel_BR_20260508_csv.zip",
        f"{COLUNA_CODIGO_SETOR};{COLUNA_RENDA_MEDIA}\n430000000000001;1500\n",
    )
    _zip(
        pasta / "Agregados_por_municipios_renda_responsavel_BR_20260508_csv.zip",
        f"{COLUNA_CODIGO_MUNICIPIO};{COLUNA_RENDA_MEDIA}\n4300001;2000\n",
    )
    _agregado(
        pasta / "ibge_4709_crescimento.json",
        [("43", "Rio Grande do Sul", "0.15"), ("4300001", "Cidade Inventada - RS", "1")],
    )
    _agregado(pasta / "ibge_4711_uso_ocasional.json", [("4300001", "Cidade Inventada", "9")])


def test_carrega_tudo_e_registra_as_fontes(mapas_vazios: Engine, tmp_path: Path) -> None:
    preparar_pasta(tmp_path)
    carregadas = carregar_mapas(mapas_vazios, tmp_path, AGORA, converter=conversor_falso)
    linhas = {f: c.linhas for f, c in carregadas.items()}
    assert linhas == {
        "municipios": 1,
        "setores": 1,
        "renda": 1,
        "enderecos": 1,
        "favelas": 2,
        "enchente": 1,
        "comercio": 1,
    }
    with mapas_vazios.connect() as c:
        fontes = set(c.execute(text("SELECT nome FROM mapas.fontes")).scalars())
        mediana = c.execute(
            text("SELECT mediana_renda_setores FROM mapas.municipios WHERE codigo = '4300001'")
        ).scalar()
    assert fontes == set(linhas)
    assert mediana == 1500


def test_carrega_so_o_pedido(mapas_vazios: Engine, tmp_path: Path) -> None:
    preparar_pasta(tmp_path)
    linhas = carregar_mapas(
        mapas_vazios, tmp_path, AGORA, so=["comercio"], converter=conversor_falso
    )
    assert {f: c.linhas for f, c in linhas.items()} == {"comercio": 1}


def test_arquivo_ausente(mapas_vazios: Engine, tmp_path: Path) -> None:
    with pytest.raises(ArquivoDeMapaAusente, match="radar mapas baixar"):
        carregar_mapas(mapas_vazios, tmp_path, AGORA, so=["enderecos"], converter=conversor_falso)


def preparar_copias(pasta: Path) -> None:
    """O IBGE fora: só as cópias do IPEA, a enchente, o OSM e os agregados da API."""
    for conversao in CONVERSOES:
        if conversao.nome.startswith(("enchente", "comercio")):
            (pasta / conversao.entrada).write_bytes(b"original")
    (pasta / SETORES_IPEA).write_bytes(b"copia")
    pq.write_table(
        pa.table(
            {
                "estado": ["RS"],
                "code_muni": pa.array([4300001], pa.int32()),
                "logradouro": ["RUA DAS FLORES"],
                "numero": pa.array([10], pa.int32()),
                "localidade": ["CENTRO"],
                "lon": pa.array([-51.2], pa.float32()),
                "lat": pa.array([-30.0], pa.float32()),
            }
        ),
        pasta / CNEFE_IPEA,
    )
    pq.write_table(
        pa.table(
            {
                "CD_SETOR": [430000105000001.0, 430000105000002.0],
                "CD_UF": pa.array([43, 43], pa.int32()),
                "V06001": pa.array([100, 300], pa.int32()),
                "V06004": [2000.0, 1000.0],
            }
        ),
        pasta / RENDA_IPEA,
    )
    pq.write_table(
        pa.table(
            {
                "abbrev_state": ["RS", "RS"],
                "geometry": pa.array(
                    [wkb_quadrado(-51.2, -30.0), wkb_quadrado(-51.3, -30.1)], pa.binary()
                ),
            }
        ),
        pasta / FAVELAS_IPEA,
    )
    _agregado(
        pasta / "ibge_4709_crescimento.json",
        [("43", "Rio Grande do Sul", "0.15"), ("4300001", "Cidade Inventada - RS", "1")],
    )
    _agregado(pasta / "ibge_4711_uso_ocasional.json", [("4300001", "Cidade Inventada", "9")])


def test_com_o_ibge_fora_carrega_as_copias(mapas_vazios: Engine, tmp_path: Path) -> None:
    preparar_copias(tmp_path)
    linhas = carregar_mapas(mapas_vazios, tmp_path, AGORA, converter=conversor_falso)
    assert {f: c.linhas for f, c in linhas.items()} == {
        "municipios": 1,
        "setores": 1,
        "renda": 1,
        "enderecos": 1,
        "favelas": 2,
        "enchente": 1,
        "comercio": 1,
    }
    assert linhas["enderecos"].arquivo == f"IPEA: {CNEFE_IPEA}"
    assert linhas["setores"].arquivo == f"IPEA: {SETORES_IPEA}"
    assert linhas["renda"].arquivo == f"IPEA: {RENDA_IPEA}"
    assert linhas["favelas"].arquivo == f"IPEA: {FAVELAS_IPEA}"
    assert "aproximada pelos setores" in linhas["municipios"].arquivo
    with mapas_vazios.connect() as c:
        arquivos = {
            str(nome): str(arquivo)
            for nome, arquivo in c.execute(text("SELECT nome, arquivo FROM mapas.fontes"))
        }
        renda_cidade, setor = c.execute(
            text(
                "SELECT m.renda_media, s.codigo FROM mapas.municipios m "
                "JOIN mapas.setores s ON s.municipio = m.codigo"
            )
        ).one()
    assert arquivos == {f: c.arquivo for f, c in linhas.items()}
    assert renda_cidade == Decimal("1250.00")
    assert setor == "430000105000001"


def test_original_na_pasta_ganha_da_copia(mapas_vazios: Engine, tmp_path: Path) -> None:
    preparar_copias(tmp_path)
    preparar_pasta(tmp_path)
    linhas = carregar_mapas(mapas_vazios, tmp_path, AGORA, converter=conversor_falso)
    assert not any(c.arquivo.startswith("IPEA") for c in linhas.values())
    assert linhas["enderecos"].arquivo == "43_RS.zip"
    assert linhas["municipios"].arquivo == "ibge_4709_crescimento.json"


def test_so_um_original_das_favelas_usa_a_copia(mapas_vazios: Engine, tmp_path: Path) -> None:
    preparar_copias(tmp_path)
    (tmp_path / "poligonos_FCUs_shp.zip").write_bytes(b"original")
    linhas = carregar_mapas(
        mapas_vazios, tmp_path, AGORA, so=["favelas"], converter=conversor_falso
    )
    assert linhas["favelas"].arquivo == f"IPEA: {FAVELAS_IPEA}"
