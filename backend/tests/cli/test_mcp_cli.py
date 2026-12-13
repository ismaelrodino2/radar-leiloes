import json
import os
import subprocess
import sys

from sqlalchemy.orm import Session, sessionmaker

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
    primeira = json.loads(r.stdout.splitlines()[0])
    assert primeira["id"] == 1
    assert primeira["result"]["serverInfo"]["name"] == "radar-leiloes"
    assert all(json.loads(linha)["jsonrpc"] == "2.0" for linha in r.stdout.splitlines())
