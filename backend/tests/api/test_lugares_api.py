"""API da localização (plano 12): lugares evitados, a nota no detalhe e os parâmetros da nota."""

import copy
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import gravar_medicao
from radar.adapters.notificacao.arquivo import NotificadorArquivo
from radar.api.app import criar_app
from radar.core import localizacao
from radar.core.localizacao import (
    ATRIBUICAO_MAPAS,
    TEXTO_ENDERECOS_IPEA,
    Faixa,
)
from radar.core.resumo import AVISO_TRIAGEM
from tests.fabricas import (
    AGORA,
    AUTH,
    HASH_LINHA_OK,
    LINHA_OK,
    MEDICAO_FRACA,
    MUNICIPIOS_API,
    _configurar,
    _preparar,
)

FabricaSessao = sessionmaker[Session]
NUMERO = "1000000000001"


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
    pref["estados"] = {uf: [m["codigo"] for m in cs] for uf, cs in pref["estados"].items()}
    custos["itbi_por_municipio"] = {
        m["codigo"]: m["percentual"] for m in custos["itbi_por_municipio"]
    }
    return corpo


# Lugares evitados


def test_lugares_sem_token_da_401(fabrica: FabricaSessao) -> None:
    c = _cliente(fabrica)
    assert c.get("/lugares-evitados").status_code == 401
    assert (
        c.post("/lugares-evitados", json={"uf": "RS", "cidade": "X", "bairro": None}).status_code
        == 401
    )
    assert c.delete("/lugares-evitados/1").status_code == 401


def test_evitar_duas_vezes_da_um_so(fabrica: FabricaSessao) -> None:
    c = _cliente(fabrica)
    r1 = c.post(
        "/lugares-evitados",
        json={"uf": "RS", "cidade": "Sant'Ana Inventada", "bairro": "Vila São Tal"},
        headers=AUTH,
    )
    assert r1.status_code == 200, r1.text
    corpo = r1.json()
    assert set(corpo) == {"id", "uf", "cidade", "bairro", "criado_em", "novo"}
    # "desfazer" só para o lugar novo: o DELETE do que já existia apagaria uma marcação antiga.
    assert corpo["novo"] is True
    assert (corpo["cidade"], corpo["bairro"]) == ("Sant'Ana Inventada", "Vila São Tal")
    r2 = c.post(
        "/lugares-evitados",
        json={"uf": "RS", "cidade": " SANTANA INVENTADA ", "bairro": "VILA SAO TAL"},
        headers=AUTH,
    )
    assert r2.json() == corpo | {"novo": False}
    assert c.get("/lugares-evitados", headers=AUTH).json() == [corpo | {"novo": False}]


def test_remover_e_remover_de_novo(fabrica: FabricaSessao) -> None:
    c = _cliente(fabrica)
    id_ = c.post(
        "/lugares-evitados",
        json={"uf": "RS", "cidade": "Cidade Inventada", "bairro": None},
        headers=AUTH,
    ).json()["id"]
    assert c.delete(f"/lugares-evitados/{id_}", headers=AUTH).status_code == 204
    r = c.delete(f"/lugares-evitados/{id_}", headers=AUTH)
    assert r.status_code == 404 and r.json()["detail"] == "lugar não está na lista"
    assert c.get("/lugares-evitados", headers=AUTH).json() == []


def test_cidade_vazia_da_422_em_portugues(fabrica: FabricaSessao) -> None:
    r = _cliente(fabrica).post(
        "/lugares-evitados", json={"uf": "RS", "cidade": "   ", "bairro": None}, headers=AUTH
    )
    assert r.status_code == 422
    assert r.json()["detail"] == [
        {"campo": "cidade", "mensagem": "deve ter pelo menos 1 caractere(s)"}
    ]


