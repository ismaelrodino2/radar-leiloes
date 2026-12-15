"""Regras do início do Radar: novidades, melhores oportunidades e marcas de abertura."""

from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from radar.core.avaliado import ImovelAvaliado
from radar.core.estado import EstadoImovel
from radar.core.historico import QuedaPreco

QUANTOS_MELHORES = 3
INTERVALO_ABERTURA = timedelta(minutes=30)
JANELA_PRIMEIRA_ABERTURA = timedelta(hours=24)

_SEM_NOVIDADE = frozenset({EstadoImovel.FORA_DO_FUNIL, EstadoImovel.SAIU_DA_LISTA})
_ELEGIVEIS = frozenset({EstadoImovel.VERIFICADO, EstadoImovel.CABE_NO_CAIXA})


class TipoNovidade(StrEnum):
    NOVO = "novo"
    VOLTOU = "voltou"
    CAIU = "caiu"


@dataclass(frozen=True)
class Novidade:
    tipo: TipoNovidade
    queda_percentual: Decimal | None = None  # só em CAIU


def _queda_mais_antiga(quedas: Sequence[QuedaPreco]) -> dict[str, QuedaPreco]:
    primeira: dict[str, QuedaPreco] = {}
    for q in quedas:
        numero = q.imovel.numero
        if numero not in primeira or q.quando < primeira[numero].quando:
            primeira[numero] = q
    return primeira


def novidades(
    avaliados: Sequence[ImovelAvaliado],
    entraram: AbstractSet[str],
    voltaram: AbstractSet[str],
    quedas: Sequence[QuedaPreco],
) -> dict[str, Novidade]:
    """A novidade de cada imóvel que passa na etapa 1 e está na lista (novo > voltou > caiu)."""
    primeiras = _queda_mais_antiga(quedas)
    resultado: dict[str, Novidade] = {}
    for a in avaliados:
        if a.estado in _SEM_NOVIDADE:
            continue
        imovel = a.resultado.imovel
        numero = imovel.numero
        if numero in entraram:
            resultado[numero] = Novidade(TipoNovidade.NOVO)
        elif numero in voltaram:
            resultado[numero] = Novidade(TipoNovidade.VOLTOU)
        elif numero in primeiras and imovel.preco < primeiras[numero].preco_antes:
            antes = primeiras[numero].preco_antes
            percentual = ((antes - imovel.preco) / antes * 100).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            resultado[numero] = Novidade(TipoNovidade.CAIU, percentual)
    return resultado


def elegivel_a_melhor(a: ImovelAvaliado) -> bool:
    fraca = a.resultado.localizacao is not None and a.resultado.localizacao.fraca
    return a.estado in _ELEGIVEIS and not a.resultado.so_pela_folga and not fraca


def _chave(a: ImovelAvaliado) -> tuple[Decimal, bool, int, Decimal, str]:
    r = a.resultado
    nota = r.localizacao.nota if r.localizacao is not None else None
    return (-r.sobra, nota is None, -(nota or 0), -r.imovel.desconto, r.imovel.numero)


def melhores(
    avaliados: Sequence[ImovelAvaliado], quantos: int = QUANTOS_MELHORES
) -> list[ImovelAvaliado]:
    """Os elegíveis com mais sobra; empate: maior nota, maior desconto, número crescente."""
    return sorted((a for a in avaliados if elegivel_a_melhor(a)), key=_chave)[:quantos]


def oportunidades_novas(
    avaliados: Sequence[ImovelAvaliado], novas: Mapping[str, Novidade]
) -> list[ImovelAvaliado]:
    """Novidades elegíveis a melhor, na ordem de `melhores`."""
    return melhores(
        [a for a in avaliados if a.resultado.imovel.numero in novas], quantos=len(avaliados)
    )


@dataclass(frozen=True)
class MarcasAbertura:
    """As marcas de abertura, em horário e em id de `historico_imoveis`.

    O id vale mais que o horário: a coleta carimba o horário do início e grava no fim, então um
    evento pode ter horário anterior à abertura e ainda não estar no banco quando ela aconteceu.
    """

    ultima: datetime  # última abertura de qualquer tipo
    marca: datetime  # última abertura que contou
    desde: datetime  # a marca anterior: começo da janela das novidades
    ultima_id: int  # maior id do histórico na última abertura de qualquer tipo
    marca_id: int  # maior id do histórico na última abertura que contou
    desde_id: int | None  # o id da marca anterior; None na primeira abertura (vale `desde`)


def registrar_abertura(
    atual: MarcasAbertura | None, agora: datetime, historico_ate: int
) -> MarcasAbertura:
    """As marcas depois de abrir o Radar agora, com `historico_ate` o maior id do histórico."""
    if atual is None:
        return MarcasAbertura(
            agora, agora, agora - JANELA_PRIMEIRA_ABERTURA, historico_ate, historico_ate, None
        )
    if agora - atual.marca < INTERVALO_ABERTURA:
        return replace(atual, ultima=agora, ultima_id=historico_ate)
    return MarcasAbertura(agora, agora, atual.marca, historico_ate, historico_ate, atual.marca_id)
