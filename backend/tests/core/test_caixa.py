from decimal import Decimal

from radar.core.caixa import calcular_caixa_necessario
from radar.core.imovel import Modalidade
from radar.core.municipios import Municipio
from tests.fabricas import SAO_LEOPOLDO, custos, imovel, preferencias

VILA_AURORA_SP = Municipio("3599001", "Vila Aurora", "SP")


def test_caixa_imovel_financiado_em_venda_direta() -> None:
    c = calcular_caixa_necessario(imovel(), preferencias(), custos())
    assert (c.entrada, c.itbi, c.registro, c.comissao, c.reserva_dividas, c.manutencao) == (
        Decimal("30000.00"),
        Decimal("4500.00"),
        Decimal("2250.00"),
        Decimal("0.00"),
        Decimal("18750.00"),
        Decimal("4800.00"),
    )
    assert c.total == Decimal("60300.00")


def test_leilao_sfi_sem_financiamento_paga_a_vista_e_comissao() -> None:
    i = imovel(
        cidade="CANOAS",
        preco=Decimal("100000"),
        avaliacao=Decimal("120000"),
        aceita_financiamento=False,
        modalidade=Modalidade.LEILAO_SFI,
    )
    c = calcular_caixa_necessario(i, preferencias(), custos())
    assert c.entrada == Decimal("100000.00")
    assert c.itbi == Decimal("2000.00")  # cidade sem alíquota própria: padrão 2%
    assert c.comissao == Decimal("5000.00")
    assert c.total == Decimal("125300.00")


def test_usuario_que_nao_financia_paga_a_vista() -> None:
    c = calcular_caixa_necessario(imovel(), preferencias(financiar=False), custos())
    assert c.entrada == Decimal("150000.00")


def test_modalidade_desconhecida_paga_comissao() -> None:
    i = imovel(modalidade=Modalidade.DESCONHECIDA)
    c = calcular_caixa_necessario(i, preferencias(), custos())
    assert c.comissao == Decimal("7500.00")


def test_parcelas_arredondadas_para_centavos() -> None:
    c = calcular_caixa_necessario(imovel(preco=Decimal("123456.78")), preferencias(), custos())
    assert c.entrada == Decimal("24691.36")
    assert c.itbi == Decimal("3703.70")


def test_itbi_por_cidade_ignora_caixa_acento_e_espacos() -> None:
    p = custos(itbi_por_municipio={SAO_LEOPOLDO: Decimal("2.5")})
    assert p.itbi_percentual("RS", "SAO LEOPOLDO") == Decimal("2.5")
    assert p.itbi_percentual("RS", "CANOAS") == Decimal("2")


def test_itbi_por_municipio_nao_confunde_a_mesma_cidade_em_dois_estados() -> None:
    p = custos(itbi_por_municipio={VILA_AURORA_SP: Decimal("2.5")})
    assert p.itbi_percentual("SP", "VILA AURORA") == Decimal("2.5")
    assert p.itbi_percentual("RS", "Vila Aurora") == Decimal("2")
