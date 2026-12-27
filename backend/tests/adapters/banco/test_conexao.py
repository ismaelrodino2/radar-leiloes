"""A conexão com banco remoto é sempre cifrada, com o certificado conferido."""

import ssl

import pytest

from radar.adapters.banco.conexao import (
    TIMEOUT_LOCAL_S,
    TIMEOUT_REMOTO_S,
    criar_engine,
    preparar_conexao,
)

NEON = "postgresql://dono:s%40nha@ep-x.sa-east-1.aws.neon.tech/neondb"


@pytest.mark.parametrize(
    "parametros",
    ["", "?sslmode=require&channel_binding=require", "?sslmode=disable"],
    ids=["sem sslmode", "como o neon entrega", "pedindo sem cifra"],
)
def test_banco_remoto_sempre_cifrado(parametros: str) -> None:
    url, argumentos = preparar_conexao(NEON + parametros)
    contexto = argumentos["ssl_context"]
    assert isinstance(contexto, ssl.SSLContext)
    assert contexto.verify_mode is ssl.CERT_REQUIRED and contexto.check_hostname
    assert argumentos["timeout"] == TIMEOUT_REMOTO_S
    assert url.drivername == "postgresql+pg8000"
    assert not url.query
    assert url.password == "s@nha"


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "banco"])
def test_banco_local_fica_sem_tls(host: str) -> None:
    url, argumentos = preparar_conexao(f"postgresql+pg8000://radar:x@{host}:5432/radar")
    assert argumentos == {"timeout": TIMEOUT_LOCAL_S}
    assert url.host == host


def test_o_timeout_pedido_vale_mais_que_o_padrao() -> None:
    assert preparar_conexao(NEON, 600)[1]["timeout"] == 600


def test_o_engine_usa_a_url_preparada() -> None:
    assert criar_engine(NEON + "?sslmode=require").url.drivername == "postgresql+pg8000"
