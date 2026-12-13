from decimal import Decimal

from radar.core.achados import Achado, Fonte, ResultadoRegra
from radar.core.formato import formatar_percentual, formatar_reais
from radar.core.funil import ResultadoEtapa1

MATRICULA_NO_CARTORIO = "matrícula atualizada no cartório"
OCUPACAO_CONFIRA = "ocupação: confira"
VALOR_DE_MERCADO = "valor de mercado"


def pendencias(ocupacao: Achado | None, valor_mercado: Decimal | None) -> tuple[str, ...]:
    """O que continua com o usuário, mesmo num imóvel verificado pelo radar.

    `ocupacao` é o achado combinado da regra: só a anotação "desocupado" do próprio usuário
    tira a pendência da ocupação (um "desocupado" lido pela IA não basta).
    """
    itens = [MATRICULA_NO_CARTORIO]
    anotou_desocupado = (
        ocupacao is not None
        and ocupacao.resultado is ResultadoRegra.PASSOU
        and ocupacao.fonte is Fonte.ANOTACAO
    )
    if not anotou_desocupado:
        itens.append(OCUPACAO_CONFIRA)
    if valor_mercado is None:
        itens.append(VALOR_DE_MERCADO)
    return tuple(itens)


def motivos_de_interesse(resultado: ResultadoEtapa1) -> tuple[str, ...]:
    """Por que o imóvel interessa. Espera um resultado da etapa 1 que passou."""
    if resultado.so_pela_folga:
        # Aqui a sobra é negativa: mostra quanto falta do caixa, sem sinal.
        falta = formatar_reais(abs(resultado.sobra))
        motivos = [f"cabe só pela folga do perfil (faltam {falta} do seu caixa)"]
    else:
        motivos = [f"cabe no seu caixa com sobra de {formatar_reais(resultado.sobra)}"]
    motivos.append(
        f"desconto de {formatar_percentual(resultado.imovel.desconto)} sobre a avaliação do banco;"
        " confira o valor de mercado"
    )
    if resultado.imovel.aceita_financiamento:
        motivos.append("aceita financiamento")
    return tuple(motivos)
