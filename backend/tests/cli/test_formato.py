from decimal import Decimal

from radar.cli.formato import formatar_percentual, formatar_reais


def test_formatar_reais() -> None:
    assert formatar_reais(Decimal("60300")) == "R$ 60.300,00"
    assert formatar_reais(Decimal("1316368.95")) == "R$ 1.316.368,95"
    assert formatar_reais(Decimal("-700")) == "-R$ 700,00"


def test_formatar_percentual() -> None:
    assert formatar_percentual(Decimal("6.25")) == "6,25%"
    assert formatar_percentual(Decimal("20")) == "20,00%"
