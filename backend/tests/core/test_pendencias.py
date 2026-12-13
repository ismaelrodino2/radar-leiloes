from decimal import Decimal

from radar.core.achados import Achado, Fonte, ResultadoRegra
from radar.core.funil import aplicar_etapa1
from radar.core.pendencias import motivos_de_interesse, pendencias
from radar.core.regras import Regra
from tests.fabricas import custos, imovel, preferencias, regras


def test_pendencias_somem_com_anotacao() -> None:
    assert pendencias(None, None) == (
        "matrícula atualizada no cartório",
        "ocupação: confira",
        "valor de mercado",
    )
    desocupado = Achado(Regra.OCUPADO, ResultadoRegra.PASSOU, Fonte.ANOTACAO)
    assert pendencias(desocupado, Decimal("1")) == ("matrícula atualizada no cartório",)


def test_anotacao_de_ocupado_continua_pendente() -> None:
    ocupado = Achado(Regra.OCUPADO, ResultadoRegra.ACHOU, Fonte.ANOTACAO)
    assert "ocupação: confira" in pendencias(ocupado, Decimal("1"))


def test_motivos_de_interesse() -> None:
    r = aplicar_etapa1([imovel()], preferencias(), custos(), regras())[0]
    motivos = motivos_de_interesse(r)
    assert motivos[0].startswith("cabe no seu caixa com sobra de R$ ")
    assert "desconto de 20,00% sobre a avaliação do banco" in motivos
    assert motivos[-1] == "aceita financiamento"


def test_motivos_sem_financiamento_nem_sobra() -> None:
    r = aplicar_etapa1(
        [imovel(aceita_financiamento=False)],
        preferencias(caixa_disponivel=Decimal("1000000")),
        custos(),
        regras(),
    )[0]
    assert "aceita financiamento" not in motivos_de_interesse(r)
