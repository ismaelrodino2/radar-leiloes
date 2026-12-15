from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    gravar_marcas_abertura,
    ler_marcas_abertura,
    maior_id_do_historico,
)
from radar.core.inicio import registrar_abertura
from radar.servicos.inicio import numeros_novos_na_lista
from tests.fabricas import LINHA_OK, _coletar_arquivo

FabricaSessao = sessionmaker[Session]
NUMERO = "1000000000001"
OUTRO = "1000000000002"
LINHA_OUTRO = LINHA_OK.replace(NUMERO, OUTRO)
AGORA = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


def test_novos_na_lista_sem_marca_usa_24_horas(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA - timedelta(days=3))
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK, LINHA_OUTRO], AGORA - timedelta(hours=1))
    with fabrica() as s:
        assert numeros_novos_na_lista(s, AGORA) == {OUTRO}


def test_novos_na_lista_desde_a_ultima_abertura(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA - timedelta(hours=10))
    with fabrica.begin() as s:
        primeira = registrar_abertura(None, AGORA - timedelta(hours=5), maior_id_do_historico(s))
        gravar_marcas_abertura(s, primeira)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK, LINHA_OUTRO], AGORA - timedelta(hours=4))
    with fabrica.begin() as s:
        segunda = registrar_abertura(primeira, AGORA - timedelta(hours=2), maior_id_do_historico(s))
        gravar_marcas_abertura(s, segunda)
    with fabrica() as s:
        # A janela vai da abertura anterior a agora: só o que entrou depois dela.
        assert numeros_novos_na_lista(s, AGORA) == {OUTRO}


def test_novos_na_lista_inclui_quem_voltou(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA - timedelta(hours=10))
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OUTRO], AGORA - timedelta(hours=3))  # o primeiro sai
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA - timedelta(hours=1))  # e volta
    with fabrica() as s:
        assert numeros_novos_na_lista(s, AGORA) == {NUMERO, OUTRO}


def test_novos_na_lista_nao_registra_abertura(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA - timedelta(hours=1))
    with fabrica.begin() as s:
        marcas = registrar_abertura(None, AGORA - timedelta(hours=5), maior_id_do_historico(s))
        gravar_marcas_abertura(s, marcas)
    with fabrica() as s:
        numeros_novos_na_lista(s, AGORA)
        assert ler_marcas_abertura(s) == marcas  # nem mexe nas marcas de quem já abriu


def test_novos_na_lista_sem_marca_continua_sem_marca(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA - timedelta(hours=1))
    with fabrica() as s:
        assert numeros_novos_na_lista(s, AGORA) == {NUMERO}
        assert ler_marcas_abertura(s) is None
