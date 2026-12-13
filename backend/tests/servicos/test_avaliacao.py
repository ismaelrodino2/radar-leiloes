from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from radar.core.coleta import OrigemColeta
from radar.core.configuracao import Configuracao
from radar.servicos.avaliacao import avaliar_ativos
from radar.servicos.coleta import executar_coleta
from tests.fabricas import LINHA_OK, custos, montar_csv, preferencias, regras

AGORA = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
HORA = timedelta(minutes=60)


def test_avalia_so_os_ativos(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    executar_coleta(
        fabrica, lambda: montar_csv(LINHA_OK), OrigemColeta.ARQUIVO, tmp_path, AGORA, HORA
    )
    with fabrica() as s:
        av = avaliar_ativos(s, Configuracao(preferencias(), custos(), regras()))
    assert av is not None and av.data_geracao == "11/12/2026"
    assert [r.imovel.numero for r in av.resultados] == ["1000000000001"]


def test_sem_coleta_devolve_none(fabrica: sessionmaker[Session]) -> None:
    with fabrica() as s:
        assert avaliar_ativos(s, Configuracao(preferencias(), custos(), regras())) is None