def test_evitar_a_cidade_tira_o_imovel_do_funil(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    c = _cliente(fabrica)
    [antes] = c.get("/imoveis", headers=AUTH).json()
    assert antes["estado"] == "cabe_no_caixa"
    c.post(
        "/lugares-evitados",
        json={"uf": "RS", "cidade": "Porto Alegre", "bairro": None},
        headers=AUTH,
    )
    [depois] = c.get("/imoveis", headers=AUTH).json()
    assert depois["estado"] == "fora_do_funil" and depois["motivos"] == ["lugar_evitado"]


def test_post_sem_uf_422(fabrica: FabricaSessao) -> None:
    r = _cliente(fabrica).post(
        "/lugares-evitados", json={"cidade": "Cidade Inventada", "bairro": None}, headers=AUTH
    )
    assert r.status_code == 422
    assert [e["campo"] for e in r.json()["detail"]] == ["uf"]


def test_post_com_uf_invalida_422(fabrica: FabricaSessao) -> None:
    r = _cliente(fabrica).post(
        "/lugares-evitados",
        json={"uf": "XX", "cidade": "Cidade Inventada", "bairro": None},
        headers=AUTH,
    )
    assert r.status_code == 422
    assert [e["campo"] for e in r.json()["detail"]] == ["uf"]


# A nota no detalhe e na lista


def test_detalhe_sem_medicao(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    detalhe = _cliente(fabrica).get(f"/imoveis/{NUMERO}", headers=AUTH).json()
    assert detalhe["localizacao"] == {
        "nota": None,
        "fraca": False,
        "parcial": False,
        "precisao": None,
        "texto_precisao": "Localização ainda não medida.",
        "parcelas": [],
        "google_maps": (
            "https://www.google.com/maps/search/?api=1&query="
            "RUA%20EXEMPLO%2C%20N.%2010%2C%20S%C3%83O%20JO%C3%83O%2C%20PORTO%20ALEGRE%2C%20RS"
        ),
        "atribuicao": ATRIBUICAO_MAPAS,
        "aviso": AVISO_TRIAGEM,
        "aviso_calibracao": None,
    }
    assert detalhe["nota_localizacao"] is None
    assert (detalhe["localizacao_fraca"], detalhe["nota_provisoria"]) == (False, False)


def test_detalhe_avisa_endereco_da_copia_do_ipea(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    with fabrica.begin() as s:
        medicao = replace(MEDICAO_FRACA, enderecos_reserva=True)
        gravar_medicao(s, NUMERO, medicao, HASH_LINHA_OK, "v1", AGORA)
    loc = _cliente(fabrica).get(f"/imoveis/{NUMERO}", headers=AUTH).json()["localizacao"]
    assert loc["texto_precisao"] == f"Endereço achado pelo número. {TEXTO_ENDERECOS_IPEA}"


def test_detalhe_e_lista_com_medicao(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    with fabrica.begin() as s:
        gravar_medicao(s, NUMERO, MEDICAO_FRACA, HASH_LINHA_OK, "v1", AGORA)
    c = _cliente(fabrica)
    loc = c.get(f"/imoveis/{NUMERO}", headers=AUTH).json()["localizacao"]
    assert (loc["nota"], loc["fraca"], loc["parcial"], loc["precisao"]) == (
        -3,
        True,
        False,
        "numero",
    )
    assert loc["texto_precisao"] == "Endereço achado pelo número."
    assert loc["parcelas"][2] == {
        "sinal": "vila",
        "faixa": "vila_ate_100",
        "pontos": -2,
        "texto": "Vila a 80 m (IBGE 2022)",
    }
    assert loc["aviso_calibracao"] == "Nota provisória, ainda não calibrada."
    [item] = c.get("/imoveis", headers=AUTH).json()
    assert item["nota_localizacao"] == -3
    assert item["alertas"] == ["localizacao_fraca"]
    assert (item["localizacao_fraca"], item["nota_provisoria"]) == (True, True)


def test_nota_calibrada_nao_e_provisoria(
    fabrica: FabricaSessao, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(localizacao, "NOTA_CALIBRADA", True)
    _preparar(fabrica, tmp_path, [LINHA_OK])
    with fabrica.begin() as s:
        gravar_medicao(s, NUMERO, MEDICAO_FRACA, HASH_LINHA_OK, "v1", AGORA)
    c = _cliente(fabrica)
    loc = c.get(f"/imoveis/{NUMERO}", headers=AUTH).json()["localizacao"]
    assert loc["aviso_calibracao"] is None
    [item] = c.get("/imoveis", headers=AUTH).json()
    assert item["nota_provisoria"] is False


# Parâmetros da nota em /configuracao


def test_configuracao_traz_a_localizacao(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    loc = _configuracao(_cliente(fabrica))["localizacao"]
    assert loc["limite"] == -2
    assert set(loc["pontos"]) == {f.value for f in Faixa}
    assert loc["pontos"]["vila_dentro"] == -3
    # Rótulos para as Configurações: a página não escreve corte nenhum.
    assert [f["faixa"] for f in loc["faixas"]] == [f.value for f in Faixa]
    assert loc["faixas"][0] == {
        "faixa": "comercio_muito",
        "sinal": "comercio",
        "rotulo_sinal": "Comércio a pé",
        "rotulo": "100 ou mais comércios a até 1 km",
        "padrao": 2,
    }


def test_put_com_o_corpo_do_get_mantem_a_nota(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    # A página manda de volta o que recebeu, com as faixas (derivadas: ignoradas).
    r = c.put("/configuracao", json=_envio(cfg), headers=AUTH)
    assert r.status_code == 200, r.text
    assert r.json()["localizacao"] == cfg["localizacao"]


def test_ponto_fora_do_intervalo_aponta_a_faixa(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    cfg["localizacao"]["pontos"]["vila_dentro"] = 9
    r = c.post("/configuracao/simular", json=_envio(cfg), headers=AUTH)
    assert r.status_code == 422
    assert [e["campo"] for e in r.json()["detail"]] == ["localizacao.pontos.vila_dentro"]


def test_put_sem_localizacao_mantem_a_gravada(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    cfg["localizacao"] = {"limite": -3, "pontos": {"enchente_dentro": 0}}
    r = c.put("/configuracao", json=_envio(cfg), headers=AUTH)
    assert r.status_code == 200, r.text
    assert r.json()["localizacao"]["pontos"]["enchente_dentro"] == 0
    # A extensão de hoje manda só preferências, custos e regras.
    sem = {k: v for k, v in _configuracao(c).items() if k != "localizacao"}
    assert c.put("/configuracao", json=_envio(sem), headers=AUTH).status_code == 200
    loc = _configuracao(c)["localizacao"]
    assert loc["limite"] == -3 and loc["pontos"]["enchente_dentro"] == 0


def test_pontos_com_faixa_desconhecida_da_422(fabrica: FabricaSessao) -> None:
    _configurar(fabrica)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    cfg["localizacao"] = {"limite": -2, "pontos": {"faixa_inventada": 1}}
    r = c.put("/configuracao", json=_envio(cfg), headers=AUTH)
    assert r.status_code == 422
    assert r.json()["detail"][0]["campo"].startswith("localizacao.pontos")


def test_simular_usa_a_localizacao_enviada(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    with fabrica.begin() as s:
        gravar_medicao(s, NUMERO, MEDICAO_FRACA, HASH_LINHA_OK, "v1", AGORA)
    c = _cliente(fabrica)
    cfg = _configuracao(c)
    cfg["regras"]["ligadas"] = [*cfg["regras"]["ligadas"], "localizacao_fraca"]
    assert c.post("/configuracao/simular", json=_envio(cfg), headers=AUTH).json()["passam"] == 0
    cfg["localizacao"] = {"limite": -4, "pontos": {}}
    assert c.post("/configuracao/simular", json=_envio(cfg), headers=AUTH).json()["passam"] == 1
