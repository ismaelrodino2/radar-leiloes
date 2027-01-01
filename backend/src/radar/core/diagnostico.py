"""Por que o funil ficou vazio: em que passo os imóveis acabaram e se o filtro é possível."""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from radar.core.caixa import caixa_minimo_da_faixa
from radar.core.formato import formatar_reais
from radar.core.funil import MotivoReprovacao, ResultadoEtapa1, limite_do_caixa
from radar.core.preferencias import ParametrosCusto, Preferencias
from radar.core.regras import ConfiguracaoRegras, Regra

_MOTIVOS_DE_LOCAL = frozenset({MotivoReprovacao.ESTADO, MotivoReprovacao.CIDADE})


@dataclass(frozen=True)
class Diagnostico:
    """Cada contagem é um recorte da anterior."""

    na_lista: int
    no_local: int
    na_faixa: int
    sem_trava_de_financiamento: int
    compra_cabe: int
    tudo_cabe: int
    # O menor caixa necessário entre os que não caem pelo financiamento (None sem nenhum).
    menor_caixa: Decimal | None
    limite: Decimal
    preco_minimo: Decimal
    minimo_da_faixa: Decimal

    @property
    def impossivel(self) -> bool:
        """Nenhum imóvel da faixa de preço caberia, qualquer que fosse a lista do dia."""
        return self.minimo_da_faixa > self.limite


def diagnosticar(
    resultados: Iterable[ResultadoEtapa1],
    preferencias: Preferencias,
    custos: ParametrosCusto,
    regras: ConfiguracaoRegras,
) -> Diagnostico:
    limite = limite_do_caixa(preferencias, regras)
    na_lista = list(resultados)
    no_local = [r for r in na_lista if _MOTIVOS_DE_LOCAL.isdisjoint(r.motivos)]
    na_faixa = [r for r in no_local if MotivoReprovacao.PRECO not in r.motivos]
    sem_trava = [r for r in na_faixa if Regra.NAO_ACEITA_FINANCIAMENTO not in r.motivos]
    compra_cabe = [r for r in sem_trava if r.caixa.custo_da_compra <= limite]
    return Diagnostico(
        na_lista=len(na_lista),
        no_local=len(no_local),
        na_faixa=len(na_faixa),
        sem_trava_de_financiamento=len(sem_trava),
        compra_cabe=len(compra_cabe),
        tudo_cabe=sum(1 for r in compra_cabe if r.caixa.total <= limite),
        menor_caixa=min((r.caixa.total for r in sem_trava), default=None),
        limite=limite,
        preco_minimo=preferencias.preco_minimo,
        minimo_da_faixa=caixa_minimo_da_faixa(preferencias, custos),
    )


def explicar(d: Diagnostico) -> tuple[str, ...]:
    frases: list[str] = []
    if d.impossivel:
        preco, minimo = formatar_reais(d.preco_minimo), formatar_reais(d.minimo_da_faixa)
        frases.append(
            f"Com estas preferências nada pode passar: um imóvel de {preco}, o seu preço mínimo, "
            f"já pede pelo menos {minimo} (entrada, ITBI, registro e manutenção, sem contar "
            f"dívidas), e o seu limite é {formatar_reais(d.limite)}."
        )

    passos = (
        (d.na_lista, "na lista"),
        (d.no_local, "nos estados e cidades escolhidos"),
        (d.na_faixa, "na faixa de preço"),
        (d.sem_trava_de_financiamento, "que passam na regra do financiamento"),
        (d.compra_cabe, "em que o caixa cobre a compra"),
        (d.tudo_cabe, "em que cobre também as reservas"),
    )
    partes: list[str] = []
    for quantidade, nome in passos:
        partes.append(f"{quantidade} {nome}")
        if quantidade == 0:
            break
    frases.append(" → ".join(partes) + ".")

    if d.tudo_cabe:
        frases.append("O caixa cobre esses imóveis; outras regras ou o desconto mínimo os tiraram.")
    elif d.menor_caixa is not None:
        frases.append(
            f"O que pede menos caixa precisa de {formatar_reais(d.menor_caixa)}: "
            f"faltam {formatar_reais(d.menor_caixa - d.limite)}."
        )
    return tuple(frases)
