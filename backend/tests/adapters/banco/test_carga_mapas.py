"""Carga dos mapas no schema `mapas`, com arquivos e geometrias inventados (minúsculos)."""

import json
import zipfile
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import Engine, text

from radar.adapters.mapas.carga import (
    LinhaRenda,
    carregar_comercio,
    carregar_enchente,
    carregar_favelas,
    carregar_favelas_wkb,
    carregar_municipios,
    carregar_renda_setores,
    carregar_setores,
    ler_ibge_agregado,
    ler_renda,
    ler_renda_completa,
    registrar_fonte,
    renda_municipios_pelos_setores,
)
from tests.mapas_exemplo import wkb_quadrado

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
        assert carregar_setores(c, "RS", setores_csv(tmp_path)) == 2
        linhas = c.execute(
            text("SELECT codigo, municipio, urbano, ST_GeometryType(geom) FROM mapas.setores")
        ).all()
    assert sorted(linhas) == [
        ("430000000000001", "4300001", True, "ST_MultiPolygon"),
        ("430000000000002", "4300001", False, "ST_MultiPolygon"),
    ]


def test_carregar_de_novo_troca_o_conteudo(mapas_vazios: Engine, tmp_path: Path) -> None:
    with mapas_vazios.begin() as c:
        carregar_setores(c, "RS", setores_csv(tmp_path))
    so_um = escrever(
        tmp_path / "um.csv",
        f"WKT,codigo,municipio,situacao\n{QUADRADO_A},430000000000009,4300002,Urbana\n",
    )
    with mapas_vazios.begin() as c:
        assert carregar_setores(c, "RS", so_um) == 1
        assert c.execute(text("SELECT codigo FROM mapas.setores")).scalars().all() == [
            "430000000000009"
        ]


def test_setor_sem_municipio_fica_de_fora(mapas_vazios: Engine, tmp_path: Path) -> None:
    # A malha original do IBGE traz as lagoas (Patos, Mirim) como polígonos sem município.
    arquivo = escrever(
        tmp_path / "setores.csv",
        "WKT,codigo,municipio,situacao\n"
        f"{QUADRADO_A},430000000000001,4300001,Urbana\n"
        f"{QUADRADO_B},430000100000000,,\n",
    )
    with mapas_vazios.begin() as c:
        assert carregar_setores(c, "RS", arquivo) == 1
        codigos = c.execute(text("SELECT codigo FROM mapas.setores")).scalars().all()
    assert codigos == ["430000000000001"]


def test_setor_em_dois_pedacos_vira_um_so(mapas_vazios: Engine, tmp_path: Path) -> None:
    # A malha original do IBGE traz alguns setores em mais de uma linha (um pedaço em cada).
    arquivo = escrever(
        tmp_path / "setores.csv",
        "WKT,codigo,municipio,situacao\n"
        f"{QUADRADO_A},431490205001131,4314902,Urbana\n"
        f'"POLYGON((5 5,5 6,6 6,6 5,5 5))",431490205001131,4314902,Urbana\n',
    )
    with mapas_vazios.begin() as c:
        assert carregar_setores(c, "RS", arquivo) == 1
        linha = c.execute(
            text(
                "SELECT codigo, municipio, urbano, ST_NumGeometries(geom), ST_Area(geom) "
                "FROM mapas.setores"
            )
        ).one()
    assert tuple(linha) == ("431490205001131", "4314902", True, 2, 2.0)


def test_codigo_de_setor_gravado_como_numero_real(mapas_vazios: Engine, tmp_path: Path) -> None:
    reais = escrever(
        tmp_path / "setores_ipea.csv",
        "WKT,codigo,municipio,situacao\n"
        f"{QUADRADO_A},430003405000001.0,4300034.0,Urbana\n"
        f"{QUADRADO_B},4.30003405000002e+14,4300034,\n",
    )
    with mapas_vazios.begin() as c:
        assert carregar_setores(c, "RS", reais) == 2
        linhas = c.execute(
            text("SELECT codigo, municipio, urbano FROM mapas.setores ORDER BY codigo")
        ).all()
    assert linhas == [
        ("430003405000001", "4300034", True),
        ("430003405000002", "4300034", None),
    ]


def test_renda_completa_do_csv_do_ibge(tmp_path: Path) -> None:
    arquivo = tmp_path / "renda.zip"
    with zipfile.ZipFile(arquivo, "w") as z:
        z.writestr(
            "renda.csv",
            "CD_SETOR;V06001;V06004\n430000000000001;103;1.987,92\n430000000000002;6;X\n",
        )
    assert list(ler_renda_completa(arquivo)) == [
        LinhaRenda("430000000000001", 103, Decimal("1987.92")),
        LinhaRenda("430000000000002", 6, None),
    ]


