from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import ultimas_visitas
from radar.api.app import criar_app
from radar.cli.main import app as app_cli
from tests.cli import ENV, runner
from tests.fabricas import AUTH, LINHA_OK, LINK_OK, VISITA_JSON, _configurar, _preparar
from tests.paginas import LINKS_SFI, PAGINA_GRAVAME_COMPRADOR

FabricaSessao = sessionmaker[Session]
LINKS_JSON = [{"texto": x.texto, "href": x.href} for x in LINKS_SFI]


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
    _configurar(fabrica)
    r = _cliente(fabrica).get("/fila", headers=AUTH)
    assert r.status_code == 200
    assert r.json() == []


def test_fila_sem_configuracao_da_409(fabrica: FabricaSessao) -> None:
    r = _cliente(fabrica).get("/fila", headers=AUTH)
    assert r.status_code == 409
    assert r.json() == {"detail": "rode `radar configurar` primeiro"}


def test_fila_lista_numero_e_link(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).get("/fila", headers=AUTH)
    assert r.json() == [{"numero": "1000000000001", "link": LINK_OK}]


@pytest.mark.parametrize("limite", ["0", "11", "abc"])
def test_limite_invalido_da_422(fabrica: FabricaSessao, limite: str) -> None:
    _configurar(fabrica)
    assert _cliente(fabrica).get(f"/fila?limite={limite}", headers=AUTH).status_code == 422


def test_limite_respeitado(fabrica: FabricaSessao, tmp_path: Path) -> None:
    outro = LINHA_OK.replace("1000000000001", "1000000000002")
    _preparar(fabrica, tmp_path, [LINHA_OK, outro])
    r = _cliente(fabrica).get("/fila?limite=1", headers=AUTH)
    assert len(r.json()) == 1


def test_post_visita_exige_token(fabrica: FabricaSessao) -> None:
    assert _cliente(fabrica).post("/visitas", json=VISITA_JSON).status_code == 401


def test_post_visita_grava_texto_bruto(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).post("/visitas", headers=AUTH, json=VISITA_JSON)
    assert r.status_code == 200 and isinstance(r.json()["id"], int)
    with fabrica() as s:
        assert set(ultimas_visitas(s)) == {"1000000000001"}


def test_post_visita_devolve_estado_e_achados(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    corpo = {**VISITA_JSON, "texto": PAGINA_GRAVAME_COMPRADOR, "links": LINKS_JSON}
    r = _cliente(fabrica).post("/visitas", headers=AUTH, json=corpo)
    assert r.status_code == 200
    saida = r.json()
    assert saida["estado"] == "red_flag"
    gravame = next(a for a in saida["achados"] if a["regra"] == "gravame")
    assert gravame["resultado"] == "achou" and gravame["fonte"] == "página da Caixa"
    assert set(gravame) == {"regra", "resultado", "fonte", "nota"}


def test_post_visita_com_desafio_devolve_nao_verificado(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).post("/visitas", headers=AUTH, json={**VISITA_JSON, "status": "desafio"})
    assert r.json()["estado"] == "nao_verificado" and r.json()["achados"] == []


def test_numero_desconhecido_traz_mensagem(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).post("/visitas", headers=AUTH, json={**VISITA_JSON, "numero": "999"})
    assert r.status_code == 404
    assert r.json() == {"detail": "imóvel desconhecido"}


@pytest.mark.parametrize(
    ("mudanca", "status"),
    [
        ({"texto": "x" * 200_001}, 422),
        ({"links": [{"texto": "a", "href": "b"}] * 2_001}, 422),
        ({"imagens": ["x"] * 201}, 422),
        ({"status": "talvez"}, 422),
        ({"numero": "999"}, 404),
    ],
)
def test_post_visita_invalida_nao_grava(
    fabrica: FabricaSessao, tmp_path: Path, mudanca: dict[str, Any], status: int
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).post("/visitas", headers=AUTH, json={**VISITA_JSON, **mudanca})
    assert r.status_code == status
    with fabrica() as s:
        assert ultimas_visitas(s) == {}


def test_limites_exatos_passam(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    corpo = {
        **VISITA_JSON,
        "texto": "x" * 200_000,
        "links": [{"texto": "a", "href": "b"}] * 2_000,
        "imagens": ["x"] * 200,
        "status": "desafio",
    }
    assert _cliente(fabrica).post("/visitas", headers=AUTH, json=corpo).status_code == 200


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


def test_comando_api_aceita_host(monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas: list[Any] = []
    monkeypatch.setattr("uvicorn.run", lambda *a, **k: chamadas.append((a, k)))
    r = runner.invoke(
        app_cli,
        ["api", "--host", "0.0.0.0"],  # noqa: S104
        env={
            **ENV,
            "RADAR_DATABASE_URL": "postgresql+pg8000://u:s@127.0.0.1/x",
            "RADAR_API_TOKEN": "segredo",
        },
    )
    assert r.exit_code == 0, r.output
    assert chamadas[0][1]["host"] == "0.0.0.0"
