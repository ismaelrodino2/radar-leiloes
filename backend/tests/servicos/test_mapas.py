"""`carregar_mapas` com um conversor falso e arquivos inventados (nada real)."""

import json
import zipfile
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import Engine, text

from radar.adapters.mapas.carga import (
    COLUNA_CODIGO_MUNICIPIO,
    COLUNA_CODIGO_SETOR,
    COLUNA_RENDA_MEDIA,
)
from radar.adapters.mapas.conversao import Conversao, conversoes_para
from radar.adapters.mapas.download import FAVELAS_IPEA, RENDA_IPEA
from radar.core.municipios import UFS
from radar.servicos.mapas import CargaMapas, carregar_mapas
from tests.mapas_exemplo import wkb_quadrado

AGORA = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
QUADRADO = '"POLYGON((-51.21 -30.01,-51.21 -29.99,-51.19 -29.99,-51.19 -30.01,-51.21 -30.01))"'


def _convertido(nome: str, uf: str) -> str:
    cod = UFS[uf]
    return {
        "setores": (
            f"WKT,codigo,municipio,situacao\n{QUADRADO},{cod}0000000000001,{cod}00001,Urbana\n"
        ),
        "setores_ipea": (
            f"WKT,codigo,municipio,situacao\n{QUADRADO},{cod}0000105000001.0,{cod}00001.0,Urbana\n"
        ),
        "favelas": f"WKT\n{QUADRADO}\n",
        "favelas_nao_setorizadas": 'WKT\n"POINT (-51.2 -30.0)"\n',
        "enchente": f"WKT\n{QUADRADO}\n",
        "enchente_cobertura": f"WKT\n{QUADRADO}\n",
        "comercio_pontos": 'WKT,shop,amenity,leisure\n"POINT (-51.2 -30.0)",bakery,,\n',
        "comercio_areas": "WKT,shop,amenity,leisure\n",
    }[nome]


def conversor_falso(pasta: Path, conversoes: Sequence[Conversao]) -> list[Path]:
    saidas = []
    for conversao in conversoes:
        saida = pasta / conversao.saida
        uf = saida.parent.name
        saida.parent.mkdir(parents=True, exist_ok=True)
        saida.write_text(_convertido(conversao.nome, uf), encoding="utf-8")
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


def _agregados(pasta: Path, uf: str) -> None:
    cod = UFS[uf]
    _agregado(
        pasta / f"ibge_4709_crescimento_{uf}.json",
        [(cod, "Estado", "0.15"), (f"{cod}00001", f"Cidade Inventada - {uf}", "1")],
    )
    _agregado(pasta / f"ibge_4711_uso_ocasional_{uf}.json", [(f"{cod}00001", "Cidade", "9")])


def preparar_pasta(pasta: Path, ufs: Sequence[str] = ("RS",)) -> None:
    for uf in ufs:
        for conversao in conversoes_para(uf):
            if conversao.nome != "setores_ipea":
                (pasta / conversao.entrada).write_bytes(b"original")
        _agregados(pasta, uf)
    _zip(
        pasta / "Agregados_por_setores_renda_responsavel_BR_20260508_csv.zip",
        f"{COLUNA_CODIGO_SETOR};{COLUNA_RENDA_MEDIA}\n430000000000001;1500\n420000000000001;900\n",
    )
    _zip(
        pasta / "Agregados_por_municipios_renda_responsavel_BR_20260508_csv.zip",
        f"{COLUNA_CODIGO_MUNICIPIO};{COLUNA_RENDA_MEDIA}\n4300001;2000\n4200001;1000\n",
    )


def _linhas(carga: CargaMapas, uf: str) -> dict[str, int]:
    return {f: c.linhas for f, c in carga.carregadas[uf].items()}


def test_carrega_tudo_e_registra_as_fontes(mapas_vazios: Engine, tmp_path: Path) -> None:
    preparar_pasta(tmp_path)
    carga = carregar_mapas(mapas_vazios, tmp_path, AGORA, ["RS"], converter=conversor_falso)
    assert carga.falhas == {}
    assert _linhas(carga, "RS") == {
        "municipios": 1,
        "setores": 1,
        "renda": 1,
        "favelas": 2,
        "enchente": 1,
        "comercio": 1,
    }
    with mapas_vazios.connect() as c:
        fontes = set(c.execute(text("SELECT nome FROM mapas.fontes WHERE uf = 'RS'")).scalars())
        mediana = c.execute(
            text("SELECT mediana_renda_setores FROM mapas.municipios WHERE codigo = '4300001'")
        ).scalar()
    assert fontes == set(_linhas(carga, "RS"))
    assert mediana == 1500


