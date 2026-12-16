"""Carga dos mapas no schema `mapas`, com arquivos e geometrias inventados (minúsculos)."""

import json
import zipfile
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import Engine, text

from radar.adapters.mapas.carga import (
    LinhaCnefe,
    LinhaRenda,
    carregar_comercio,
    carregar_enchente,
    carregar_enderecos,
    carregar_favelas,
    carregar_favelas_wkb,
    carregar_municipios,
    carregar_renda_setores,
    carregar_setores,
    ler_cnefe,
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


def test_setor_sem_municipio_fica_de_fora(mapas_vazios: Engine, tmp_path: Path) -> None:
    # A malha original do IBGE traz as lagoas (Patos, Mirim) como polígonos sem município.
    arquivo = escrever(
        tmp_path / "setores.csv",
        "WKT,codigo,municipio,situacao\n"
        f"{QUADRADO_A},430000000000001,4300001,Urbana\n"
        f"{QUADRADO_B},430000100000000,,\n",
    )
    with mapas_vazios.begin() as c:
        assert carregar_setores(c, arquivo) == 1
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
        assert carregar_setores(c, arquivo) == 1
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
        assert carregar_setores(c, reais) == 2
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


def test_favelas_do_ipea_em_wkb(mapas_vazios: Engine) -> None:
    with mapas_vazios.begin() as c:
        assert carregar_favelas_wkb(c, [wkb_quadrado(-51.2, -30.0).hex()]) == 1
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


def test_geometria_com_nome_do_gpkg(mapas_vazios: Engine, tmp_path: Path) -> None:
    # Vindo de gpkg, o ogr2ogr põe o nome da coluna de geometria ("geom") no lugar de "WKT".
    manchas = escrever(tmp_path / "manchas.csv", f"geom,nome\n{QUADRADO_A},rio\n")
    cobertura = escrever(tmp_path / "bacia.csv", 'geom,nome\n"POLYGON((0 0,0 5,5 5,5 0,0 0))",x\n')
    with mapas_vazios.begin() as c:
        assert carregar_enchente(c, manchas, cobertura) == (1, 1)


def test_endereco_sem_localidade_fica_com_localidade_vazia(mapas_vazios: Engine) -> None:
    # A cópia do IPEA tem endereços sem localidade.
    sem = LinhaCnefe("4316907", "travessa dos remadores", 2202, "", -53.79, -29.66)
    with mapas_vazios.begin() as c:
        assert carregar_enderecos(c, [sem]) == 1
        localidade = c.execute(text("SELECT localidade FROM mapas.enderecos")).scalar()
    assert localidade == ""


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


CABECALHO_CNEFE = (
    "COD_UNICO_ENDERECO;COD_UF;COD_MUNICIPIO;COD_SETOR;DSC_LOCALIDADE;NOM_TIPO_SEGLOGR;"
    "NOM_TITULO_SEGLOGR;NOM_SEGLOGR;NUM_ENDERECO;LATITUDE;LONGITUDE;NV_GEO_COORD"
)


def cnefe_zip(tmp_path: Path, linhas: list[str]) -> Path:
    arquivo = tmp_path / "43_RS.zip"
    with zipfile.ZipFile(arquivo, "w") as z:
        z.writestr("43_RS.csv", "\n".join([CABECALHO_CNEFE, *linhas]) + "\n")
    return arquivo


def test_le_cnefe_e_pula_coordenada_larga(tmp_path: Path) -> None:
    arquivo = cnefe_zip(
        tmp_path,
        [
            "1;43;4300001;430000000000001;CENTRO;RUA;CORONEL;INVENTADO;10;-30.0;-51.2;1",
            "2;43;4300001;430000000000001;CENTRO;RUA;;DAS FLORES;0;-30.0;-51.2;1",
            "3;43;4300001;430000000000001;CENTRO;RUA;;DAS FLORES;20;-30.0;-51.2;5",
            "4;43;4300001;430000000000001;CENTRO;RUA;;DAS FLORES;22;;;1",
        ],
    )
    assert list(ler_cnefe(arquivo)) == [
        LinhaCnefe("4300001", "rua coronel inventado", 10, "centro", -51.2, -30.0),
        LinhaCnefe("4300001", "rua das flores", None, "centro", -51.2, -30.0),
    ]


def test_apartamentos_do_mesmo_numero_viram_um_ponto(mapas_vazios: Engine) -> None:
    linhas = [
        LinhaCnefe("4300001", "rua das flores", 10, "centro", -51.2000, -30.0),
        LinhaCnefe("4300001", "rua das flores", 10, "centro", -51.2002, -30.0),
        LinhaCnefe("4300001", "rua das flores", 12, "centro", -51.2010, -30.0),
    ]
    with mapas_vazios.begin() as c:
        assert carregar_enderecos(c, linhas) == 2
        dez = c.execute(text("SELECT lon FROM mapas.enderecos WHERE numero = 10")).scalar()
    assert dez == pytest.approx(-51.2001)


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
        assert carregar_municipios(c, crescimento, ocasional, renda) == 2
        municipios = c.execute(
            text(
                "SELECT codigo, nome, chave, crescimento_pct, uso_ocasional_pct, renda_media "
                "FROM mapas.municipios ORDER BY codigo"
            )
        ).all()
        referencias: dict[str, Decimal] = {
            chave: valor
            for chave, valor in c.execute(text("SELECT chave, valor FROM mapas.referencias"))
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
