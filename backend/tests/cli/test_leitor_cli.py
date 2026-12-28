from pathlib import Path

import pytest
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from typer.testing import CliRunner

from radar.cli.main import app

URL = "postgresql+pg8000://dono:segredo@127.0.0.1:5432/radar"


@pytest.fixture
def senhas(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[str]:
    recebidas: list[str] = []
    monkeypatch.setenv("RADAR_DATABASE_URL", URL)
    monkeypatch.setattr("radar.cli.leitor.ARQUIVO_ENV_PADRAO", tmp_path / ".env")
    monkeypatch.setattr("radar.cli.leitor.criar_leitor", lambda _e, senha: recebidas.append(senha))
    return recebidas


def test_grava_a_url_no_env_sem_mostrar(senhas: list[str], tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_bytes("# ação\r\nOUTRA=1\r\n".encode())
    r = CliRunner().invoke(app, ["leitor"])
    assert r.exit_code == 0, r.output
    assert "RADAR_MCP_DATABASE_URL" in r.output
    assert senhas[0] not in r.output and "segredo" not in r.output
    texto = env.read_bytes().decode()
    assert texto.startswith("# ação\r\nOUTRA=1\r\n") and "\n\n" not in texto
    url = make_url(texto.splitlines()[-1].removeprefix("RADAR_MCP_DATABASE_URL="))
    assert (url.username, url.password) == ("radar_leitor", senhas[0])


def test_rodar_de_novo_troca_a_linha(senhas: list[str], tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("RADAR_MCP_DATABASE_URL=velha\nOUTRA=1", encoding="utf-8")
    CliRunner().invoke(app, ["leitor"])
    linhas = (tmp_path / ".env").read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 2 and senhas[0] in linhas[0] and linhas[1] == "OUTRA=1"


def test_falha_do_banco_nao_mostra_a_senha(
    senhas: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def falhar(_engine: object, senha: str) -> None:
        raise OperationalError(f"CREATE ROLE ... '{senha}'", {}, Exception("recusado"))

    (tmp_path / ".env").write_text("OUTRA=1\n", encoding="utf-8")
    monkeypatch.setattr("radar.cli.leitor.criar_leitor", falhar)
    r = CliRunner().invoke(app, ["leitor"])
    assert r.exit_code == 1 and "CREATE ROLE" not in r.output
    assert (tmp_path / ".env").read_text(encoding="utf-8") == "OUTRA=1\n"
