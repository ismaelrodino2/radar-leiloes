from datetime import UTC, date, datetime, timedelta

from radar.core.coleta import (
    OrigemColeta,
    RegistroColeta,
    ResultadoColeta,
    data_geracao_anterior,
    foi_bloqueio,
    lista_parada,
    proximo_download_liberado,
)

AGORA = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
HORA = timedelta(minutes=60)


def test_sem_tentativa_anterior_libera() -> None:
    assert proximo_download_liberado(None, None, AGORA, HORA) is None


def test_tentativa_recente_adia() -> None:
    ultima = AGORA - timedelta(minutes=59)
    assert proximo_download_liberado(ultima, None, AGORA, HORA) == ultima + HORA


def test_intervalo_cumprido_libera() -> None:
    assert proximo_download_liberado(AGORA - HORA, None, AGORA, HORA) is None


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


def test_proximo_download_respeita_bloqueio() -> None:
    ultima = AGORA - timedelta(hours=2)
    bloqueio = AGORA - timedelta(minutes=10)
    assert proximo_download_liberado(ultima, bloqueio, AGORA, HORA) == bloqueio + HORA


def test_bloqueio_antigo_nao_atrapalha() -> None:
    ultima = AGORA - timedelta(minutes=30)
    bloqueio = AGORA - timedelta(hours=3)
    assert proximo_download_liberado(ultima, bloqueio, AGORA, HORA) == ultima + HORA
    assert proximo_download_liberado(None, bloqueio, AGORA, HORA) is None


def test_foi_bloqueio() -> None:
    def coleta(origem: OrigemColeta, status: int | None) -> RegistroColeta:
        return RegistroColeta(AGORA, origem, ResultadoColeta.FALHA, status_http=status)

    assert foi_bloqueio(coleta(OrigemColeta.DOWNLOAD, 302)) is True
    assert foi_bloqueio(coleta(OrigemColeta.DOWNLOAD, 500)) is False
    assert foi_bloqueio(coleta(OrigemColeta.DOWNLOAD, None)) is False
    assert foi_bloqueio(coleta(OrigemColeta.ARQUIVO, 302)) is False


def test_lista_parada_depois_de_tres_dias_uteis() -> None:
    # 24/12/2026 é quinta: 25, 28 e 29 são os três dias úteis (feriado conta).
    assert lista_parada("24/12/2026", date(2026, 12, 28)) is False
    assert lista_parada("24/12/2026", date(2026, 12, 29)) is True


def test_fim_de_semana_nao_e_lista_parada() -> None:
    assert lista_parada("18/12/2026", date(2026, 12, 20)) is False
    assert lista_parada("18/12/2026", date(2026, 12, 21)) is False


def test_lista_sem_data_valida_nao_e_dada_como_parada() -> None:
    assert lista_parada(None, date(2026, 12, 29)) is False
    assert lista_parada("sem data", date(2026, 12, 29)) is False
    assert lista_parada("31/12/2026", date(2026, 12, 29)) is False
