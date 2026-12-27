"""Trava entre processos (advisory lock do Postgres): o PC e o GitHub gravam no mesmo banco."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

# Quem coleta a lista ou manda o resumo do dia (`ciclo`, `apoio` e `coletar`).
TRAVA_COLETA = 7_324_002


@contextmanager
def trava(fabrica: sessionmaker[Session], id_: int) -> Iterator[bool]:
    """`True` se pegou a trava; ela solta na saída, ou sozinha se a conexão cair.

    É da sessão, e não de uma transação aberta: o Neon derruba transação parada há
    mais de 5 minutos, e uma rodada com muitos endereços novos passa disso.
    """
    with fabrica() as sessao:
        engine = sessao.get_bind().engine
    with engine.connect() as conexao:
        pegou = bool(
            conexao.execute(text("SELECT pg_try_advisory_lock(:id)"), {"id": id_}).scalar()
        )
        conexao.commit()  # a trava é da sessão: continua presa, sem transação parada
        try:
            yield pegou
        finally:
            if pegou:
                try:
                    conexao.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": id_})
                    conexao.commit()
                except DBAPIError:
                    conexao.invalidate()  # a conexão caiu, e a trava foi junto
