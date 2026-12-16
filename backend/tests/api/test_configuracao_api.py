import copy
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.notificacao.arquivo import NotificadorArquivo
from radar.api.app import criar_app
from tests.fabricas import (
    AUTH,
    CANOAS,
    LINHA_OK,
    MUNICIPIOS_API,
    PORTO_ALEGRE,
    _configurar,
    _preparar,
)

FabricaSessao = sessionmaker[Session]


def _cliente(fabrica: FabricaSessao) -> TestClient:
    return TestClient(
        criar_app(
            fabrica,
            "segredo",
            Path("dados-nao-usado"),
            NotificadorArquivo(Path("dados-nao-usado")),
            None,
            MUNICIPIOS_API,
        )
    )


def _configuracao(c: TestClient) -> dict[str, Any]:
    r = c.get("/configuracao", headers=AUTH)
    assert r.status_code == 200, r.text
    corpo: dict[str, Any] = r.json()
    return corpo


def _envio(cfg: dict[str, Any]) -> dict[str, Any]:
    """O corpo do PUT a partir do que o GET devolveu: a página troca nomes por códigos."""
    corpo = copy.deepcopy(cfg)
    pref, custos = corpo["preferencias"], corpo["custos"]
    if isinstance(pref.get("estados"), dict):
        pref["estados"] = {
            uf: [m["codigo"] for m in cidades] for uf, cidades in pref["estados"].items()
        }
    if isinstance(custos.get("itbi_por_municipio"), list):
        custos["itbi_por_municipio"] = {
            m["codigo"]: m["percentual"] for m in custos["itbi_por_municipio"]
        }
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
    assert cfg["preferencias"]["estados"] == {"RS": [{"codigo": "4314902", "nome": "Porto Alegre"}]}
    assert cfg["preferencias"]["ufs_disponiveis"][0] == "AC"
    assert len(cfg["preferencias"]["ufs_disponiveis"]) == 27
    assert cfg["custos"]["itbi_por_municipio"] == [
        {"codigo": "4314902", "nome": "Porto Alegre", "uf": "RS", "percentual": "3.00"}
    ]


