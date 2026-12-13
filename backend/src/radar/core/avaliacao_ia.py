"""Métricas da avaliação da leitura de matrículas contra rótulos feitos à mão (sem I/O)."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from radar.core.analise import AnaliseMatricula, TipoOnus, UsoModelo

_UM_MILHAO = Decimal(1_000_000)
_CENTAVOS = Decimal("0.01")


class ErroPreco(Exception):
    """Falta o preço de um modelo, ou o arquivo de preços está inválido."""


@dataclass(frozen=True)
class Rotulo:
    arquivo: str  # PDF relativo a dados/avaliacao/
    # (tipo, cancelado), em ordem; repetidos ficam (duas penhoras são dois ônus).
    onus: tuple[tuple[TipoOnus, bool], ...]
    fracao_ideal: bool | None  # None: o usuário não soube dizer
    data_certidao: date | None


@dataclass(frozen=True)
class ResultadoDocumento:
    rotulo: Rotulo
    analise: AnaliseMatricula | None
    erro: str | None
    duracao_s: float
    custo_usd: Decimal


@dataclass(frozen=True)
class MetricasModelo:
    modelo: str
    documentos: int
    erros: int
    precisao_onus: Decimal | None
    revocacao_onus: Decimal | None
    acerto_fracao: Decimal | None
    acerto_data: Decimal | None
    tempo_medio_s: Decimal
    custo_total_usd: Decimal
    escaladas: int


def custo(uso: UsoModelo, precos: Mapping[str, tuple[Decimal, Decimal]]) -> Decimal:
    """Custo em dólares de uma chamada; `precos` é por milhão de tokens (entrada, saída)."""
    if uso.modelo.startswith("ollama:"):
        return Decimal(0)
    if uso.modelo not in precos:
        raise ErroPreco(f"sem preço para {uso.modelo} em precos_modelos.toml")
    entrada, saida = precos[uso.modelo]
    return (entrada * uso.tokens_entrada + saida * uso.tokens_saida) / _UM_MILHAO


def _razao(parte: int, total: int) -> Decimal | None:
    if total == 0:
        return None
    return (Decimal(parte) / Decimal(total)).quantize(_CENTAVOS)


def resumir(modelo: str, resultados: Sequence[ResultadoDocumento]) -> MetricasModelo:
    validos = [r for r in resultados if r.erro is None and r.analise is not None]
    acertos = previstos = rotulados = 0
    fracao_ok = fracao_total = data_ok = data_total = 0
    for r in validos:
        analise = r.analise
        assert analise is not None
        previsto = Counter((o.tipo, o.cancelado) for o in analise.onus)
        esperado = Counter(r.rotulo.onus)
        acertos += sum((previsto & esperado).values())
        previstos += sum(previsto.values())
        rotulados += sum(esperado.values())
        if r.rotulo.fracao_ideal is not None:
            fracao_total += 1
            fracao_ok += analise.fracao_ideal == r.rotulo.fracao_ideal
        if r.rotulo.data_certidao is not None:
            data_total += 1
            data_ok += analise.data_certidao == r.rotulo.data_certidao
    total = len(resultados)
    tempo = (
        (Decimal(str(sum(r.duracao_s for r in resultados))) / total).quantize(_CENTAVOS)
        if total
        else Decimal(0)
    )
    return MetricasModelo(
        modelo=modelo,
        documentos=total,
        erros=total - len(validos),
        precisao_onus=_razao(acertos, previstos),
        revocacao_onus=_razao(acertos, rotulados),
        acerto_fracao=_razao(fracao_ok, fracao_total),
        acerto_data=_razao(data_ok, data_total),
        tempo_medio_s=tempo,
        custo_total_usd=sum((r.custo_usd for r in resultados), Decimal(0)),
        escaladas=sum(1 for r in validos if r.analise is not None and r.analise.escalou),
    )
