from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    gravar_medicao,
    ler_medicao,
    medicoes,
    medicoes_gravadas,
)
from radar.core.localizacao import (
    Medicao,
    Ponto,
    PrecisaoEndereco,
    SinaisCidade,
    SinaisLocalizacao,
)
from tests.fabricas import LINHA_OK, _coletar_arquivo

AGORA = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
NUMERO = "1000000000001"
COMPLETA = Medicao(
    PrecisaoEndereco.NUMERO_VIZINHO,
    Ponto(-51.2, -30.0),
    SinaisLocalizacao(
        comercio=42,
        renda_relativa=Decimal("0.700"),
        distancia_vila_m=80,
        enchente=None,
        urbano=True,
        cidade=SinaisCidade(Decimal("1.05"), Decimal("25.50"), None),
    ),
)


def test_grava_e_le_de_volta(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA)
    with fabrica.begin() as s:
        gravar_medicao(s, NUMERO, COMPLETA, "abc", "2026-12-14T12:00:00+00:00", AGORA)
    with fabrica() as s:
        assert ler_medicao(s, NUMERO) == COMPLETA
        assert medicoes_gravadas(s) == {NUMERO: ("abc", "2026-12-14T12:00:00+00:00")}


def test_regrava_por_cima_e_guarda_nao_achado(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA)
    nao_achado = Medicao(PrecisaoEndereco.NAO_ACHADO, None, None)
    with fabrica.begin() as s:
        gravar_medicao(s, NUMERO, COMPLETA, "abc", "v1", AGORA)
        gravar_medicao(s, NUMERO, nao_achado, "def", "v2", AGORA)
    with fabrica() as s:
        assert ler_medicao(s, NUMERO) == nao_achado
        assert ler_medicao(s, "9999999999999") is None
        assert medicoes_gravadas(s) == {NUMERO: ("def", "v2")}


def test_cidade_sem_nenhum_dado_volta_como_none(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA)
    sem_cidade = Medicao(
        PrecisaoEndereco.RUA,
        Ponto(-51.2, -30.0),
        SinaisLocalizacao(1, None, None, False, None, None),
    )
    with fabrica.begin() as s:
        gravar_medicao(s, NUMERO, sem_cidade, "abc", "v1", AGORA)
    with fabrica() as s:
        assert ler_medicao(s, NUMERO) == sem_cidade


def test_medicoes_em_lote(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA)
    with fabrica.begin() as s:
        gravar_medicao(s, NUMERO, COMPLETA, "abc", "v1", AGORA)
    with fabrica() as s:
        assert medicoes(s) == {NUMERO: COMPLETA}
        assert medicoes(s, [NUMERO]) == {NUMERO: COMPLETA}
        assert medicoes(s, ["9999999999999"]) == {}
