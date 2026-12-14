from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.notificacao.arquivo import NotificadorArquivo
from radar.api.app import criar_app
from tests.fabricas import AUTH, LINHA_OK, _configurar, _preparar

FabricaSessao = sessionmaker[Session]


def _cliente(fabrica: FabricaSessao) -> TestClient:
    return TestClient(
        criar_app(
            fabrica,
            "segredo",
            Path("dados-nao-usado"),
            NotificadorArquivo(Path("dados-nao-usado")),
            None,
        )
    )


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
    assert set(cfg) == {"preferencias", "custos", "regras", "localizacao"}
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


@pytest.mark.xfail(reason="Task 8")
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


@pytest.mark.xfail(reason="Task 8")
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


@pytest.mark.xfail(reason="Task 8")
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


@pytest.mark.xfail(reason="Task 8")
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
    assert regras["perfil"] == "agressivo" and regras["ligadas"] == ["lugar_evitado"]
    assert regras["folga_caixa_percentual"] == "10.00"
    assert regras["area_minima_m2"] == antes
    assert _configuracao(c) == r.json()


def test_perfil_inexistente_da_422(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    r = _cliente(fabrica).post("/configuracao/perfil", json={"perfil": "ousado"}, headers=AUTH)
    assert r.status_code == 422
    assert r.json()["detail"][0]["campo"] == "perfil"


@pytest.mark.xfail(reason="Task 8")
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


@pytest.mark.xfail(reason="Task 8")
def test_simular_configuracao_invalida_da_422(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    cfg["custos"]["registro_percentual"] = "-1"
    r = c.post("/configuracao/simular", json=cfg, headers=AUTH)
    assert r.status_code == 422
    assert r.json()["detail"][0]["campo"] == "custos.registro_percentual"


@pytest.mark.xfail(reason="Task 8")
def test_simular_sem_coleta_devolve_zeros(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    r = c.post("/configuracao/simular", json=_configuracao(c), headers=AUTH)
    assert r.json() == {"passam": 0, "total": 0}


DINHEIRO = [
    ("preferencias", "caixa_disponivel"),
    ("preferencias", "preco_minimo"),
    ("preferencias", "preco_maximo"),
    ("custos", "manutencao_mensal"),
]


@pytest.mark.xfail(reason="Task 8")
@pytest.mark.parametrize(("secao", "campo"), DINHEIRO)
@pytest.mark.parametrize("valor", ["250.000", "2.555", 2.555])
def test_dinheiro_com_mais_de_duas_casas_da_422(
    fabrica: FabricaSessao, secao: str, campo: str, valor: object
) -> None:
    # "250.000" é o jeito brasileiro de escrever duzentos e cinquenta mil: não pode virar 250.
    _configurar(fabrica)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    cfg["preferencias"]["preco_minimo"] = "0"
    cfg[secao][campo] = valor
    for rota in ("/configuracao", "/configuracao/simular"):
        metodo = c.put if rota == "/configuracao" else c.post
        r = metodo(rota, json=cfg, headers=AUTH)
        assert r.status_code == 422, r.text
        assert r.json()["detail"] == [
            {"campo": f"{secao}.{campo}", "mensagem": "use no máximo 2 casas decimais (centavos)"}
        ]


@pytest.mark.xfail(reason="Task 8")
def test_dinheiro_com_duas_casas_passa(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    cfg["preferencias"]["caixa_disponivel"] = "30000.50"
    cfg["custos"]["manutencao_mensal"] = 400
    r = c.put("/configuracao", json=cfg, headers=AUTH)
    assert r.status_code == 200, r.text
    assert r.json()["preferencias"]["caixa_disponivel"] == "30000.50"


@pytest.mark.xfail(reason="Task 8")
@pytest.mark.parametrize(
    ("caminho", "valor", "mensagem"),
    [
        (("preferencias", "percentual_financiado"), "120", "deve ser no máximo 100"),
        (("preferencias", "caixa_disponivel"), "-1", "deve ser no mínimo 0"),
        (("preferencias", "caixa_disponivel"), "abc", "número inválido"),
        (("preferencias", "financiar"), "talvez", "use verdadeiro ou falso"),
        (("regras", "perfil"), "inventado", "valor inválido"),
    ],
)
def test_erros_de_validacao_em_portugues(
    fabrica: FabricaSessao, caminho: tuple[str, str], valor: str, mensagem: str
) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    secao, campo = caminho
    cfg[secao][campo] = valor
    r = c.put("/configuracao", json=cfg, headers=AUTH)
    assert r.status_code == 422
    [erro] = r.json()["detail"]
    assert erro["campo"] == f"{secao}.{campo}"
    assert erro["mensagem"].startswith(mensagem), erro


@pytest.mark.xfail(reason="Task 8")
def test_campo_faltando_e_campo_a_mais_em_portugues(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    del cfg["preferencias"]["cidades"]
    cfg["custos"]["inventado"] = "1"
    r = c.put("/configuracao", json=cfg, headers=AUTH)
    assert r.status_code == 422
    assert sorted(r.json()["detail"], key=lambda e: e["campo"]) == [
        {"campo": "custos.inventado", "mensagem": "campo desconhecido"},
        {"campo": "preferencias.cidades", "mensagem": "campo obrigatório"},
    ]


def test_json_malformado_aponta_o_corpo(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    r = _cliente(fabrica).put(
        "/configuracao",
        content=b'{"preferencias": ',
        headers={**AUTH, "Content-Type": "application/json"},
    )
    assert r.status_code == 422
    assert r.json()["detail"] == [{"campo": "corpo", "mensagem": "JSON inválido"}]


@pytest.mark.xfail(reason="Task 8")
def test_put_cria_a_configuracao_quando_nao_existe(fabrica: FabricaSessao) -> None:
    c = _cliente(fabrica)
    assert c.get("/configuracao", headers=AUTH).status_code == 409
    corpo = {
        "preferencias": {
            "caixa_disponivel": "30000",
            "cidades": ["PORTO ALEGRE"],
            "preco_minimo": "0",
            "preco_maximo": "200000",
            "desconto_minimo": "10",
            "financiar": True,
            "percentual_financiado": "80",
        },
        "custos": {
            "itbi_percentual_padrao": "3",
            "itbi_por_cidade": {},
            "registro_percentual": "1.5",
            "comissao_leiloeiro_percentual": "5",
            "manutencao_mensal": "400",
        },
        "regras": {
            "perfil": "equilibrado",
            "ligadas": ["gravame"],
            "folga_caixa_percentual": "0",
            "area_minima_m2": "30",
        },
    }
    r = c.put("/configuracao", json=corpo, headers=AUTH)
    assert r.status_code == 200, r.text
    lida = _configuracao(c)
    assert lida == r.json()
    assert lida["preferencias"]["caixa_disponivel"] == "30000.00"
    assert lida["regras"]["perfil"] == "equilibrado" and lida["regras"]["ligadas"] == ["gravame"]
