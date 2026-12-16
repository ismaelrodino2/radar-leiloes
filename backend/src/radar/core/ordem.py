"""Ordem da lista de imóveis e o "quase passou": regras puras, sem I/O.

"Quase passou" é o imóvel em `fora_do_funil` com exatamente um motivo de reprovação da etapa 1.
Quem saiu da lista, quem passou e quem tem red flag como estado nunca entram, mesmo com um motivo.
Um item ainda pode trazer red flag das anotações do próprio usuário: elas não entram nos motivos.
"""

from collections.abc import Set as AbstractSet
from decimal import Decimal
from enum import StrEnum
from typing import Any

from radar.core.avaliado import ImovelAvaliado
from radar.core.estado import EstadoImovel
from radar.core.funil import MotivoReprovacao

# Do que mais interessa para o que menos: quem foi verificado vem antes de quem só cabe no caixa,
# e os dois antes de quem tem pendência, red flag, ficou fora do funil ou saiu da lista.
ORDEM_DOS_ESTADOS: tuple[EstadoImovel, ...] = (
    EstadoImovel.VERIFICADO,
    EstadoImovel.CABE_NO_CAIXA,
    EstadoImovel.NAO_VERIFICADO,
    EstadoImovel.RED_FLAG,
    EstadoImovel.FORA_DO_FUNIL,
    EstadoImovel.SAIU_DA_LISTA,
)


class OrdemImoveis(StrEnum):
    RELEVANCIA = "relevancia"
    NOVOS = "novos"
    MENOR_CAIXA = "menor_caixa"
    MAIOR_DESCONTO = "maior_desconto"


def quase_passou(item: ImovelAvaliado) -> bool:
    """Fora do funil por um único motivo."""
    return item.estado is EstadoImovel.FORA_DO_FUNIL and len(item.resultado.motivos) == 1


def falta_caixa(item: ImovelAvaliado) -> Decimal | None:
    """Quanto falta de caixa, positivo, só quando o único motivo da reprovação é o caixa."""
    if quase_passou(item) and item.resultado.motivos == (MotivoReprovacao.CAIXA,):
        return -item.resultado.sobra
    return None


def _desconto(item: ImovelAvaliado) -> Decimal:
    if item.desconto_real is not None:
        return item.desconto_real
    return item.resultado.imovel.desconto


def _relevancia(item: ImovelAvaliado) -> tuple[Any, ...]:
    # Só dentro do "Fora do funil" menos motivos vem primeiro; nos outros estados vale o caixa.
    motivos = len(item.resultado.motivos) if item.estado is EstadoImovel.FORA_DO_FUNIL else 0
    return (
        ORDEM_DOS_ESTADOS.index(item.estado),
        motivos,
        item.resultado.caixa.total,
        item.resultado.imovel.numero,
    )


def chave_de_ordem(
    item: ImovelAvaliado,
    ordem: OrdemImoveis = OrdemImoveis.RELEVANCIA,
    novos: AbstractSet[str] = frozenset(),
) -> tuple[Any, ...]:
    numero = item.resultado.imovel.numero
    if ordem is OrdemImoveis.MENOR_CAIXA:
        return (item.resultado.caixa.total, numero)
    if ordem is OrdemImoveis.MAIOR_DESCONTO:
        return (-_desconto(item), numero)
    if ordem is OrdemImoveis.NOVOS:
        return (0 if numero in novos else 1, *_relevancia(item))
    return _relevancia(item)
