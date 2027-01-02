from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from radar.core.imovel import Imovel
from radar.core.preferencias import ParametrosCusto, Preferencias

RESERVA_DIVIDAS_PERCENTUAL = Decimal("10")
MESES_MANUTENCAO = 12

_CEM = Decimal("100")
_CENTAVO = Decimal("0.01")


@dataclass(frozen=True)
class CaixaNecessario:
    entrada: Decimal
    itbi: Decimal
    registro: Decimal
    comissao: Decimal
    reserva_dividas: Decimal
    manutencao: Decimal

    @property
    def custo_da_compra(self) -> Decimal:
        return self.entrada + self.itbi + self.registro + self.comissao

    @property
    def reservas(self) -> Decimal:
        """Precaução, não preço: dívidas que podem aparecer e a manutenção até vender ou alugar."""
        return self.reserva_dividas + self.manutencao

    @property
    def total(self) -> Decimal:
        return self.custo_da_compra + self.reservas


def _centavos(valor: Decimal) -> Decimal:
    return valor.quantize(_CENTAVO, ROUND_HALF_UP)


def _percentual(base: Decimal, percentual: Decimal) -> Decimal:
    return _centavos(base * percentual / _CEM)


def financiavel(imovel: Imovel, preferencias: Preferencias) -> bool:
    """O imóvel aceita financiamento, e o valor financiado alcança o mínimo que a página exige."""
    if not imovel.aceita_financiamento:
        return False
    minimo = imovel.lote.financiamento_minimo if imovel.lote is not None else None
    return minimo is None or (
        _percentual(imovel.preco, preferencias.percentual_financiado) >= minimo
    )


def calcular_caixa_necessario(
    imovel: Imovel, preferencias: Preferencias, custos: ParametrosCusto
) -> CaixaNecessario:
    if preferencias.financiar and financiavel(imovel, preferencias):
        entrada = _percentual(imovel.preco, _CEM - preferencias.percentual_financiado)
    else:
        entrada = _centavos(imovel.preco)
    comissao = (
        _percentual(imovel.preco, custos.comissao_leiloeiro_percentual)
        if imovel.modalidade.cobra_comissao
        else _centavos(Decimal(0))
    )
    # Só a frase da página do lote ("serão quitados pelo vendedor") dispensa a reserva.
    sem_dividas = imovel.lote is not None and imovel.lote.vendedor_quita_dividas
    return CaixaNecessario(
        entrada=entrada,
        itbi=_percentual(imovel.preco, custos.itbi_percentual(imovel.uf, imovel.cidade)),
        registro=_percentual(imovel.preco, custos.registro_percentual),
        comissao=comissao,
        reserva_dividas=(
            _centavos(Decimal(0))
            if sem_dividas
            else _percentual(imovel.avaliacao, RESERVA_DIVIDAS_PERCENTUAL)
        ),
        manutencao=_centavos(custos.manutencao_mensal * MESES_MANUTENCAO),
    )


def caixa_minimo_da_faixa(preferencias: Preferencias, custos: ParametrosCusto) -> Decimal:
    """O menor caixa que um imóvel da faixa de preço pode pedir, qualquer que seja a lista.

    Sem comissão e sem a reserva de dívidas: ela depende da avaliação, que pode ser menor que o
    preço (acontece no Leilão SFI).
    """
    preco = preferencias.preco_minimo
    a_vista = _CEM - preferencias.percentual_financiado if preferencias.financiar else _CEM
    itbi = min((custos.itbi_percentual_padrao, *custos.itbi_por_municipio.values()))
    return (
        _percentual(preco, a_vista)
        + _percentual(preco, itbi)
        + _percentual(preco, custos.registro_percentual)
        + _centavos(custos.manutencao_mensal * MESES_MANUTENCAO)
    )
