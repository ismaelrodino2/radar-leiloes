from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from radar.api.app import criar_app
from radar.cli.main import app as app_cli
from tests.cli import ENV, runner

FabricaSessao = sessionmaker[Session]


def _cliente(fabrica: FabricaSessao, token: str = "segredo") -> TestClient:
    return TestClient(criar_app(fabrica, token))


def test_saude_sem_token(fabrica: FabricaSessao) -> None:
    assert _cliente(fabrica).get("/saude").json() == {"ok": True}


def test_rota_protegida_sem_token_da_401(fabrica: FabricaSessao) -> None:
    r = _cliente(fabrica).get("/fila")
    assert r.status_code == 401
    assert r.json()["detail"] == "token ausente ou inválido"


def test_token_errado_da_401(fabrica: FabricaSessao) -> None:
    r = _cliente(fabrica).get("/fila", headers={"Authorization": "Bearer outro"})
    assert r.status_code == 401
    assert r.json() == {"detail": "token ausente ou inválido"}


def test_cabecalho_malformado_da_401(fabrica: FabricaSessao) -> None:
    for valor in ("segredo", "Basic segredo", "Bearer", "Bearer  "):
        r = _cliente(fabrica).get("/fila", headers={"Authorization": valor})
        assert r.status_code == 401, valor
        assert r.json() == {"detail": "token ausente ou inválido"}


def test_token_certo_passa(fabrica: FabricaSessao) -> None:
    r = _cliente(fabrica).get("/fila", headers={"Authorization": "Bearer segredo"})
    assert r.status_code == 200
    assert r.json() == []


def test_nao_ha_cors(fabrica: FabricaSessao) -> None:
    r = _cliente(fabrica).get("/saude", headers={"Origin": "https://exemplo.com"})
    assert "access-control-allow-origin" not in r.headers


def test_comando_token_gera_valores_diferentes() -> None:
    a, b = (runner.invoke(app_cli, ["token"]).output for _ in range(2))
    assert "RADAR_API_TOKEN=" in a
    assert a != b


def test_comando_api_sem_token_falha(monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas: list[Any] = []
    monkeypatch.setattr("uvicorn.run", lambda *a, **k: chamadas.append((a, k)))
    # Vazio vence o .env real e conta como ausente.
    r = runner.invoke(
        app_cli,
        ["api"],
        env={
            **ENV,
            "RADAR_DATABASE_URL": "postgresql+pg8000://u:s@127.0.0.1/x",
            "RADAR_API_TOKEN": "",
        },
    )
    assert r.exit_code == 1
    assert "Defina RADAR_API_TOKEN no .env (gere com `radar token`)." in r.output
    assert chamadas == []


def test_comando_api_sobe_em_127_0_0_1(monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas: list[Any] = []
    monkeypatch.setattr("uvicorn.run", lambda *a, **k: chamadas.append((a, k)))
    r = runner.invoke(
        app_cli,
        ["api"],
        env={
            **ENV,
            "RADAR_DATABASE_URL": "postgresql+pg8000://u:s@127.0.0.1/x",
            "RADAR_API_TOKEN": "segredo",
            "RADAR_API_PORTA": "9999",
        },
    )
    assert r.exit_code == 0, r.output
    assert len(chamadas) == 1
    assert chamadas[0][1]["host"] == "127.0.0.1"
    assert chamadas[0][1]["port"] == 9999
