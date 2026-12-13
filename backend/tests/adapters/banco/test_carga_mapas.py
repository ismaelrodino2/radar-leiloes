"""Carga dos mapas no schema `mapas`, com arquivos e geometrias inventados (minúsculos)."""

import zipfile
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import Engine, text

from radar.adapters.mapas.carga import (
    carregar_comercio,
    carregar_enchente,
    carregar_favelas,
    carregar_renda_setores,
    carregar_setores,
    ler_renda,
    registrar_fonte,
)

QUADRADO_A = '"POLYGON((0 0,0 1,1 1,1 0,0 0))"'
QUADRADO_B = '"POLYGON((1 0,1 1,2 1,2 0,1 0))"'


def escrever(caminho: Path, conteudo: str) -> Path:
    caminho.write_text(conteudo, encoding="utf-8")
    return caminho


def setores_csv(tmp_path: Path) -> Path:
    return escrever(
        tmp_path / "setores.csv",
        "WKT,codigo,municipio,situacao\n"
        f"{QUADRADO_A},430000000000001,4300001,Urbana\n"
        f"{QUADRADO_B},430000000000002,4300001,Rural\n",
    )


def test_carrega_setor_urbano_e_rural(mapas_vazios: Engine, tmp_path: Path) -> None:
    with mapas_vazios.begin() as c:
        assert carregar_setores(c, setores_csv(tmp_path)) == 2
        linhas = c.execute(
            text("SELECT codigo, municipio, urbano, ST_GeometryType(geom) FROM mapas.setores")
        ).all()
    assert sorted(linhas) == [
        ("430000000000001", "4300001", True, "ST_MultiPolygon"),
        ("430000000000002", "4300001", False, "ST_MultiPolygon"),
    ]


def test_carregar_de_novo_troca_o_conteudo(mapas_vazios: Engine, tmp_path: Path) -> None:
    with mapas_vazios.begin() as c:
        carregar_setores(c, setores_csv(tmp_path))
    so_um = escrever(
        tmp_path / "um.csv",
        f"WKT,codigo,municipio,situacao\n{QUADRADO_A},430000000000009,4300002,Urbana\n",
    )
    with mapas_vazios.begin() as c:
        assert carregar_setores(c, so_um) == 1
        assert c.execute(text("SELECT codigo FROM mapas.setores")).scalars().all() == [
            "430000000000009"
        ]


def test_renda_em_sigilo_vira_nula(tmp_path: Path) -> None:
    arquivo = tmp_path / "renda.zip"
    with zipfile.ZipFile(arquivo, "w") as z:
        z.writestr(
            "Agregados_por_setores_renda.csv",
            "CD_SETOR;V_RENDA\n430000000000001;1.234,5\n430000000000002;X\n"
            "430000000000003;\n430000000000004;980.25\n",
        )
    assert list(ler_renda(arquivo, "CD_SETOR", "V_RENDA")) == [
        ("430000000000001", Decimal("1234.5")),
        ("430000000000002", None),
        ("430000000000003", None),
        ("430000000000004", Decimal("980.25")),
    ]


def test_renda_entra_no_setor(mapas_vazios: Engine, tmp_path: Path) -> None:
    with mapas_vazios.begin() as c:
        carregar_setores(c, setores_csv(tmp_path))
        gravados = carregar_renda_setores(
            c,
            [
                ("430000000000001", Decimal("2000")),
                ("430000000000002", None),
                ("439999999999999", Decimal("10")),
            ],
        )
        assert gravados == 2
        rendas = c.execute(
            text("SELECT codigo, renda_media FROM mapas.setores ORDER BY codigo")
        ).all()
    assert rendas == [("430000000000001", Decimal("2000.00")), ("430000000000002", None)]


def test_favelas_de_dois_arquivos_e_poligono_invalido(mapas_vazios: Engine, tmp_path: Path) -> None:
    poligonos = escrever(
        tmp_path / "favelas.csv",
        'WKT,nm_fcu\n"POLYGON((0 0,0 1,1 0,1 1,0 0))",Inventada\n',  # gravata: inválido
    )
    pontos = escrever(tmp_path / "nao_setorizadas.csv", 'WKT\n"POINT (0.5 0.5)"\n')
    with mapas_vazios.begin() as c:
        assert carregar_favelas(c, [poligonos, pontos]) == 2
        validas = c.execute(text("SELECT bool_and(ST_IsValid(geom)) FROM mapas.favelas")).scalar()
    assert validas is True


def test_enchente_e_cobertura(mapas_vazios: Engine, tmp_path: Path) -> None:
    manchas = escrever(tmp_path / "manchas.csv", f"WKT,id\n{QUADRADO_A},1\n{QUADRADO_B},2\n")
    cobertura = escrever(tmp_path / "bacia.csv", 'WKT\n"POLYGON((0 0,0 5,5 5,5 0,0 0))"\n')
    with mapas_vazios.begin() as c:
        assert carregar_enchente(c, manchas, cobertura) == (2, 1)


def test_shopping_pesa_dez(mapas_vazios: Engine, tmp_path: Path) -> None:
    pontos = escrever(
        tmp_path / "pontos.csv",
        'WKT,shop,amenity,leisure\n"POINT (0.1 0.1)",bakery,,\n"POINT (0.2 0.2)",mall,,\n',
    )
    areas = escrever(
        tmp_path / "areas.csv",
        'WKT,shop,amenity,leisure\n"POINT (0.3 0.3)",,,fitness_centre\n',
    )
    with mapas_vazios.begin() as c:
        assert carregar_comercio(c, [pontos, areas]) == 3
        assert c.execute(text("SELECT sum(peso) FROM mapas.comercio")).scalar() == 12


def test_registrar_fonte_atualiza(mapas_vazios: Engine) -> None:
    antes = datetime(2026, 12, 1, tzinfo=UTC)
    depois = datetime(2026, 12, 14, tzinfo=UTC)
    with mapas_vazios.begin() as c:
        registrar_fonte(c, "setores", "RS_setores_CD2022.gpkg", 10, antes)
        registrar_fonte(c, "setores", "RS_setores_CD2022.gpkg", 12, depois)
        linhas = c.execute(text("SELECT nome, linhas, carregada_em FROM mapas.fontes")).all()
    assert linhas == [("setores", 12, depois)]
