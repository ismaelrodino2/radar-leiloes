from datetime import timedelta

import pytest

from radar.core.documentos import StatusDocumento, precisa_baixar, url_edital, url_matricula
from tests.fabricas import AGORA


def test_url_da_matricula_completa_com_zeros() -> None:
    assert (
        url_matricula("RS", "10000001")
        == "https://venda-imoveis.caixa.gov.br/editais/matricula/RS/0000010000001.pdf"
    )


def test_url_do_edital() -> None:
    assert (
        url_edital("EL00000000CPAEX")
        == "https://venda-imoveis.caixa.gov.br/editais/EL00000000CPAEX.PDF"
    )


@pytest.mark.parametrize(
    ("status", "horas", "esperado"),
    [
        (None, None, True),
        (StatusDocumento.BAIXADO, 1000, False),
        (StatusDocumento.ERRO, 23, False),
        (StatusDocumento.ERRO, 24, True),
        (StatusDocumento.INDISPONIVEL, 24 * 7 - 1, False),
        (StatusDocumento.INDISPONIVEL, 24 * 7, True),
    ],
)
def test_precisa_baixar(status: StatusDocumento | None, horas: int | None, esperado: bool) -> None:
    ultima = None if horas is None else AGORA - timedelta(hours=horas)
    assert precisa_baixar(status, ultima, AGORA) is esperado
