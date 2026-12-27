from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    gravar_marcas_abertura,
    ler_marcas_abertura,
    maior_id_do_historico,
)
from radar.adapters.notificacao.arquivo import NotificadorArquivo
from radar.api.app import criar_app
from radar.core.coleta import OrigemColeta
from radar.core.inicio import MarcasAbertura
from radar.servicos.coleta import executar_coleta
from radar.servicos.inicio import contar_oportunidades
from tests.fabricas import (
    AUTH,
    HORA,
    LINHA_OK,
    MUNICIPIOS_API,
    _coletar_arquivo,
    _configurar,
    _preparar,
    montar_csv,
)
from tests.municipios_exemplo import MUNICIPIOS_EXEMPLO

FabricaSessao = sessionmaker[Session]
NUMERO = "1000000000001"
OUTRO = "1000000000002"
LINHA_OUTRO = LINHA_OK.replace(NUMERO, OUTRO).replace("150.000,00", "120.000,00")


def _cliente(fabrica: FabricaSessao) -> TestClient:
    pasta = Path("dados-nao-usado")
    return TestClient(
        criar_app(fabrica, "segredo", pasta, NotificadorArquivo(pasta), None, MUNICIPIOS_API)
    )


def _recente() -> datetime:
    return datetime.now(UTC) - timedelta(minutes=5)


def _numeros(lista: list[dict[str, Any]]) -> list[str]:
    return [i["numero"] for i in lista]


def test_inicio_exige_token_e_configuracao(fabrica: FabricaSessao) -> None:
    c = _cliente(fabrica)
    assert c.post("/inicio").status_code == 401
    assert c.get("/inicio/contagem").status_code == 401
    assert c.post("/inicio", headers=AUTH).status_code == 409
    assert c.get("/inicio/contagem", headers=AUTH).status_code == 409


def test_inicio_traz_os_melhores_pela_sobra_e_as_novidades(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, LINHA_OUTRO], _recente())
    d = _cliente(fabrica).post("/inicio", headers=AUTH).json()
    # O mais barato deixa mais sobra.
    assert _numeros(d["melhores"]) == [OUTRO, NUMERO]
    assert {i["novidade"] for i in d["melhores"]} == {"novo"}
    # Quem está em melhores não se repete em novidades.
    assert d["novidades"] == []
    assert "desde" in d


def test_novidade_fora_dos_melhores_aparece_em_novidades(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    linhas = [
        LINHA_OK.replace(NUMERO, f"10000000000{n:02d}").replace("150.000,00", f"{100 + n}.000,00")
        for n in range(1, 6)
    ]
    _preparar(fabrica, tmp_path, linhas, _recente())
    d = _cliente(fabrica).post("/inicio", headers=AUTH).json()
    assert len(d["melhores"]) == 3
    assert len(d["novidades"]) == 2
    assert not set(_numeros(d["melhores"])) & set(_numeros(d["novidades"]))
    assert {i["novidade"] for i in d["novidades"]} == {"novo"}


def test_reabrir_antes_de_30_minutos_mantem_as_novidades(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, LINHA_OUTRO], _recente())
    c = _cliente(fabrica)
    a = c.post("/inicio", headers=AUTH).json()
    b = c.post("/inicio", headers=AUTH).json()
    assert a["desde"] == b["desde"]
    assert _numeros(a["melhores"]) == _numeros(b["melhores"]) != []
    assert _numeros(a["novidades"]) == _numeros(b["novidades"])


def test_contagem_zera_depois_de_abrir(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, LINHA_OUTRO], _recente())
    c = _cliente(fabrica)
    antes = c.get("/inicio/contagem", headers=AUTH).json()
    assert antes["oportunidades_novas"] >= 1
    assert set(antes["melhor"]) == {"cidade", "uf", "sobra"}
    assert antes["melhor"]["uf"] == "RS"
    c.post("/inicio", headers=AUTH)
    depois = c.get("/inicio/contagem", headers=AUTH).json()
    assert depois == {"oportunidades_novas": 0, "melhor": None}


def test_contagem_repetida_nao_rele_a_lista(
    fabrica: FabricaSessao, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, LINHA_OUTRO], _recente())
    chamadas: list[int] = []

    def contar(*args: Any) -> Any:
        chamadas.append(1)
        return contar_oportunidades(*args)

    monkeypatch.setattr("radar.api.app.contar_oportunidades", contar)
    c = _cliente(fabrica)
    a, b = (c.get("/inicio/contagem", headers=AUTH).json() for _ in range(2))
    assert a == b and len(chamadas) == 1
    c.post("/inicio", headers=AUTH)
    assert c.get("/inicio/contagem", headers=AUTH).json()["oportunidades_novas"] == 0


def test_contagem_nao_registra_abertura(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, LINHA_OUTRO], _recente())
    c = _cliente(fabrica)
    a = c.get("/inicio/contagem", headers=AUTH).json()
    b = c.get("/inicio/contagem", headers=AUTH).json()
    assert a == b and a["oportunidades_novas"] >= 1
    with fabrica() as s:
        assert ler_marcas_abertura(s) is None


