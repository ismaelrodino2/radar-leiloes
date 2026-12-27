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
from tests.mapas_exemplo import GeocoderDuble

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"

# O .env real da raiz é lido pelos testes (ele dá RADAR_DATABASE_URL_TESTE). O que nele faz o
# radar falar com fora (SMTP de verdade, chaves de API) nunca pode valer num teste: a variável de
# ambiente vazia ganha do arquivo e conta como ausente. Um teste que precise delas passa as suas.
_SEM_EFEITO_FORA = {
    "RADAR_NOTIFICADOR": "arquivo",
    "RADAR_SMTP_HOST": "",
    "RADAR_SMTP_USUARIO": "",
    "RADAR_SMTP_SENHA": "",
    "RADAR_EMAIL_REMETENTE": "",
    "RADAR_EMAIL_DESTINATARIO": "",
    # O .env do autor pode ler a lista do GitHub; os testes do ciclo partem do padrão.
    "RADAR_FONTE_LISTA": "caixa",
    "RADAR_REGISTRO_PUBLICO": "false",
    "ANTHROPIC_API_KEY": "",
    "OPENAI_API_KEY": "",
    "LANGSMITH_API_KEY": "",
    # Nenhum teste consulta o Nominatim de verdade: a CLI recebe o dublê (abaixo), e uma URL que
    # escapasse dele não resolveria.
    "RADAR_NOMINATIM_URL": "http://nominatim.invalid",
}


@pytest.fixture(autouse=True)
def _sem_efeito_fora(monkeypatch: pytest.MonkeyPatch) -> None:
    for nome, valor in _SEM_EFEITO_FORA.items():
        monkeypatch.setenv(nome, valor)
    monkeypatch.setattr("radar.cli.mapas.criar_geocodificador", lambda _ambiente: GeocoderDuble())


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
            conexao.execute(text("DROP SCHEMA IF EXISTS mapas CASCADE"))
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
                "configuracao, envios, analises, medicoes_localizacao, lugares_evitados, "
                "geocodificacoes, aberturas_radar RESTART IDENTITY CASCADE"
            )
        )
    return criar_fabrica(engine)


TABELAS_MAPAS = (
    "fontes",
    "referencias",
    "municipios",
    "setores",
    "favelas",
    "enchente",
    "enchente_cobertura",
    "comercio",
)


@pytest.fixture
def mapas_vazios(engine: Engine) -> Engine:
    with engine.begin() as conexao:
        tabelas = ", ".join(f"mapas.{t}" for t in TABELAS_MAPAS)
        conexao.execute(text(f"TRUNCATE {tabelas}, geocodificacoes RESTART IDENTITY"))
    return engine


@pytest.fixture
def rs_com_mapa(fabrica: sessionmaker[Session]) -> Iterator[None]:
    """O RS com mapa carregado (só o registro da fonte), para a API dizer "não achado"."""
    from datetime import UTC, datetime

    from radar.adapters.mapas.carga import registrar_fonte

    with fabrica.begin() as s:
        agora = datetime(2026, 12, 14, tzinfo=UTC)
        registrar_fonte(s.connection(), "municipios", "RS", "x.json", 1, agora)
    yield
    with fabrica.begin() as s:
        s.execute(text("DELETE FROM mapas.fontes"))
