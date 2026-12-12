from datetime import UTC, datetime, timedelta

from radar.core.coleta import proximo_download_liberado

AGORA = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
HORA = timedelta(minutes=60)


def test_sem_tentativa_anterior_libera() -> None:
    assert proximo_download_liberado(None, AGORA, HORA) is None


def test_tentativa_recente_adia() -> None:
    ultima = AGORA - timedelta(minutes=59)
    assert proximo_download_liberado(ultima, AGORA, HORA) == ultima + HORA


def test_intervalo_cumprido_libera() -> None:
    assert proximo_download_liberado(AGORA - HORA, AGORA, HORA) is None
