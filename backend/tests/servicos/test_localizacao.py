from pathlib import Path

from sqlalchemy import Engine

from radar.core.localizacao import Medicao, Ponto, PrecisaoEndereco
from radar.servicos.localizacao import medir_endereco
from tests.mapas_exemplo import CIDADE, PONTO, carregar_exemplo


def test_mede_pelo_numero(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.connect() as c:
        medicao = medir_endereco(c, CIDADE, "CENTRO", "R. DAS FLORES, N. 10, APTO 1")
    assert medicao.precisao is PrecisaoEndereco.NUMERO
    assert medicao.ponto == PONTO
    assert medicao.sinais is not None
    assert medicao.sinais.comercio == 12


def test_ponto_dado_pula_o_endereco(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.connect() as c:
        medicao = medir_endereco(c, CIDADE, "CENTRO", "", Ponto(-51.2, -29.999))
    assert medicao.precisao is PrecisaoEndereco.NUMERO
    assert medicao.sinais is not None
    assert medicao.sinais.distancia_vila_m == 0


def test_cidade_desconhecida_nao_acha(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.connect() as c:
        medicao = medir_endereco(c, "CIDADE QUE NAO EXISTE", "CENTRO", "RUA DAS FLORES, N. 10")
    assert medicao == Medicao(PrecisaoEndereco.NAO_ACHADO, None, None)


def test_rua_desconhecida_nao_acha(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.connect() as c:
        medicao = medir_endereco(c, CIDADE, "CENTRO", "RUA QUE NAO EXISTE, N. 10")
    assert medicao == Medicao(PrecisaoEndereco.NAO_ACHADO, None, None)
