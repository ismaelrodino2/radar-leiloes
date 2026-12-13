from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from radar.api.app import criar_app
from tests.fabricas import AUTH, LINHA_OK, _configurar, _preparar

FabricaSessao = sessionmaker[Session]


def _cliente(fabrica: FabricaSessao) -> TestClient:
    return TestClient(criar_app(fabrica, "segredo", Path("dados-nao-usado")))


def _configuracao(c: TestClient) -> dict[str, Any]:
    r = c.get("/configuracao", headers=AUTH)
    assert r.status_code == 200, r.text
    corpo: dict[str, Any] = r.json()
    return corpo


def test_configuracao_sem_token_da_401(fabrica: FabricaSessao) -> None:
    c = _cliente(fabrica)
    assert c.get("/configuracao").status_code == 401
    assert c.put("/configuracao", json={}).status_code == 401
    assert c.post("/configuracao/simular", json={}).status_code == 401
    assert c.post("/configuracao/perfil", json={"perfil": "agressivo"}).status_code == 401


def test_sem_configuracao_da_409_em_todas_as_rotas(fabrica: FabricaSessao) -> None:
    c = _cliente(fabrica)
    assert c.get("/configuracao", headers=AUTH).status_code == 409
    assert (
        c.post("/configuracao/perfil", json={"perfil": "agressivo"}, headers=AUTH).status_code
        == 409
    )


def test_le_a_configuracao_no_formato_da_pagina(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    cfg = _configuracao(_cliente(fabrica))
    assert set(cfg) == {"preferencias", "custos", "regras"}
    assert set(cfg["regras"]) == {
        "perfil",
        "alterado",
        "ligadas",
        "folga_caixa_percentual",
        "area_minima_m2",
    }
    assert cfg["regras"]["perfil"] == "conservador" and cfg["regras"]["alterado"] is False
    assert isinstance(cfg["preferencias"]["caixa_disponivel"], str)
    assert isinstance(cfg["preferencias"]["cidades"], list)


def test_put_grava_e_devolve_a_configuracao(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    cfg["preferencias"]["caixa_disponivel"] = "55000"
    cfg["preferencias"]["cidades"] = ["PORTO ALEGRE"]
    cfg["custos"]["itbi_por_cidade"] = {"CANOAS": "2.5"}
    cfg["regras"]["ligadas"] = ["gravame"]
    r = c.put("/configuracao", json=cfg, headers=AUTH)
    assert r.status_code == 200, r.text
    lida = _configuracao(c)
    assert lida == r.json()
    assert lida["preferencias"]["caixa_disponivel"] == "55000.00"
    assert lida["preferencias"]["cidades"] == ["PORTO ALEGRE"]
    assert lida["custos"]["itbi_por_cidade"] == {"CANOAS": "2.50"}
    assert lida["regras"]["ligadas"] == ["gravame"]
    assert lida["regras"]["alterado"] is True


def test_configuracao_invalida_nomeia_o_campo(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    cfg["preferencias"]["percentual_financiado"] = "120"
    r = c.put("/configuracao", json=cfg, headers=AUTH)
    assert r.status_code == 422
    [erro] = r.json()["detail"]
    assert erro["campo"] == "preferencias.percentual_financiado"
    assert erro["mensagem"]
    assert _configuracao(c)["preferencias"]["percentual_financiado"] != "120.00"


def test_faixa_de_preco_invertida_da_422(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    cfg["preferencias"]["preco_minimo"] = "900000"
    cfg["preferencias"]["preco_maximo"] = "1000"
    r = c.put("/configuracao", json=cfg, headers=AUTH)
    assert r.status_code == 422
    assert "preco_minimo" in r.json()["detail"][0]["mensagem"]
    assert r.json()["detail"][0]["campo"] == "preferencias"


def test_regra_inexistente_da_422(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    cfg["regras"]["ligadas"] = ["inventada"]
    r = c.put("/configuracao", json=cfg, headers=AUTH)
    assert r.status_code == 422
    assert r.json()["detail"][0]["campo"] == "regras.ligadas.0"


def test_perfil_aplica_e_devolve(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    antes = _configuracao(c)["regras"]["area_minima_m2"]
    r = c.post("/configuracao/perfil", json={"perfil": "agressivo"}, headers=AUTH)
    assert r.status_code == 200, r.text
    regras = r.json()["regras"]
    assert regras["perfil"] == "agressivo" and regras["ligadas"] == []
    assert regras["folga_caixa_percentual"] == "10.00"
    assert regras["area_minima_m2"] == antes
    assert _configuracao(c) == r.json()


def test_perfil_inexistente_da_422(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    r = _cliente(fabrica).post("/configuracao/perfil", json={"perfil": "ousado"}, headers=AUTH)
    assert r.status_code == 422
    assert r.json()["detail"][0]["campo"] == "perfil"


def test_simular_nao_grava(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    antes = dict(cfg["preferencias"])
    assert c.post("/configuracao/simular", json=cfg, headers=AUTH).json() == {
        "passam": 1,
        "total": 1,
    }
    cfg["preferencias"]["caixa_disponivel"] = "1000"
    cfg["regras"]["perfil"] = "agressivo"
    r = c.post("/configuracao/simular", json=cfg, headers=AUTH)
    assert r.json() == {"passam": 0, "total": 1}
    lida = _configuracao(c)
    assert lida["preferencias"] == antes
    assert lida["regras"]["perfil"] == "conservador"


def test_simular_configuracao_invalida_da_422(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    cfg["custos"]["registro_percentual"] = "-1"
    r = c.post("/configuracao/simular", json=cfg, headers=AUTH)
    assert r.status_code == 422
    assert r.json()["detail"][0]["campo"] == "custos.registro_percentual"


def test_simular_sem_coleta_devolve_zeros(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    r = c.post("/configuracao/simular", json=_configuracao(c), headers=AUTH)
    assert r.json() == {"passam": 0, "total": 0}