def _maior_id(fabrica: FabricaSessao) -> int:
    with fabrica() as s:
        return maior_id_do_historico(s)


def test_reabrir_depois_de_30_minutos_move_a_janela_para_a_marca_anterior(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    agora = datetime.now(UTC)
    _preparar(fabrica, tmp_path, [LINHA_OK, LINHA_OUTRO], agora - timedelta(hours=3))
    marco = _maior_id(fabrica)
    with fabrica.begin() as s:
        gravar_marcas_abertura(
            s,
            MarcasAbertura(
                ultima=agora - timedelta(hours=2),
                marca=agora - timedelta(hours=2),
                desde=agora - timedelta(hours=5),
                ultima_id=marco,
                marca_id=marco,
                desde_id=0,
            ),
        )
    d = _cliente(fabrica).post("/inicio", headers=AUTH).json()
    # Os melhores continuam na tela, mas nada é novidade: tudo entrou antes da marca.
    assert _numeros(d["melhores"]) == [OUTRO, NUMERO]
    assert {i["novidade"] for i in d["melhores"]} == {None} and d["novidades"] == []
    with fabrica() as s:
        marcas = ler_marcas_abertura(s)
    assert marcas is not None and marcas.desde == agora - timedelta(hours=2)
    assert marcas.desde_id == marco and marcas.marca_id == marcas.ultima_id == marco


def test_evento_gravado_depois_da_abertura_com_horario_anterior_e_novidade(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    # A coleta carimba o horário do começo e grava no fim: o evento pode ter horário anterior a
    # uma abertura que aconteceu durante a coleta. O id (maior que o marco da abertura) decide.
    agora = datetime.now(UTC)
    _preparar(fabrica, tmp_path, [LINHA_OK], agora - timedelta(hours=4))
    marco = _maior_id(fabrica)
    with fabrica.begin() as s:
        gravar_marcas_abertura(
            s,
            MarcasAbertura(
                ultima=agora - timedelta(hours=2),
                marca=agora - timedelta(hours=2),
                desde=agora - timedelta(hours=5),
                ultima_id=marco,
                marca_id=marco,
                desde_id=0,
            ),
        )
    # A coleta que começou antes da abertura (3 h atrás) e só gravou depois dela.
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK, LINHA_OUTRO], agora - timedelta(hours=3))
    d = _cliente(fabrica).post("/inicio", headers=AUTH).json()
    novidades = {i["numero"]: i["novidade"] for i in d["melhores"] + d["novidades"]}
    assert novidades.get(OUTRO) == "novo"
    assert novidades.get(NUMERO) is None


def test_contagem_zera_pela_ultima_abertura_mas_a_pagina_mantem_as_novidades(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    # Review Focus 1: reabrir antes de 30 minutos move só a última abertura. O ícone zera; a
    # página continua mostrando as novidades contra a marca anterior.
    agora = datetime.now(UTC)
    _preparar(fabrica, tmp_path, [LINHA_OK, LINHA_OUTRO], agora - timedelta(hours=3))
    marco = _maior_id(fabrica)
    with fabrica.begin() as s:
        gravar_marcas_abertura(
            s,
            MarcasAbertura(
                ultima=agora - timedelta(minutes=5),
                marca=agora - timedelta(minutes=10),
                desde=agora - timedelta(hours=5),
                ultima_id=marco,
                marca_id=marco,
                desde_id=0,
            ),
        )
    c = _cliente(fabrica)
    assert c.get("/inicio/contagem", headers=AUTH).json() == {
        "oportunidades_novas": 0,
        "melhor": None,
    }
    lista = {i["numero"]: i["novidade"] for i in c.get("/imoveis", headers=AUTH).json()}
    assert lista == {NUMERO: "novo", OUTRO: "novo"}
    d = c.post("/inicio", headers=AUTH).json()
    assert {i["novidade"] for i in d["melhores"]} == {"novo"}
    assert c.get("/inicio/contagem", headers=AUTH).json()["oportunidades_novas"] == 0


def test_inicio_avisa_quando_a_lista_parou(fabrica: FabricaSessao, tmp_path: Path) -> None:
    # A lista do exemplo foi gerada em 11/12/2026: bem mais de 3 dias úteis antes de hoje.
    _preparar(fabrica, tmp_path, [LINHA_OK], _recente())
    aviso = _cliente(fabrica).post("/inicio", headers=AUTH).json()["aviso_saude"]
    assert aviso.startswith("Atenção: RS: a lista é de 11/12/2026 e não muda há 3 dias úteis")


def test_inicio_sem_problema_nao_traz_aviso(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _configurar(fabrica)
    hoje = datetime.now(UTC)
    csv = montar_csv(LINHA_OK).replace(b"11/12/2026", hoje.strftime("%d/%m/%Y").encode())
    executar_coleta(
        fabrica, lambda: csv, OrigemColeta.ARQUIVO, tmp_path, hoje, HORA, None, MUNICIPIOS_EXEMPLO
    )
    assert _cliente(fabrica).post("/inicio", headers=AUTH).json()["aviso_saude"] is None
