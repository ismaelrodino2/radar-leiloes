from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from radar.core.caixa import CaixaNecessario, calcular_caixa_necessario
from radar.core.imovel import Imovel
from radar.core.preferencias import ParametrosCusto, Preferencias
from radar.core.texto import normalizar_texto

_CENTAVO = Decimal("0.01")


class MotivoReprovacao(StrEnum):
    CIDADE = "cidade"
    PRECO = "preço"
    DESCONTO = "desconto"
    CAIXA = "caixa"


@dataclass(frozen=True)
class ResultadoEtapa1:
    imovel: Imovel
    caixa: CaixaNecessario
    sobra: Decimal
    motivos: tuple[MotivoReprovacao, ...]

    @property
    def passou(self) -> bool:
        return not self.motivos


def aplicar_etapa1(
    imoveis: Iterable[Imovel], preferencias: Preferencias, custos: ParametrosCusto
) -> list[ResultadoEtapa1]:
    cidades = {normalizar_texto(c) for c in preferencias.cidades}
    resultados: list[ResultadoEtapa1] = []
    for imovel in imoveis:
        caixa = calcular_caixa_necessario(imovel, preferencias, custos)
        sobra = (preferencias.caixa_disponivel - caixa.total).quantize(_CENTAVO, ROUND_HALF_UP)
        motivos: list[MotivoReprovacao] = []
        if cidades and normalizar_texto(imovel.cidade) not in cidades:
            motivos.append(MotivoReprovacao.CIDADE)
        if not preferencias.preco_minimo <= imovel.preco <= preferencias.preco_maximo:
            motivos.append(MotivoReprovacao.PRECO)
        if imovel.desconto < preferencias.desconto_minimo:
            motivos.append(MotivoReprovacao.DESCONTO)
        if caixa.total > preferencias.caixa_disponivel:
            motivos.append(MotivoReprovacao.CAIXA)
        resultados.append(ResultadoEtapa1(imovel, caixa, sobra, tuple(motivos)))
    return resultados
