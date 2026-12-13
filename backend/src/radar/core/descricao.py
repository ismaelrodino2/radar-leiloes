import re
from dataclasses import dataclass
from decimal import Decimal

from radar.core.texto import normalizar_texto

_AREA_TOTAL = re.compile(r"(\d+(?:\.\d+)?) de area total")
_AREA_PRIVATIVA = re.compile(r"(\d+(?:\.\d+)?) de area privativa")
_QUARTOS = re.compile(r"(\d+) qto")
_VAGAS = re.compile(r"(\d+) vaga")
_FRACAO = (
    "fracao ideal",
    "nua propriedade",
    "venda de direitos",
    "direitos aquisitivos",
    "cessao de direitos",
)


@dataclass(frozen=True)
class Descricao:
    tipo: str | None
    area_total: Decimal | None
    area_privativa: Decimal | None
    quartos: int | None
    vagas: int | None
    menciona_fracao: bool


def _area(padrao: re.Pattern[str], texto: str) -> Decimal | None:
    achado = padrao.search(texto)
    if achado is None:
        return None
    valor = Decimal(achado.group(1))
    return valor if valor > 0 else None


def _inteiro(padrao: re.Pattern[str], texto: str) -> int | None:
    achado = padrao.search(texto)
    return int(achado.group(1)) if achado else None


def ler_descricao(texto: str) -> Descricao:
    normalizado = normalizar_texto(texto)
    tipo = texto.split(",", 1)[0].strip() or None
    return Descricao(
        tipo=tipo,
        area_total=_area(_AREA_TOTAL, normalizado),
        area_privativa=_area(_AREA_PRIVATIVA, normalizado),
        quartos=_inteiro(_QUARTOS, normalizado),
        vagas=_inteiro(_VAGAS, normalizado),
        menciona_fracao=any(t in normalizado for t in _FRACAO),
    )
