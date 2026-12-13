import json
import os
import subprocess
import sys

import pytest
from mcp.server.mcpserver import MCPServer
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker
from typer.testing import CliRunner

from radar.cli.main import app

# Revisão mais recente que o handshake `initialize` aceita no SDK instalado.
PROTOCOLO = "2025-11-25"


def test_mcp_responde_initialize_por_stdio(url_teste: str, fabrica: sessionmaker[Session]) -> None:
    pedido = (
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": PROTOCOLO,
                    "capabilities": {},
                    "clientInfo": {"name": "teste", "version": "0"},
                },
            }
        )
        + "\n"
    )
    r = subprocess.run(
        [sys.executable, "-m", "radar", "mcp"],
        input=pedido,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        env={**os.environ, "PYTHONUTF8": "1", "RADAR_DATABASE_URL": url_teste},
    )
    assert r.stdout, r.stderr
    primeira = json.loads(r.stdout.splitlines()[0])
    assert primeira["id"] == 1
    assert primeira["result"]["serverInfo"]["name"] == "radar-leiloes"
    assert all(json.loads(linha)["jsonrpc"] == "2.0" for linha in r.stdout.splitlines())


def test_mcp_abre_a_sessao_em_somente_leitura(
    url_teste: str, fabrica: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    capturadas: list[sessionmaker[Session]] = []

    def falso_criar_servidor(f: sessionmaker[Session]) -> MCPServer:
        capturadas.append(f)
        servidor = MCPServer("falso")
        monkeypatch.setattr(servidor, "run", lambda *_a, **_k: None)
        return servidor

    monkeypatch.setattr("radar.mcp.servidor.criar_servidor", falso_criar_servidor)
    monkeypatch.setenv("RADAR_DATABASE_URL", url_teste)
    r = CliRunner().invoke(app, ["mcp"])
    assert r.exit_code == 0, r.output
    assert len(capturadas) == 1
    with capturadas[0]() as sessao:
        assert sessao.execute(text("SHOW default_transaction_read_only")).scalar_one() == "on"
