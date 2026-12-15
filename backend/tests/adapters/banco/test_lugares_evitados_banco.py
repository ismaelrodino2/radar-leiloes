import threading
import time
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
        lugar, novo = evitar_lugar(s, "RS", "Cidade Inventada", "Bairro Tal", T1)
    assert novo is True
    assert lugar == LugarEvitado(lugar.id, "RS", "Cidade Inventada", "Bairro Tal", T1)
    with fabrica() as s:
        assert lugares_evitados(s) == [lugar]


def test_evitar_duas_vezes_com_outra_grafia_da_uma_linha(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        primeiro, novo_1 = evitar_lugar(s, "RS", "Sant'Ana Inventada", "Vila São Tal", T1)
    with fabrica.begin() as s:
        segundo, novo_2 = evitar_lugar(s, "RS", "SANTANA INVENTADA", "VILA SAO TAL", T2)
    assert segundo == primeiro
    assert (novo_1, novo_2) == (True, False)
    with fabrica() as s:
        assert lugares_evitados(s) == [primeiro]


def test_cidade_inteira_e_bairro_sao_duas_linhas(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        bairro, _ = evitar_lugar(s, "RS", "Cidade A", "Centro", T1)
        cidade, _ = evitar_lugar(s, "RS", "Cidade A", None, T2)
    assert bairro.id != cidade.id and cidade.bairro is None
    with fabrica() as s:
        assert lugares_evitados(s) == [bairro, cidade]


def test_remover(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        lugar, _ = evitar_lugar(s, "RS", "Cidade A", None, T1)
    with fabrica.begin() as s:
        assert remover_lugar_evitado(s, lugar.id) is True
    with fabrica.begin() as s:
        assert remover_lugar_evitado(s, lugar.id) is False
    with fabrica() as s:
        assert lugares_evitados(s) == []


def test_dois_ao_mesmo_tempo_dao_uma_linha_sem_erro(fabrica: sessionmaker[Session]) -> None:
    """Dois "nunca mais" do mesmo lugar ao mesmo tempo: o segundo devolve o do primeiro."""
    resultado: list[tuple[LugarEvitado, bool]] = []
    erros: list[BaseException] = []

    def outro() -> None:
        try:
            with fabrica.begin() as a:
                resultado.append(evitar_lugar(a, "RS", "CIDADE A", None, T2))
        except BaseException as e:  # o erro vira falha do teste, não some na thread
            erros.append(e)

    with fabrica() as b, b.begin():
        primeiro, _ = evitar_lugar(b, "RS", "Cidade A", None, T1)
        thread = threading.Thread(target=outro)
        thread.start()
        # A outra sessão fica esperando o INSERT desta, que ainda não foi confirmado.
        time.sleep(0.5)
    thread.join(timeout=10)
    assert erros == []
    [(lugar, novo)] = resultado
    assert novo is False and lugar == primeiro
    with fabrica() as s:
        assert lugares_evitados(s) == [primeiro]


def test_mesma_cidade_duas_ufs(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        rs, novo_rs = evitar_lugar(s, "RS", "Vila Aurora", None, T1)
        sp, novo_sp = evitar_lugar(s, "SP", "Vila Aurora", None, T2)
    assert (novo_rs, novo_sp) == (True, True)
    assert rs.id != sp.id and (rs.uf, sp.uf) == ("RS", "SP")
    with fabrica() as s:
        assert [lugar.uf for lugar in lugares_evitados(s)] == ["RS", "SP"]
