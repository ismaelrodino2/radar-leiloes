from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from radar.core.achados import Achado, Fonte, ResultadoRegra
from radar.core.regras import Regra

_CEM = Decimal("100")
_CENTAVO = Decimal("0.01")


class Ocupacao(StrEnum):
    OCUPADO = "ocupado"
    DESOCUPADO = "desocupado"


@dataclass(frozen=True)
class Anotacao:
    id: int
    data: date
    texto: str
    ocupacao: Ocupacao | None
    criada_em: datetime


def achado_ocupacao(anotacoes: Sequence[Anotacao]) -> Achado | None:
    """A anotação mais recente que marcou ocupação (por data, depois por criação) vale."""
    marcadas = [a for a in anotacoes if a.ocupacao is not None]
    if not marcadas:
        return None
    vale = max(marcadas, key=lambda a: (a.data, a.criada_em, a.id))
    resultado = ResultadoRegra.ACHOU if vale.ocupacao is Ocupacao.OCUPADO else ResultadoRegra.PASSOU
    return Achado(Regra.OCUPADO, resultado, Fonte.ANOTACAO, f"anotação de {vale.data:%d/%m/%Y}")


def desconto_real(preco: Decimal, valor_mercado: Decimal | None) -> Decimal | None:
    """Desconto sobre o valor de mercado anotado pelo usuário; não substitui o da Caixa."""
    if valor_mercado is None or valor_mercado <= 0:
        return None
    return ((1 - preco / valor_mercado) * _CEM).quantize(_CENTAVO, ROUND_HALF_UP)
