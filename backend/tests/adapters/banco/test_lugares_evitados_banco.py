from datetime import UTC, datetime

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    evitar_lugar,
    lugares_evitados,
    remover_lugar_evitado,
)
from radar.core.regras_localizacao import LugarEvitado

T1 = datetime(2026, 12, 13, 15, 0, tzinfo=UTC)
T2 = datetime(2026, 12, 14, 15, 0, tzinfo=UTC)


def test_evitar_grava_e_lista(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        lugar = evitar_lugar(s, "Cidade Inventada", "Bairro Tal", T1)
    assert lugar == LugarEvitado(lugar.id, "Cidade Inventada", "Bairro Tal", T1)
    with fabrica() as s:
        assert lugares_evitados(s) == [lugar]


def test_evitar_duas_vezes_com_outra_grafia_da_uma_linha(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        primeiro = evitar_lugar(s, "Sant'Ana Inventada", "Vila São Tal", T1)
    with fabrica.begin() as s:
        segundo = evitar_lugar(s, "SANTANA INVENTADA", "VILA SAO TAL", T2)
    assert segundo == primeiro
    with fabrica() as s:
        assert lugares_evitados(s) == [primeiro]


def test_cidade_inteira_e_bairro_sao_duas_linhas(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        bairro = evitar_lugar(s, "Cidade A", "Centro", T1)
        cidade = evitar_lugar(s, "Cidade A", None, T2)
    assert bairro.id != cidade.id and cidade.bairro is None
    with fabrica() as s:
        assert lugares_evitados(s) == [bairro, cidade]


def test_remover(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        lugar = evitar_lugar(s, "Cidade A", None, T1)
    with fabrica.begin() as s:
        assert remover_lugar_evitado(s, lugar.id) is True
    with fabrica.begin() as s:
        assert remover_lugar_evitado(s, lugar.id) is False
    with fabrica() as s:
        assert lugares_evitados(s) == []