def test_dois_estados_e_enchente_so_no_rs(mapas_vazios: Engine, tmp_path: Path) -> None:
    preparar_pasta(tmp_path, ("RS", "SC"))
    carga = carregar_mapas(mapas_vazios, tmp_path, AGORA, ["RS", "SC"], converter=conversor_falso)
    assert carga.falhas == {}
    assert "enchente" not in carga.carregadas["SC"]
    assert _linhas(carga, "SC")["setores"] == 1
    with mapas_vazios.connect() as c:
        por_uf = c.execute(
            text("SELECT uf, count(*) FROM mapas.fontes GROUP BY 1 ORDER BY 1")
        ).all()
        renda_sc = c.execute(
            text("SELECT renda_media FROM mapas.setores WHERE codigo = '420000000000001'")
        ).scalar()
    assert por_uf == [("RS", 6), ("SC", 5)]
    assert renda_sc == 900


def test_estado_que_falha_nao_apaga_os_outros(mapas_vazios: Engine, tmp_path: Path) -> None:
    preparar_pasta(tmp_path, ("RS", "SC"))
    carregar_mapas(mapas_vazios, tmp_path, AGORA, ["RS", "SC"], converter=conversor_falso)
    (tmp_path / "SC_setores_CD2022.gpkg").unlink()
    carga = carregar_mapas(mapas_vazios, tmp_path, AGORA, ["SC", "RS"], converter=conversor_falso)
    fonte, erro = carga.falhas["SC"]
    assert fonte == "setores"
    assert "SC_setores_CD2022.gpkg" in str(erro)
    assert set(carga.carregadas["RS"]) == {
        "municipios",
        "setores",
        "renda",
        "favelas",
        "enchente",
        "comercio",
    }
    with mapas_vazios.connect() as c:
        codigos = c.execute(text("SELECT codigo FROM mapas.setores ORDER BY 1")).scalars().all()
    assert codigos == ["420000000000001", "430000000000001"]


def test_carrega_so_o_pedido(mapas_vazios: Engine, tmp_path: Path) -> None:
    preparar_pasta(tmp_path)
    carregar_mapas(mapas_vazios, tmp_path, AGORA, ["RS"], so=["setores"], converter=conversor_falso)
    carga = carregar_mapas(
        mapas_vazios, tmp_path, AGORA, ["RS"], so=["comercio"], converter=conversor_falso
    )
    assert _linhas(carga, "RS") == {"comercio": 1}


def test_arquivo_ausente(mapas_vazios: Engine, tmp_path: Path) -> None:
    carga = carregar_mapas(
        mapas_vazios, tmp_path, AGORA, ["RS"], so=["municipios"], converter=conversor_falso
    )
    assert "radar mapas baixar" in str(carga.falhas["RS"][1])


def preparar_copias(pasta: Path) -> None:
    """O IBGE fora: só as cópias do IPEA, a enchente, o OSM e os agregados da API."""
    for conversao in conversoes_para("RS"):
        if conversao.nome.startswith(("enchente", "comercio")):
            (pasta / conversao.entrada).write_bytes(b"original")
    (pasta / "43census_tract_2022.gpkg").write_bytes(b"copia")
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
                # A segunda favela cai fora dos setores do RS: não entra.
                "abbrev_state": ["RS", "RS"],
                "geometry": pa.array(
                    [wkb_quadrado(-51.2, -30.0), wkb_quadrado(-51.3, -30.1)], pa.binary()
                ),
            }
        ),
        pasta / FAVELAS_IPEA,
    )
    _agregados(pasta, "RS")


def test_com_o_ibge_fora_carrega_as_copias(mapas_vazios: Engine, tmp_path: Path) -> None:
    preparar_copias(tmp_path)
    carga = carregar_mapas(mapas_vazios, tmp_path, AGORA, ["RS"], converter=conversor_falso)
    linhas = carga.carregadas["RS"]
    assert _linhas(carga, "RS") == {
        "municipios": 1,
        "setores": 1,
        "renda": 1,
        "favelas": 1,
        "enchente": 1,
        "comercio": 1,
    }
    assert linhas["setores"].arquivo == "IPEA: 43census_tract_2022.gpkg"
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
    carga = carregar_mapas(mapas_vazios, tmp_path, AGORA, ["RS"], converter=conversor_falso)
    linhas = carga.carregadas["RS"]
    assert not any(c.arquivo.startswith("IPEA") for c in linhas.values())
    assert linhas["setores"].arquivo == "RS_setores_CD2022.gpkg"
    assert linhas["municipios"].arquivo == "ibge_4709_crescimento_RS.json"


def test_so_um_original_das_favelas_usa_a_copia(mapas_vazios: Engine, tmp_path: Path) -> None:
    preparar_copias(tmp_path)
    (tmp_path / "poligonos_FCUs_shp.zip").write_bytes(b"original")
    carregar_mapas(mapas_vazios, tmp_path, AGORA, ["RS"], so=["setores"], converter=conversor_falso)
    carga = carregar_mapas(
        mapas_vazios, tmp_path, AGORA, ["RS"], so=["favelas"], converter=conversor_falso
    )
    assert carga.carregadas["RS"]["favelas"].arquivo == f"IPEA: {FAVELAS_IPEA}"
