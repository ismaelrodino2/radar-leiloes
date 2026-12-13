"""Dinheiro e percentual no padrão brasileiro, sem `locale`."""

from decimal import Decimal


def _numero_br(valor: Decimal) -> str:
    texto = f"{valor:,.2f}"
    return texto.replace(",", "#").replace(".", ",").replace("#", ".")


def formatar_reais(valor: Decimal) -> str:
    texto = _numero_br(abs(valor))
    sinal = "-" if valor < 0 else ""
    return f"{sinal}R$ {texto}"


def formatar_percentual(valor: Decimal) -> str:
    return f"{_numero_br(valor)}%"
