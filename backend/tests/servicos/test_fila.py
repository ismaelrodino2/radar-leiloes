from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import ler_configuracao
from radar.core.estado import StatusVisita
from radar.servicos.fila import ItemFila, montar_fila
from radar.servicos.verificacao import registrar_visita
from tests.fabricas import AGORA, HORA, LINHA_OK, LINK_OK, _coletar_arquivo, _preparar, visita

NUMERO = "1000000000001"


def _numeros(fabrica: sessionmaker[Session], limite: int = 10) -> list[str]:
    with fabrica() as s:
        configuracao = ler_configuracao(s)
        assert configuracao is not None
        return [i.numero for i in montar_fila(s, configuracao, limite)]


def test_fila_so_com_quem_passa_e_nao_foi_visitado(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    fora = LINHA_OK.replace(NUMERO, "1000000000002").replace("PORTO ALEGRE", "CANOAS")
    _preparar(fabrica, tmp_path, [LINHA_OK, fora])
    with fabrica() as s:
        configuracao = ler_configuracao(s)
        assert configuracao is not None
        assert montar_fila(s, configuracao) == [ItemFila(NUMERO, LINK_OK)]
    registrar_visita(fabrica, visita(numero=NUMERO), AGORA + HORA)
    assert _numeros(fabrica) == []


def test_mudanca_no_csv_volta_para_a_fila(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(numero=NUMERO), AGORA + HORA)
    _coletar_arquivo(
        fabrica, tmp_path, [LINHA_OK.replace("150.000,00", "149.000,00")], AGORA + 2 * HORA
    )
    assert _numeros(fabrica) == [NUMERO]


def test_csv_igual_nao_devolve_visitado_para_a_fila(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(numero=NUMERO), AGORA + HORA)
    outro = LINHA_OK.replace(NUMERO, "1000000000002")
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK, outro], AGORA + 2 * HORA)
    assert _numeros(fabrica) == ["1000000000002"]


def test_so_links_da_caixa_e_ordem_por_caixa_e_limite(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    caro = LINHA_OK.replace(NUMERO, "1000000000002").replace("150.000,00", "155.000,00")
    estranho = LINHA_OK.replace(NUMERO, "1000000000003").replace(
        "https://venda-imoveis.caixa.gov.br/", "https://exemplo.com/"
    )
    _preparar(fabrica, tmp_path, [caro, estranho, LINHA_OK], caixa_disponivel=Decimal("1000000"))
    assert _numeros(fabrica) == [NUMERO, "1000000000002"]
    assert _numeros(fabrica, limite=1) == [NUMERO]


def test_sem_coleta_a_fila_e_vazia(fabrica: sessionmaker[Session]) -> None:
    from tests.fabricas import _configurar

    _configurar(fabrica)
    assert _numeros(fabrica) == []


@pytest.mark.parametrize("status", [StatusVisita.ERRO, StatusVisita.DESAFIO])
def test_visita_que_falhou_continua_na_fila(
    fabrica: sessionmaker[Session], tmp_path: Path, status: StatusVisita
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(numero=NUMERO, status=status), AGORA + HORA)
    assert _numeros(fabrica) == [NUMERO]
    registrar_visita(fabrica, visita(numero=NUMERO), AGORA + 2 * HORA)  # ok
    assert _numeros(fabrica) == []
