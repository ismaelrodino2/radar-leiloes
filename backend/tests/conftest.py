from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.ambiente import AmbienteInvalido, carregar_ambiente
from radar.adapters.banco.conexao import criar_engine, criar_fabrica

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


@pytest.fixture(scope="session")
def url_teste() -> str:
    try:
        url = carregar_ambiente().database_url_teste
    except AmbienteInvalido:
        url = None
    if url is None:
        pytest.skip("RADAR_DATABASE_URL_TESTE não configurada (veja .env.example)")
    nome = make_url(url).database
    if nome is None or not nome.endswith("_teste"):
        pytest.fail("RADAR_DATABASE_URL_TESTE precisa apontar para um banco *_teste")
    return url


@pytest.fixture(scope="session")
def engine(url_teste: str) -> Iterator[Engine]:
    motor = criar_engine(url_teste)
    try:
        with motor.begin() as conexao:
            conexao.execute(text("DROP SCHEMA public CASCADE"))
            conexao.execute(text("CREATE SCHEMA public"))
        configuracao = Config(str(ALEMBIC_INI))
        configuracao.attributes["url"] = url_teste
        command.upgrade(configuracao, "head")
    except DBAPIError:
        pytest.fail(
            "Banco de teste fora do ar. Rode `docker compose up -d` na raiz do repositório."
        )
    yield motor
    motor.dispose()


@pytest.fixture
def fabrica(engine: Engine) -> sessionmaker[Session]:
    with engine.begin() as conexao:
        conexao.execute(
            text(
                "TRUNCATE documentos, visitas, historico_imoveis, imoveis, versoes_csv, coletas, "
                "configuracao, envios, analises RESTART IDENTITY CASCADE"
            )
        )
    return criar_fabrica(engine)
