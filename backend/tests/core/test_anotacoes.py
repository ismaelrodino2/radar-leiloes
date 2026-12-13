from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from radar.core.achados import Achado, Fonte, ResultadoRegra
from radar.core.anotacoes import Anotacao, Ocupacao, achado_ocupacao, desconto_real
from radar.core.regras import Regra

T1 = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)
HORA = timedelta(hours=1)


def _anot(dia: int, ocupacao: Ocupacao | None, criada: datetime = T1, i: int = 1) -> Anotacao:
    return Anotacao(i, date(2026, 12, dia), "x", ocupacao, criada)


def test_vale_a_anotacao_mais_recente() -> None:
    a = achado_ocupacao(
        [_anot(10, Ocupacao.OCUPADO), _anot(12, Ocupacao.DESOCUPADO), _anot(11, None)]
    )
    assert a == Achado(
        Regra.OCUPADO, ResultadoRegra.PASSOU, Fonte.ANOTACAO, "anotação de 12/12/2026"
    )


def test_mesma_data_vale_a_criada_por_ultimo() -> None:
    a = achado_ocupacao(
        [_anot(12, Ocupacao.DESOCUPADO, T1, 1), _anot(12, Ocupacao.OCUPADO, T1 + HORA, 2)]
    )
    assert a is not None and a.resultado == ResultadoRegra.ACHOU


def test_sem_anotacao_de_ocupacao_nao_ha_achado() -> None:
    assert achado_ocupacao([]) is None
    assert achado_ocupacao([_anot(12, None)]) is None


def test_desconto_real() -> None:
    assert desconto_real(Decimal("150000"), Decimal("200000")) == Decimal("25.00")
    assert desconto_real(Decimal("150000"), None) is None
    assert desconto_real(Decimal("150000"), Decimal("0")) is None
    assert desconto_real(Decimal("200000"), Decimal("150000")) == Decimal("-33.33")


@pytest.mark.parametrize("valor", [Decimal("0"), Decimal("-5")])
def test_valor_de_mercado_nao_positivo_nao_gera_desconto(valor: Decimal) -> None:
    assert desconto_real(Decimal("100"), valor) is None
