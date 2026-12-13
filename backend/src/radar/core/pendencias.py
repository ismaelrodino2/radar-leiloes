from decimal import Decimal

from radar.core.achados import Achado, ResultadoRegra
from radar.core.formato import formatar_percentual, formatar_reais
from radar.core.funil import ResultadoEtapa1

MATRICULA_NO_CARTORIO = "matrícula atualizada no cartório"
OCUPACAO_CONFIRA = "ocupação: confira"
VALOR_DE_MERCADO = "valor de mercado"


def pendencias(ocupacao: Achado | None, valor_mercado: Decimal | None) -> tuple[str, ...]:
    """O que continua com o usuário, mesmo num imóvel verificado pelo radar."""
    itens = [MATRICULA_NO_CARTORIO]
    if ocupacao is None or ocupacao.resultado is not ResultadoRegra.PASSOU:
        itens.append(OCUPACAO_CONFIRA)
    if valor_mercado is None:
        itens.append(VALOR_DE_MERCADO)
    return tuple(itens)


def motivos_de_interesse(resultado: ResultadoEtapa1) -> tuple[str, ...]:
    """Por que o imóvel interessa. Espera um resultado da etapa 1 que passou."""
    motivos = [f"cabe no seu caixa com sobra de {formatar_reais(resultado.sobra)}"]
    motivos.append(
        f"desconto de {formatar_percentual(resultado.imovel.desconto)} sobre a avaliação do banco"
    )
    if resultado.imovel.aceita_financiamento:
        motivos.append("aceita financiamento")
    return tuple(motivos)
