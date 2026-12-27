"""A trava entre processos: um por vez, sem transação parada, solta sozinha."""

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.trava import TRAVA_COLETA, trava


def test_so_um_pega_e_solta_na_saida(fabrica: sessionmaker[Session]) -> None:
    with trava(fabrica, TRAVA_COLETA) as primeira:
        assert primeira
        with trava(fabrica, TRAVA_COLETA) as segunda:
            assert not segunda
        with trava(fabrica, TRAVA_COLETA) as terceira:
            assert not terceira  # quem não pegou não solta a trava do outro
    with trava(fabrica, TRAVA_COLETA) as depois:
        assert depois


def test_solta_com_excecao(fabrica: sessionmaker[Session]) -> None:
    with pytest.raises(RuntimeError), trava(fabrica, TRAVA_COLETA):
        raise RuntimeError
    with trava(fabrica, TRAVA_COLETA) as depois:
        assert depois


PID_DA_TRAVA = text(
    "SELECT a.pid, a.state FROM pg_locks l JOIN pg_stat_activity a USING (pid) "
    "WHERE l.locktype = 'advisory' AND l.objid = :id AND l.granted "
    "AND l.database = (SELECT oid FROM pg_database WHERE datname = current_database())"
)


def test_a_conexao_da_trava_nao_fica_em_transacao(
    fabrica: sessionmaker[Session], engine: Engine
) -> None:
    # O Neon derruba transação parada há mais de 5 minutos.
    with trava(fabrica, TRAVA_COLETA), engine.connect() as c:
        assert c.execute(PID_DA_TRAVA, {"id": TRAVA_COLETA}).one().state == "idle"


def test_conexao_derrubada_solta_a_trava_e_nao_quebra(
    fabrica: sessionmaker[Session], engine: Engine
) -> None:
    with trava(fabrica, TRAVA_COLETA) as pegou, engine.begin() as c:
        assert pegou
        pid = c.execute(PID_DA_TRAVA, {"id": TRAVA_COLETA}).one().pid
        c.execute(text("SELECT pg_terminate_backend(:pid, 5000)"), {"pid": pid})
    with trava(fabrica, TRAVA_COLETA) as depois:
        assert depois
