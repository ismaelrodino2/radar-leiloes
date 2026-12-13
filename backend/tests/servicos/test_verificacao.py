from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import ultimas_visitas
from radar.core.estado import StatusVisita
from radar.servicos.verificacao import ImovelDesconhecido, registrar_visita
from tests.fabricas import AGORA, LINHA_OK, _preparar, visita


def test_registrar_visita_grava_e_devolve_id(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    id_ = registrar_visita(fabrica, visita(status=StatusVisita.DESAFIO), AGORA)
    assert isinstance(id_, int)
    with fabrica() as s:
        assert ultimas_visitas(s) == {"1000000000001": AGORA}


def test_numero_desconhecido_nao_grava(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    with pytest.raises(ImovelDesconhecido):
        registrar_visita(fabrica, visita(numero="999"), AGORA)
    with fabrica() as s:
        assert ultimas_visitas(s) == {}
