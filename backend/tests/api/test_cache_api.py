"""As telas usam a avaliação guardada: a lista inteira só é lida de novo quando algo muda."""

from datetime import UTC, datetime
from pathlib import Path
from threading import Event
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.notificacao.arquivo import NotificadorArquivo
from radar.api.app import criar_app
from radar.core.avaliado import ImovelAvaliado
from radar.servicos.avaliacao import avaliar_com_estado, avaliar_sem_marcas
from tests.api.test_configuracao_api import _envio
from tests.fabricas import AUTH, LINHA_OK, MUNICIPIOS_API, _preparar

NUMERO = "1000000000001"
CONTA = "radar.servicos.avaliacoes_guardadas.avaliar_sem_marcas"


@pytest.fixture
def contas(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    feitas: list[int] = []
    original = avaliar_sem_marcas

    def contar(*args: Any) -> list[ImovelAvaliado]:
        feitas.append(1)
        return original(*args)

    monkeypatch.setattr(CONTA, contar)
    return feitas


def _cliente(fabrica: sessionmaker[Session], pasta: Path, **opcoes: Any) -> TestClient:
    return TestClient(
        criar_app(
            fabrica, "segredo", pasta, NotificadorArquivo(pasta), None, MUNICIPIOS_API, **opcoes
        ),
        headers=AUTH,
    )


def test_abrir_o_radar_e_acompanhar_fazem_uma_conta_so(
    fabrica: sessionmaker[Session], tmp_path: Path, contas: list[int]
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], datetime.now(UTC))
    c = _cliente(fabrica, tmp_path)
    c.post("/inicio")
    c.get("/inicio/contagem")
    assert c.get("/imoveis").json()[0]["acompanhado"] is False
    c.post(f"/imoveis/{NUMERO}/acompanhar", json={"acompanhado": True})
    assert c.get("/imoveis").json()[0]["acompanhado"] is True
    assert len(contas) == 1


def test_detalhe_usa_a_lista_guardada_e_mostra_a_anotacao_na_hora(
    fabrica: sessionmaker[Session], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], datetime.now(UTC))
    lidos: list[Any] = []

    def um_imovel(*args: Any) -> list[ImovelAvaliado]:
        lidos.append(args[3])
        return avaliar_com_estado(*args)

    monkeypatch.setattr("radar.servicos.avaliacao.avaliar_com_estado", um_imovel)
    c = _cliente(fabrica, tmp_path)
    frio = c.get(f"/imoveis/{NUMERO}").json()
    assert lidos == [[NUMERO]]  # sem lista guardada: lê só este imóvel, sem esperar a lista
    c.get("/imoveis")
    assert c.get(f"/imoveis/{NUMERO}").json() == frio
    assert lidos == [[NUMERO]]
    corpo = {"data": "2026-12-14", "texto": "tem morador", "ocupacao": "ocupado"}
    anotado = c.post(f"/imoveis/{NUMERO}/anotacoes", json=corpo).json()
    assert anotado["anotacoes"][0]["texto"] == "tem morador"
    assert anotado["estado"] == "red_flag"
    assert c.get("/imoveis").json()[0]["estado"] == "red_flag"
    assert c.get("/imoveis/9999999999999").status_code == 404


def test_salvar_a_configuracao_ja_deixa_a_lista_nova_pronta(
    fabrica: sessionmaker[Session], tmp_path: Path, contas: list[int]
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], datetime.now(UTC))
    c = _cliente(fabrica, tmp_path)
    antes = c.get("/imoveis").json()[0]
    atual = c.get("/configuracao").json()
    atual["preferencias"]["caixa_disponivel"] = "1000"
    resposta = c.put("/configuracao", json=_envio(atual))
    assert resposta.status_code == 200, resposta.text
    assert len(contas) == 2
    depois = c.get("/imoveis").json()[0]
    assert len(contas) == 2
    assert (antes["estado"], depois["estado"]) == ("cabe_no_caixa", "fora_do_funil")


def test_a_api_avalia_a_lista_ao_subir(
    fabrica: sessionmaker[Session], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], datetime.now(UTC))
    original, pronta = avaliar_sem_marcas, Event()

    def avisar(*args: Any) -> list[ImovelAvaliado]:
        avaliados = original(*args)
        pronta.set()
        return avaliados

    monkeypatch.setattr(CONTA, avisar)
    with _cliente(fabrica, tmp_path, aquecer_ao_subir=True):
        assert pronta.wait(10)


def test_falha_ao_aquecer_nao_derruba_a_api(
    fabrica: sessionmaker[Session], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], datetime.now(UTC))

    def quebrar(*_: Any) -> list[ImovelAvaliado]:
        raise RuntimeError("banco fora")

    monkeypatch.setattr(CONTA, quebrar)
    with _cliente(fabrica, tmp_path, aquecer_ao_subir=True) as c:
        assert c.get("/saude").json() == {"ok": True}