def test_renda_da_cidade_pela_media_ponderada_dos_setores() -> None:
    linhas = [
        LinhaRenda("430003405000001", 100, Decimal("2000")),
        LinhaRenda("430003405000002", 300, Decimal("1000")),
        LinhaRenda("430003405000003", 50, None),  # sigilo: fora da soma e do peso
        LinhaRenda("430003405000004", None, Decimal("9000")),  # sem peso: fora
        LinhaRenda("431490205000001", 10, Decimal("3333.333")),
        LinhaRenda("431490205000002", 0, None),
    ]
    assert dict(renda_municipios_pelos_setores(linhas)) == {
        "4300034": Decimal("1250.00"),
        "4314902": Decimal("3333.33"),
    }


def test_favelas_do_ipea_em_wkb(mapas_vazios: Engine, tmp_path: Path) -> None:
    setor = escrever(
        tmp_path / "s.csv",
        'WKT,codigo,municipio,situacao\n"POLYGON((-52 -31,-52 -29,-50 -29,-50 -31,-52 -31))",'
        "430000000000001,4300001,Urbana\n",
    )
    with mapas_vazios.begin() as c:
        carregar_setores(c, "RS", setor)
        assert carregar_favelas_wkb(c, "RS", [wkb_quadrado(-51.2, -30.0).hex()]) == 1
        srid, x = c.execute(
            text("SELECT ST_SRID(geom), round(ST_XMin(geom)::numeric, 4) FROM mapas.favelas")
        ).one()
    assert (srid, x) == (4326, Decimal("-51.2000"))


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


def test_renda_dos_municipios_vem_em_latin1(tmp_path: Path) -> None:
    # O CSV real do IBGE por município vem em Latin-1 ("Espigão D'Oeste"), com vírgula decimal.
    arquivo = tmp_path / "renda_municipios.zip"
    with zipfile.ZipFile(arquivo, "w") as z:
        z.writestr(
            "Agregados_por_municipios_renda_responsavel_BR.csv",
            '"CD_MUN";"NM_MUN";"V06004"\r\n"1100098";"Espigão D\'Oeste";"2236,32"\r\n'.encode(
                "latin-1"
            ),
        )
    assert list(ler_renda(arquivo, "CD_MUN", "V06004")) == [("1100098", Decimal("2236.32"))]


