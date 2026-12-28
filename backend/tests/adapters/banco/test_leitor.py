"""O usuário do MCP publicado: lê o que as 5 consultas usam e não grava nada."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import anyio
import pytest
from sqlalchemy import Engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.conexao import criar_engine, criar_fabrica
from radar.adapters.banco.leitor import criar_leitor, url_do_leitor
from radar.mcp.servidor import criar_servidor
from tests.fabricas import LINHA_OK, _preparar

# Só deste arquivo: usuário é do servidor inteiro, e outra parte dos testes pode rodar ao lado.
NOME = "radar_leitor_teste_banco"


@pytest.fixture
def leitor(engine: Engine, fabrica: sessionmaker[Session], url_teste: str) -> Iterator[Engine]:
    criar_leitor(engine, "senha-1", NOME)
    motor = criar_engine(url_do_leitor(url_teste, "senha-1", NOME))
    yield motor
    motor.dispose()
    with engine.begin() as conexao:
        conexao.execute(text(f"DROP OWNED BY {NOME}"))
        conexao.execute(text(f"DROP ROLE {NOME}"))


def test_as_cinco_consultas_respondem(
    leitor: Engine, fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], datetime.now(UTC) - timedelta(hours=1))
    servidor = criar_servidor(criar_fabrica(leitor))

    async def chamar() -> None:
        ferramentas = [t.name for t in await servidor.list_tools()]
        assert len(ferramentas) == 5
        for nome in ferramentas:
            numero = {"numero": "1000000000001"} if nome == "historico_de_preco" else {}
            resposta = await servidor.call_tool(nome, numero)
            conteudo = resposta.structured_content  # type: ignore[union-attr]
            assert conteudo is not None and "aviso" in conteudo, nome

    anyio.run(chamar)


@pytest.mark.parametrize(
    "comando",
    [
        "DELETE FROM imoveis",
        "UPDATE configuracao SET id = id",
        "INSERT INTO lugares_evitados DEFAULT VALUES",
        "CREATE TABLE invasora (id int)",
        "SELECT * FROM envios",
        "SELECT * FROM mapas.fontes",
    ],
)
def test_nao_grava_nem_le_o_resto(leitor: Engine, comando: str) -> None:
    with leitor.connect() as conexao:
        # Mesmo desligando o modo só leitura, quem recusa é a permissão.
        conexao.execute(text("SET TRANSACTION READ WRITE"))
        with pytest.raises(DBAPIError, match="42501"):
            conexao.execute(text(comando))


def test_comeca_em_somente_leitura(leitor: Engine) -> None:
    with leitor.connect() as conexao:
        assert conexao.scalar(text("SHOW transaction_read_only")) == "on"


def test_rodar_de_novo_troca_a_senha(leitor: Engine, engine: Engine, url_teste: str) -> None:
    criar_leitor(engine, "senha-2", NOME)
    novo = criar_engine(url_do_leitor(url_teste, "senha-2", NOME))
    with novo.connect() as conexao:
        assert conexao.scalar(text("SELECT current_user")) == NOME
    novo.dispose()


def test_recusa_senha_que_quebraria_o_comando(engine: Engine) -> None:
    with pytest.raises(ValueError):
        criar_leitor(engine, "x'; DROP ROLE radar; --", NOME)


def test_url_troca_so_o_usuario_e_a_senha() -> None:
    dono = "postgresql://dono:s%40@ep-x.neon.tech/neondb?sslmode=require"
    url = make_url(url_do_leitor(dono, "n"))
    assert (url.username, url.password, url.host) == ("radar_leitor", "n", "ep-x.neon.tech")
    assert url.database == "neondb" and url.query["sslmode"] == "require"
