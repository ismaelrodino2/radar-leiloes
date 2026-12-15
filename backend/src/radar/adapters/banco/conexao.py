from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker


def criar_engine(url: str, somente_leitura: bool = False, timeout_s: float = 5) -> Engine:
    """`timeout_s` é o do socket do pg8000: vale para a conexão e para cada consulta."""
    engine = create_engine(url, pool_pre_ping=True, connect_args={"timeout": timeout_s})
    if somente_leitura:

        @event.listens_for(engine, "connect")
        def _so_leitura(dbapi_conexao: Any, _registro: Any) -> None:
            # pg8000 não aceita `options` na conexão: ligamos o modo na sessão.
            cursor = dbapi_conexao.cursor()
            try:
                cursor.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
            finally:
                cursor.close()
            dbapi_conexao.commit()

    return engine


def criar_fabrica(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
