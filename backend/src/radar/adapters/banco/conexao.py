import ssl
from typing import Any

from sqlalchemy import URL, Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

# Só nesta máquina ou na rede do Docker Compose (`banco`) a conexão pode ir sem cifra.
HOSTS_LOCAIS = frozenset({"localhost", "127.0.0.1", "::1", "banco"})
TIMEOUT_LOCAL_S = 5
# O banco grátis do Neon dorme quando fica parado e demora a acordar.
TIMEOUT_REMOTO_S = 30


def preparar_conexao(url: str, timeout_s: float | None = None) -> tuple[URL, dict[str, Any]]:
    """A URL para o pg8000 e os argumentos da conexão.

    Banco remoto usa sempre TLS com o certificado conferido, mesmo que a URL peça outra coisa. Os
    parâmetros da URL (`sslmode`, `channel_binding`) são do libpq: o pg8000 não os aceita.
    """
    preparada = make_url(url).set(drivername="postgresql+pg8000")
    if preparada.host in HOSTS_LOCAIS:
        return preparada, {"timeout": timeout_s or TIMEOUT_LOCAL_S}
    return preparada.set(query={}), {
        "timeout": timeout_s or TIMEOUT_REMOTO_S,
        "ssl_context": ssl.create_default_context(),
    }


def criar_engine(
    url: str,
    somente_leitura: bool = False,
    timeout_s: float | None = None,
    sem_pool: bool = False,
) -> Engine:
    """`timeout_s` é o do socket do pg8000: vale para a conexão e para cada consulta.

    `sem_pool` abre uma conexão por uso, para processo que pode ser congelado entre chamadas.
    """
    preparada, argumentos = preparar_conexao(url, timeout_s)
    if sem_pool:
        engine = create_engine(preparada, poolclass=NullPool, connect_args=argumentos)
    else:
        engine = create_engine(preparada, pool_pre_ping=True, connect_args=argumentos)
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