def test_renda_entra_no_setor(mapas_vazios: Engine, tmp_path: Path) -> None:
    with mapas_vazios.begin() as c:
        carregar_setores(c, "RS", setores_csv(tmp_path))
        gravados = carregar_renda_setores(
            c,
            "RS",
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
        carregar_setores(c, "RS", setores_csv(tmp_path))
        assert carregar_favelas(c, "RS", [poligonos, pontos]) == 2
        validas = c.execute(text("SELECT bool_and(ST_IsValid(geom)) FROM mapas.favelas")).scalar()
    assert validas is True


def test_enchente_e_cobertura(mapas_vazios: Engine, tmp_path: Path) -> None:
    manchas = escrever(tmp_path / "manchas.csv", f"WKT,id\n{QUADRADO_A},1\n{QUADRADO_B},2\n")
    cobertura = escrever(tmp_path / "bacia.csv", 'WKT\n"POLYGON((0 0,0 5,5 5,5 0,0 0))"\n')
    with mapas_vazios.begin() as c:
        assert carregar_enchente(c, manchas, cobertura) == (2, 1)


def test_geometria_com_nome_do_gpkg(mapas_vazios: Engine, tmp_path: Path) -> None:
    # Vindo de gpkg, o ogr2ogr põe o nome da coluna de geometria ("geom") no lugar de "WKT".
    manchas = escrever(tmp_path / "manchas.csv", f"geom,nome\n{QUADRADO_A},rio\n")
    cobertura = escrever(tmp_path / "bacia.csv", 'geom,nome\n"POLYGON((0 0,0 5,5 5,5 0,0 0))",x\n')
    with mapas_vazios.begin() as c:
        assert carregar_enchente(c, manchas, cobertura) == (1, 1)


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
        carregar_setores(c, "RS", setores_csv(tmp_path))
        assert carregar_comercio(c, "RS", [pontos, areas]) == 3
        assert c.execute(text("SELECT sum(peso) FROM mapas.comercio")).scalar() == 12


def test_registrar_fonte_atualiza(mapas_vazios: Engine) -> None:
    antes = datetime(2026, 12, 1, tzinfo=UTC)
    depois = datetime(2026, 12, 14, tzinfo=UTC)
    with mapas_vazios.begin() as c:
        registrar_fonte(c, "setores", "RS", "RS_setores_CD2022.gpkg", 10, antes)
        registrar_fonte(c, "setores", "RS", "RS_setores_CD2022.gpkg", 12, depois)
        registrar_fonte(c, "setores", "SC", "SC_setores_CD2022.gpkg", 7, depois)
        linhas = c.execute(
            text("SELECT nome, uf, linhas, carregada_em FROM mapas.fontes ORDER BY uf")
        ).all()
    assert linhas == [("setores", "RS", 12, depois), ("setores", "SC", 7, depois)]


def agregado_json(caminho: Path, variavel: str, series: list[tuple[str, str, str]]) -> Path:
    resultado = [
        {
            "id": variavel,
            "resultados": [
                {
                    "classificacoes": [],
                    "series": [
                        {
                            "localidade": {"id": codigo, "nivel": {"id": nivel}, "nome": nome},
                            "serie": {"2022": valor},
                        }
                        for codigo, nome, valor in series
                        for nivel in ["N3" if len(codigo) == 2 else "N6"]
                    ],
                }
            ],
        }
    ]
    caminho.write_text(json.dumps(resultado), encoding="utf-8")
    return caminho


def test_le_agregado_do_ibge(tmp_path: Path) -> None:
    arquivo = agregado_json(
        tmp_path / "crescimento.json",
        "10605",
        [("43", "Rio Grande do Sul", "0.15"), ("4300001", "Cidade Inventada - RS", "-")],
    )
    assert ler_ibge_agregado(arquivo) == {
        "43": ("Rio Grande do Sul", Decimal("0.15")),
        "4300001": ("Cidade Inventada", None),
    }


def test_carrega_municipios_e_referencias(mapas_vazios: Engine, tmp_path: Path) -> None:
    crescimento = agregado_json(
        tmp_path / "c.json",
        "10605",
        [
            ("43", "Rio Grande do Sul", "0.15"),
            ("4300001", "Sant'Ana Inventada - RS", "1.20"),
            ("4300002", "Vila Parada - RS", "-0.40"),
        ],
    )
    ocasional = agregado_json(
        tmp_path / "o.json",
        "1000617",
        [("4300001", "Sant'Ana Inventada - RS", "25.5"), ("4300002", "Vila Parada - RS", "3.1")],
    )
    renda = [("4300001", Decimal("3000")), ("4300002", Decimal("1000"))]
    with mapas_vazios.begin() as c:
        assert carregar_municipios(c, "RS", crescimento, ocasional, renda) == 2
        municipios = c.execute(
            text(
                "SELECT codigo, nome, chave, crescimento_pct, uso_ocasional_pct, renda_media "
                "FROM mapas.municipios ORDER BY codigo"
            )
        ).all()
        referencias: dict[str, Decimal] = {
            chave: valor
            for chave, valor in c.execute(
                text("SELECT chave, valor FROM mapas.referencias WHERE uf = 'RS'")
            )
        }
    assert municipios[0] == (
        "4300001",
        "Sant'Ana Inventada",
        "santana inventada",
        Decimal("1.20"),
        Decimal("25.50"),
        Decimal("3000.00"),
    )
    assert referencias == {
        "crescimento_uf_pct": Decimal("0.15"),
        "mediana_renda_municipios": Decimal("2000"),
    }


SETOR_SC = '"POLYGON((5 0,5 1,6 1,6 0,5 0))"'


def _dois_estados(engine: Engine, tmp_path: Path) -> None:
    sc = escrever(
        tmp_path / "sc.csv",
        f"WKT,codigo,municipio,situacao\n{SETOR_SC},420000000000001,4200001,Urbana\n",
    )
    with engine.begin() as c:
        carregar_setores(c, "RS", setores_csv(tmp_path))
        carregar_setores(c, "SC", sc)


def test_carregar_um_estado_nao_mexe_no_outro(mapas_vazios: Engine, tmp_path: Path) -> None:
    _dois_estados(mapas_vazios, tmp_path)
    so_um = escrever(
        tmp_path / "um.csv",
        f"WKT,codigo,municipio,situacao\n{QUADRADO_A},430000000000009,4300002,Urbana\n",
    )
    with mapas_vazios.begin() as c:
        assert carregar_setores(c, "RS", so_um) == 1
        codigos = c.execute(text("SELECT codigo FROM mapas.setores ORDER BY 1")).scalars().all()
    assert codigos == ["420000000000001", "430000000000009"]


def test_setor_de_outro_estado_no_arquivo_fica_de_fora(
    mapas_vazios: Engine, tmp_path: Path
) -> None:
    misturado = escrever(
        tmp_path / "m.csv",
        "WKT,codigo,municipio,situacao\n"
        f"{QUADRADO_A},430000000000001,4300001,Urbana\n"
        f"{SETOR_SC},420000000000001,4200001,Urbana\n",
    )
    with mapas_vazios.begin() as c:
        assert carregar_setores(c, "RS", misturado) == 1


def test_comercio_e_favela_ficam_no_estado_onde_caem(mapas_vazios: Engine, tmp_path: Path) -> None:
    _dois_estados(mapas_vazios, tmp_path)
    # O recorte retangular de cada estado pega um pouco do vizinho: cada ponto entra uma vez.
    pontos = escrever(
        tmp_path / "pontos.csv",
        'WKT,shop,amenity,leisure\n"POINT (0.5 0.5)",bakery,,\n"POINT (5.5 0.5)",bakery,,\n'
        '"POINT (3 3)",bakery,,\n',
    )
    favelas = escrever(
        tmp_path / "favelas.csv",
        'WKT\n"POLYGON((0.1 0.1,0.1 0.2,0.2 0.2,0.2 0.1,0.1 0.1))"\n'
        '"POLYGON((5.1 0.1,5.1 0.2,5.2 0.2,5.2 0.1,5.1 0.1))"\n',
    )
    with mapas_vazios.begin() as c:
        assert carregar_comercio(c, "RS", [pontos]) == 1
        assert carregar_comercio(c, "SC", [pontos]) == 1
        assert carregar_favelas(c, "RS", [favelas]) == 1
        assert carregar_favelas(c, "SC", [favelas]) == 1
        assert carregar_comercio(c, "RS", [pontos]) == 1
        por_uf = c.execute(text("SELECT uf, count(*) FROM mapas.comercio GROUP BY 1 ORDER BY 1"))
        assert por_uf.all() == [("RS", 1), ("SC", 1)]


def test_municipios_e_reguas_por_estado(mapas_vazios: Engine, tmp_path: Path) -> None:
    rs = agregado_json(
        tmp_path / "rs.json",
        "10605",
        [("43", "Rio Grande do Sul", "0.15"), ("4300001", "Bom Jesus - RS", "1.20")],
    )
    sc = agregado_json(
        tmp_path / "sc.json",
        "10605",
        [("42", "Santa Catarina", "1.66"), ("4200001", "Bom Jesus - SC", "2.00")],
    )
    vazio = agregado_json(tmp_path / "o.json", "1000617", [])
    with mapas_vazios.begin() as c:
        carregar_municipios(c, "RS", rs, vazio, [("4300001", Decimal(1000))])
        carregar_municipios(c, "SC", sc, vazio, [("4200001", Decimal(3000))])
        carregar_municipios(c, "RS", rs, vazio, [("4300001", Decimal(1000))])
        municipios = c.execute(
            text("SELECT codigo, uf, chave FROM mapas.municipios ORDER BY codigo")
        ).all()
        reguas = c.execute(
            text("SELECT uf, chave, valor FROM mapas.referencias ORDER BY uf, chave")
        ).all()
    assert municipios == [("4200001", "SC", "bom jesus"), ("4300001", "RS", "bom jesus")]
    assert reguas == [
        ("RS", "crescimento_uf_pct", Decimal("0.15")),
        ("RS", "mediana_renda_municipios", Decimal("1000")),
        ("SC", "crescimento_uf_pct", Decimal("1.66")),
        ("SC", "mediana_renda_municipios", Decimal("3000")),
    ]


def test_setor_e_simplificado(mapas_vazios: Engine, tmp_path: Path) -> None:
    # Um vértice a 0,00001° da reta (uns 1 m) some; o desenho do setor fica.
    quase_reto = '"POLYGON((0 0,0 0.5,0.00001 0.50001,0 1,1 1,1 0,0 0))"'
    arquivo = escrever(
        tmp_path / "s.csv",
        f"WKT,codigo,municipio,situacao\n{quase_reto},430000000000001,4300001,Urbana\n",
    )
    with mapas_vazios.begin() as c:
        carregar_setores(c, "RS", arquivo)
        pontos = c.execute(text("SELECT ST_NPoints(geom) FROM mapas.setores")).scalar()
    assert pontos == 5
