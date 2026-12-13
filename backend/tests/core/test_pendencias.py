from decimal import Decimal

from radar.core.achados import Achado, Fonte, ResultadoRegra
from radar.core.formato import formatar_reais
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


def test_so_a_anotacao_tira_a_pendencia_de_ocupacao() -> None:
    for fonte in (Fonte.EDITAL_IA, Fonte.PAGINA):
        desocupado = Achado(Regra.OCUPADO, ResultadoRegra.PASSOU, fonte)
        assert "ocupação: confira" in pendencias(desocupado, Decimal("1")), fonte


def test_motivos_de_interesse() -> None:
    r = aplicar_etapa1([imovel()], preferencias(), custos(), regras())[0]
    motivos = motivos_de_interesse(r)
    assert motivos[0].startswith("cabe no seu caixa com sobra de R$ ")
    assert "desconto de 20,00% sobre a avaliação do banco; confira o valor de mercado" in motivos
    assert motivos[-1] == "aceita financiamento"


def test_motivos_sem_financiamento_nem_sobra() -> None:
    r = aplicar_etapa1(
        [imovel(aceita_financiamento=False)],
        preferencias(caixa_disponivel=Decimal("1000000")),
        custos(),
        regras(),
    )[0]
    assert "aceita financiamento" not in motivos_de_interesse(r)


def test_motivo_de_quem_cabe_so_pela_folga_mostra_o_que_falta() -> None:
    folga = regras(folga_caixa_percentual=Decimal("10"))
    [r] = aplicar_etapa1([imovel()], preferencias(), custos(), folga)
    caixa_curto = preferencias(caixa_disponivel=r.caixa.total - Decimal("500"))
    [r] = aplicar_etapa1([imovel()], caixa_curto, custos(), folga)
    assert r.passou and r.so_pela_folga and r.sobra == Decimal("-500.00")
    motivos = motivos_de_interesse(r)
    assert motivos[0] == "cabe só pela folga do perfil (faltam R$ 500,00 do seu caixa)"
    assert not any("sobra" in m for m in motivos)


def test_motivo_de_quem_cabe_no_caixa_mostra_a_sobra() -> None:
    [r] = aplicar_etapa1([imovel()], preferencias(), custos(), regras())
    assert not r.so_pela_folga
    assert motivos_de_interesse(r)[0] == f"cabe no seu caixa com sobra de {formatar_reais(r.sobra)}"
