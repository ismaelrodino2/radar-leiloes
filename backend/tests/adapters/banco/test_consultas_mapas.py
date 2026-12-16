from decimal import Decimal
from pathlib import Path

from sqlalchemy import Engine

from radar.adapters.mapas.carga import registrar_fonte
from radar.adapters.mapas.consultas import (
    fontes_carregadas,
    medir,
    municipio_por_nome,
    ufs_com_mapa,
    versao_mapas,
)
from radar.core.localizacao import Ponto, SinaisCidade, SinaisLocalizacao
from tests.mapas_exemplo import (
    CARREGADO_EM,
    MUNICIPIO,
    PONTO,
    PONTO_SEM_ENCHENTE,
    carregar_exemplo,
)


def test_mede_todos_os_sinais(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.connect() as c:
        sinais = medir(c, PONTO, MUNICIPIO)
    assert sinais == SinaisLocalizacao(
        comercio=12,
        renda_relativa=Decimal("0.700"),
        distancia_vila_m=89,
        enchente=True,
        urbano=True,
        cidade=SinaisCidade(Decimal("1.05"), Decimal("25.50"), Decimal("1.500")),
    )


def test_dentro_da_favela_e_distancia_zero(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.connect() as c:
        assert medir(c, Ponto(-51.2, -29.999), MUNICIPIO).distancia_vila_m == 0


def test_fora_da_cobertura_da_enchente_e_sem_mapa(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.connect() as c:
        sinais = medir(c, PONTO_SEM_ENCHENTE, MUNICIPIO)
    assert sinais.enchente is None
    assert sinais.comercio == 0
    assert sinais.renda_relativa == Decimal("1.000")


def test_fora_de_todo_setor(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.connect() as c:
        sinais = medir(c, Ponto(-52.0, -31.0), MUNICIPIO)
    assert sinais.urbano is None
    assert sinais.renda_relativa is None


def test_sem_fonte_carregada_e_nao_verificado(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path, sem=("comercio", "renda", "favelas", "enchente"))
    with mapas_vazios.connect() as c:
        sinais = medir(c, PONTO, MUNICIPIO)
    assert sinais.comercio is None
    assert sinais.renda_relativa is None
    assert sinais.distancia_vila_m is None
    assert sinais.enchente is None
    assert sinais.urbano is True


def test_sem_municipios_carregados_cidade_e_nao_verificada(
    mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path, sem=("municipios",))
    with mapas_vazios.connect() as c:
        assert medir(c, PONTO, MUNICIPIO).cidade is None


def test_cidade_com_apostrofo_acha_o_codigo(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.connect() as c:
        assert municipio_por_nome(c, "RS", "SANTANA DO INVENTADO") == "4300002"
        assert municipio_por_nome(c, "RS", "Cidade Inventada") == MUNICIPIO


def test_cidade_desconhecida_devolve_none(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.connect() as c:
        assert municipio_por_nome(c, "RS", "CIDADE QUE NAO EXISTE") is None


def test_municipio_de_outra_uf_nao_casa(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.connect() as c:
        assert municipio_por_nome(c, "SP", "Cidade Inventada") is None
        assert municipio_por_nome(c, "RS", "Cidade Inventada") == MUNICIPIO


def test_fontes_e_versao(mapas_vazios: Engine, tmp_path: Path) -> None:
    with mapas_vazios.connect() as c:
        assert fontes_carregadas(c, "RS") == set()
        assert versao_mapas(c) is None
        assert ufs_com_mapa(c) == frozenset()
    carregar_exemplo(mapas_vazios, tmp_path, sem=("comercio",))
    with mapas_vazios.connect() as c:
        assert "comercio" not in fontes_carregadas(c, "RS")
        assert "setores" in fontes_carregadas(c, "RS")
        assert fontes_carregadas(c, "SC") == set()
        assert versao_mapas(c) == CARREGADO_EM.isoformat()
        assert ufs_com_mapa(c) == frozenset({"RS"})


def test_fonte_de_outro_estado_nao_conta(mapas_vazios: Engine, tmp_path: Path) -> None:
    # O comércio carregado é só de SC: o ponto do RS fica com o comércio "não verificado".
    carregar_exemplo(mapas_vazios, tmp_path, sem=("comercio",))
    with mapas_vazios.begin() as c:
        registrar_fonte(c, "comercio", "SC", "sul-latest.osm.pbf", 1, CARREGADO_EM)
    with mapas_vazios.connect() as c:
        assert medir(c, PONTO, MUNICIPIO).comercio is None
