"""O mapa (plano 18): a lista manda o ponto, a precisão, o motivo de não ter ponto e se passou."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import gravar_medicao
from radar.adapters.notificacao.arquivo import NotificadorArquivo
from radar.api.app import criar_app
from radar.core.localizacao import TEXTO_PRECISAO, Medicao, PrecisaoEndereco
from tests.fabricas import (
    AGORA,
    AUTH,
    HASH_LINHA_OK,
    LINHA_OK,
    MEDICAO_FRACA,
    MUNICIPIOS_API,
    _preparar,
)

FabricaSessao = sessionmaker[Session]
pytestmark = pytest.mark.usefixtures("rs_com_mapa")
NUMERO = "1000000000001"
NAO_ACHADO = Medicao(PrecisaoEndereco.NAO_ACHADO, None, None)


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


def _medir(fabrica: FabricaSessao, medicao: Medicao, hash_: str = HASH_LINHA_OK) -> None:
    with fabrica.begin() as s:
        gravar_medicao(s, NUMERO, medicao, hash_, "v1", AGORA)


def _item(fabrica: FabricaSessao, rota: str = "/imoveis") -> dict[str, Any]:
    c = _cliente(fabrica)
    r = c.post(rota, headers=AUTH) if rota == "/inicio" else c.get(rota, headers=AUTH)
    assert r.status_code == 200, r.text
    corpo = r.json()
    itens = corpo["melhores"] + corpo["novidades"] if rota == "/inicio" else corpo
    item: dict[str, Any] = itens[0]
    return item


@pytest.mark.parametrize("precisao", ["numero", "numero_vizinho", "rua"])
def test_ponto_vem_com_a_precisao(fabrica: FabricaSessao, tmp_path: Path, precisao: str) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _medir(fabrica, replace(MEDICAO_FRACA, precisao=PrecisaoEndereco(precisao)))
    item = _item(fabrica)
    assert item["ponto"] == {"lat": -30.0, "lon": -51.2}
    assert item["precisao_ponto"] == precisao
    assert item["motivo_sem_ponto"] is None


def test_endereco_nao_achado_diz_nao_achado(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _medir(fabrica, NAO_ACHADO)
    item = _item(fabrica)
    assert item["ponto"] is None
    assert item["precisao_ponto"] is None
    assert item["motivo_sem_ponto"] == "nao_achado"


def test_estado_sem_mapa_diz_que_nao_tem_mapa_e_nao_que_nao_achou(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    # Só o RS tem mapa carregado aqui: imóvel de MG nem foi procurado, mesmo com a medição
    # gravada.
    linha_mg = LINHA_OK.replace(";RS ;", ";MG ;")
    _preparar(fabrica, tmp_path, [linha_mg])
    _medir(fabrica, NAO_ACHADO, hash_="qualquer")
    item = _item(fabrica)
    assert item["uf"] == "MG"
    assert item["ponto"] is None
    assert item["motivo_sem_ponto"] == "sem_mapa_do_estado"


def test_medicao_de_outro_endereco_nao_tem_ponto(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _medir(fabrica, MEDICAO_FRACA, hash_="outro-endereco")
    item = _item(fabrica)
    assert item["ponto"] is None
    assert item["motivo_sem_ponto"] == "nao_medido"


def test_imovel_que_nao_passou_diz_que_nao_passou(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], caixa_disponivel=Decimal("1000"))
    item = _item(fabrica)
    assert item["passou_na_etapa1"] is False


def test_texto_precisao_acompanha_o_ponto(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    assert _item(fabrica)["texto_precisao"] is None
    _medir(fabrica, replace(MEDICAO_FRACA, precisao=PrecisaoEndereco.RUA))
    assert _item(fabrica)["texto_precisao"] == TEXTO_PRECISAO[PrecisaoEndereco.RUA]


def test_inicio_traz_os_mesmos_campos(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], datetime.now(UTC) - timedelta(minutes=5))
    _medir(fabrica, MEDICAO_FRACA)
    item = _item(fabrica, "/inicio")
    assert item["ponto"] == {"lat": -30.0, "lon": -51.2}
    assert {"precisao_ponto", "motivo_sem_ponto", "passou_na_etapa1", "texto_precisao"} <= set(item)


def test_sem_medicao_e_longe_do_que_procura_diz_longe(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    # Caixa e preço reprovam: o `localizar` não gasta consulta com ele.
    _preparar(
        fabrica,
        tmp_path,
        [LINHA_OK],
        caixa_disponivel=Decimal("1000"),
        preco_minimo=Decimal("50000"),
        preco_maximo=Decimal("100000"),
    )
    item = _item(fabrica)
    assert item["ponto"] is None
    assert item["motivo_sem_ponto"] == "longe_do_que_procura"


def test_longe_mas_ja_medido_mostra_o_ponto(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], caixa_disponivel=Decimal("1000"))
    _medir(fabrica, MEDICAO_FRACA)
    item = _item(fabrica)
    assert item["ponto"] is not None
    assert item["motivo_sem_ponto"] is None