def test_put_grava_e_devolve_a_configuracao(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    cfg["preferencias"]["caixa_disponivel"] = "55000"
    cfg["regras"]["ligadas"] = ["gravame"]
    corpo = _envio(cfg)
    corpo["preferencias"]["estados"] = {"RS": [PORTO_ALEGRE.codigo, "4399001"]}
    corpo["custos"]["itbi_por_municipio"] = {CANOAS.codigo: "2.5"}
    r = c.put("/configuracao", json=corpo, headers=AUTH)
    assert r.status_code == 200, r.text
    lida = _configuracao(c)
    assert lida == r.json()
    assert lida["preferencias"]["caixa_disponivel"] == "55000.00"
    assert lida["preferencias"]["estados"] == {
        "RS": [
            {"codigo": "4314902", "nome": "Porto Alegre"},
            {"codigo": "4399001", "nome": "Vila Aurora"},
        ]
    }
    assert lida["custos"]["itbi_por_municipio"] == [
        {"codigo": "4304606", "nome": "Canoas", "uf": "RS", "percentual": "2.50"}
    ]
    assert lida["regras"]["ligadas"] == ["gravame"]
    assert lida["regras"]["alterado"] is True


def test_configuracao_invalida_nomeia_o_campo(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    cfg["preferencias"]["percentual_financiado"] = "120"
    r = c.put("/configuracao", json=_envio(cfg), headers=AUTH)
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
    r = c.put("/configuracao", json=_envio(cfg), headers=AUTH)
    assert r.status_code == 422
    assert "preco_minimo" in r.json()["detail"][0]["mensagem"]
    assert r.json()["detail"][0]["campo"] == "preferencias"


def test_regra_inexistente_da_422(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    cfg["regras"]["ligadas"] = ["inventada"]
    r = c.put("/configuracao", json=_envio(cfg), headers=AUTH)
    assert r.status_code == 422
    assert r.json()["detail"][0]["campo"] == "regras.ligadas.0"


def test_perfil_aplica_e_devolve(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    antes = _configuracao(c)["regras"]["area_minima_m2"]
    r = c.post("/configuracao/perfil", json={"perfil": "agressivo"}, headers=AUTH)
    assert r.status_code == 200, r.text
    regras = r.json()["regras"]
    assert regras["perfil"] == "agressivo" and regras["ligadas"] == ["lugar_evitado", "terreno"]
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
    assert c.post("/configuracao/simular", json=_envio(cfg), headers=AUTH).json() == {
        "passam": 1,
        "total": 1,
    }
    cfg["preferencias"]["caixa_disponivel"] = "1000"
    cfg["regras"]["perfil"] = "agressivo"
    r = c.post("/configuracao/simular", json=_envio(cfg), headers=AUTH)
    assert r.json() == {"passam": 0, "total": 1}
    lida = _configuracao(c)
    assert lida["preferencias"] == antes
    assert lida["regras"]["perfil"] == "conservador"


def test_simular_configuracao_invalida_da_422(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    cfg["custos"]["registro_percentual"] = "-1"
    r = c.post("/configuracao/simular", json=_envio(cfg), headers=AUTH)
    assert r.status_code == 422
    assert r.json()["detail"][0]["campo"] == "custos.registro_percentual"


def test_simular_sem_coleta_devolve_zeros(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    r = c.post("/configuracao/simular", json=_envio(_configuracao(c)), headers=AUTH)
    assert r.json() == {"passam": 0, "total": 0}


DINHEIRO = [
    ("preferencias", "caixa_disponivel"),
    ("preferencias", "preco_minimo"),
    ("preferencias", "preco_maximo"),
    ("custos", "manutencao_mensal"),
]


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
        r = metodo(rota, json=_envio(cfg), headers=AUTH)
        assert r.status_code == 422, r.text
        assert r.json()["detail"] == [
            {"campo": f"{secao}.{campo}", "mensagem": "use no máximo 2 casas decimais (centavos)"}
        ]


def test_dinheiro_com_duas_casas_passa(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    cfg["preferencias"]["caixa_disponivel"] = "30000.50"
    cfg["custos"]["manutencao_mensal"] = 400
    r = c.put("/configuracao", json=_envio(cfg), headers=AUTH)
    assert r.status_code == 200, r.text
    assert r.json()["preferencias"]["caixa_disponivel"] == "30000.50"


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
    r = c.put("/configuracao", json=_envio(cfg), headers=AUTH)
    assert r.status_code == 422
    [erro] = r.json()["detail"]
    assert erro["campo"] == f"{secao}.{campo}"
    assert erro["mensagem"].startswith(mensagem), erro


def test_campo_faltando_e_campo_a_mais_em_portugues(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    corpo = _envio(cfg)
    del corpo["preferencias"]["estados"]
    corpo["custos"]["inventado"] = "1"
    r = c.put("/configuracao", json=corpo, headers=AUTH)
    assert r.status_code == 422
    assert sorted(r.json()["detail"], key=lambda e: e["campo"]) == [
        {"campo": "custos.inventado", "mensagem": "campo desconhecido"},
        {"campo": "preferencias.estados", "mensagem": "campo obrigatório"},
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


def test_put_cria_a_configuracao_quando_nao_existe(fabrica: FabricaSessao) -> None:
    c = _cliente(fabrica)
    assert c.get("/configuracao", headers=AUTH).status_code == 409
    corpo = {
        "preferencias": {
            "caixa_disponivel": "30000",
            "estados": {"RS": ["4314902"], "SP": []},
            "preco_minimo": "0",
            "preco_maximo": "200000",
            "desconto_minimo": "10",
            "financiar": True,
            "percentual_financiado": "80",
        },
        "custos": {
            "itbi_percentual_padrao": "3",
            "itbi_por_municipio": {},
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


def test_put_estados_com_codigos(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    corpo = _envio(_configuracao(c))
    corpo["preferencias"]["estados"] = {"RS": ["4399001"], "SP": []}
    corpo["custos"]["itbi_por_municipio"] = {"3599001": "2.5"}
    r = c.put("/configuracao", json=corpo, headers=AUTH)
    assert r.status_code == 200, r.text
    assert r.json()["preferencias"]["estados"] == {
        "RS": [{"codigo": "4399001", "nome": "Vila Aurora"}],
        "SP": [],
    }
    # Vila Aurora existe em RS e em SP: o ITBI vai para a de SP, a do código.
    assert r.json()["custos"]["itbi_por_municipio"] == [
        {"codigo": "3599001", "nome": "Vila Aurora", "uf": "SP", "percentual": "2.50"}
    ]
    assert _configuracao(c) == r.json()


def test_put_codigo_de_outra_uf(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    corpo = _envio(_configuracao(c))
    corpo["preferencias"]["estados"] = {"MG": ["4399001"]}
    r = c.put("/configuracao", json=corpo, headers=AUTH)
    assert r.status_code == 422
    [erro] = r.json()["detail"]
    assert erro["campo"] == "preferencias.estados.MG.0"
    assert "MG" in erro["mensagem"]


def test_put_sem_estado_nenhum_da_422(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    corpo = _envio(_configuracao(c))
    corpo["preferencias"]["estados"] = {}
    r = c.put("/configuracao", json=corpo, headers=AUTH)
    assert r.status_code == 422
    assert r.json()["detail"] == [
        {"campo": "preferencias.estados", "mensagem": "escolha pelo menos um estado"}
    ]


def test_put_estado_desconhecido_da_422(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    corpo = _envio(_configuracao(c))
    corpo["preferencias"]["estados"] = {"XX": []}
    r = c.put("/configuracao", json=corpo, headers=AUTH)
    assert r.status_code == 422
    assert r.json()["detail"][0]["campo"] == "preferencias.estados.XX"


def test_itbi_de_codigo_desconhecido_da_422(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    corpo = _envio(_configuracao(c))
    corpo["custos"]["itbi_por_municipio"] = {"9999999": "2"}
    for metodo, rota in ((c.put, "/configuracao"), (c.post, "/configuracao/simular")):
        r = metodo(rota, json=corpo, headers=AUTH)
        assert r.status_code == 422, r.text
        assert r.json()["detail"][0]["campo"] == "custos.itbi_por_municipio.9999999"


def test_simular_tambem_recusa_codigo_de_outra_uf(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    corpo = _envio(_configuracao(c))
    corpo["preferencias"]["estados"] = {"MG": ["4399001"]}
    r = c.post("/configuracao/simular", json=corpo, headers=AUTH)
    assert r.status_code == 422
    assert r.json()["detail"][0]["campo"] == "preferencias.estados.MG.0"


def test_put_devolve_o_que_o_get_deu(fabrica: FabricaSessao) -> None:
    _configurar(
        fabrica,
        estados={"RS": frozenset({PORTO_ALEGRE, CANOAS}), "SP": frozenset()},
    )
    c = _cliente(fabrica)
    antes = _configuracao(c)
    r = c.put("/configuracao", json=_envio(antes), headers=AUTH)
    assert r.status_code == 200, r.text
    assert r.json() == antes
    assert _configuracao(c) == antes


def test_formato_antigo_de_cidades_explica_o_novo(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    corpo = _envio(_configuracao(c))
    corpo["preferencias"]["cidades"] = ["PORTO ALEGRE"]
    r = c.put("/configuracao", json=corpo, headers=AUTH)
    assert r.status_code == 422
    assert "estados" in r.json()["detail"][0]["mensagem"]


def test_get_municipios_sp(fabrica: FabricaSessao) -> None:
    r = _cliente(fabrica).get("/municipios/SP", headers=AUTH)
    assert r.status_code == 200
    assert r.json() == [
        {"codigo": "3599002", "nome": "Serra Inventada"},
        {"codigo": "3599001", "nome": "Vila Aurora"},
    ]


def test_get_municipios_xx_404(fabrica: FabricaSessao) -> None:
    r = _cliente(fabrica).get("/municipios/XX", headers=AUTH)
    assert r.status_code == 404
    assert r.json()["detail"] == "estado desconhecido"


def test_get_municipios_exige_token(fabrica: FabricaSessao) -> None:
    assert _cliente(fabrica).get("/municipios/SP").status_code == 401
