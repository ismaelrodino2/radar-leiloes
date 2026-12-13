from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from radar.core.imovel import Imovel


class EventoHistorico(StrEnum):
    ENTROU = "entrou"
    MUDOU = "mudou"
    SAIU = "saiu"
    VOLTOU = "voltou"


@dataclass(frozen=True)
class RegistroHistorico:
    registrado_em: datetime
    evento: EventoHistorico
    imovel: Imovel


@dataclass(frozen=True)
class QuedaPreco:
    imovel: Imovel  # estado depois da queda
    preco_antes: Decimal
    quando: datetime

    @property
    def queda_percentual(self) -> Decimal:
        queda = (self.preco_antes - self.imovel.preco) / self.preco_antes * 100
        return queda.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Diferencas:
    novos: tuple[Imovel, ...]
    voltaram: tuple[Imovel, ...]
    alterados: tuple[Imovel, ...]
    sairam: tuple[str, ...]
    duplicados: int

    @property
    def entraram(self) -> int:
        return len(self.novos) + len(self.voltaram)


def comparar_listas(
    ativos: Mapping[str, Imovel],
    fora_da_lista: AbstractSet[str],
    atuais: Sequence[Imovel],
) -> Diferencas:
    novos: list[Imovel] = []
    voltaram: list[Imovel] = []
    alterados: list[Imovel] = []
    vistos: set[str] = set()
    duplicados = 0
    for imovel in atuais:
        if imovel.numero in vistos:
            duplicados += 1
            continue
        vistos.add(imovel.numero)
        anterior = ativos.get(imovel.numero)
        if anterior is None:
            if imovel.numero in fora_da_lista:
                voltaram.append(imovel)
            else:
                novos.append(imovel)
        elif anterior != imovel:
            alterados.append(imovel)
    sairam = tuple(sorted(numero for numero in ativos if numero not in vistos))
    return Diferencas(
        novos=tuple(novos),
        voltaram=tuple(voltaram),
        alterados=tuple(alterados),
        sairam=sairam,
        duplicados=duplicados,
    )
