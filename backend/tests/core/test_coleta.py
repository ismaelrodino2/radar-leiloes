from datetime import UTC, datetime, timedelta

from radar.core.coleta import data_geracao_anterior, proximo_download_liberado

AGORA = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
HORA = timedelta(minutes=60)


def test_sem_tentativa_anterior_libera() -> None:
    assert proximo_download_liberado(None, AGORA, HORA) is None


def test_tentativa_recente_adia() -> None:
    ultima = AGORA - timedelta(minutes=59)
    assert proximo_download_liberado(ultima, AGORA, HORA) == ultima + HORA


def test_intervalo_cumprido_libera() -> None:
    assert proximo_download_liberado(AGORA - HORA, AGORA, HORA) is None


def test_data_anterior_bloqueia() -> None:
    assert data_geracao_anterior("11/12/2026", "12/12/2026") is True
    assert data_geracao_anterior("31/12/2025", "01/01/2026") is True


def test_data_igual_ou_posterior_nao_bloqueia() -> None:
    assert data_geracao_anterior("12/12/2026", "12/12/2026") is False
    assert data_geracao_anterior("13/12/2026", "12/12/2026") is False


def test_data_ausente_ou_fora_do_formato_nao_bloqueia() -> None:
    assert data_geracao_anterior(None, "12/12/2026") is False
    assert data_geracao_anterior("11/12/2026", None) is False
    assert data_geracao_anterior("2026-12-11", "12/12/2026") is False
    assert data_geracao_anterior("11/12/2026", "texto") is False
    assert data_geracao_anterior("31/02/2026", "12/12/2026") is False
