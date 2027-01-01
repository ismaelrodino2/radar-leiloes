from decimal import Decimal

from radar.core.caixa import caixa_minimo_da_faixa, calcular_caixa_necessario
from radar.core.diagnostico import Diagnostico, diagnosticar, explicar
from radar.core.funil import aplicar_etapa1
from radar.core.imovel import Imovel
from radar.core.preferencias import Preferencias
from radar.core.regras import ConfiguracaoRegras, Perfil, Regra, aplicar_perfil
from tests.fabricas import custos, imovel, preferencias, regras


def _diagnosticar(
    imoveis: list[Imovel],
    pref: Preferencias | None = None,
    regras_: ConfiguracaoRegras | None = None,
) -> Diagnostico:
    p, r = pref or preferencias(), regras_ or regras()
    return diagnosticar(aplicar_etapa1(imoveis, p, custos(), r), p, custos(), r)


def test_custo_da_compra_e_reservas_somam_o_total() -> None:
    c = calcular_caixa_necessario(imovel(), preferencias(), custos())
    assert c.custo_da_compra == Decimal("36750.00")
    assert c.reservas == Decimal("23550.00")
    assert c.custo_da_compra + c.reservas == c.total


def test_caixa_minimo_usa_o_menor_itbi_e_nao_conta_dividas() -> None:
    # 100.000: entrada 20.000 + ITBI 2% + registro 1,5% + 12 x 400 de manutenção
    assert caixa_minimo_da_faixa(preferencias(), custos()) == Decimal("28300.00")


def test_caixa_minimo_de_quem_nao_financia_e_o_preco_inteiro() -> None:
    minimo = caixa_minimo_da_faixa(preferencias(financiar=False), custos())
    assert minimo == Decimal("108300.00")


def test_caixa_minimo_nunca_passa_do_caixa_de_um_imovel_da_faixa() -> None:
    # Avaliação muito menor que o preço acontece no Leilão SFI.
    i = imovel(cidade="CANOAS", preco=Decimal("100000"), avaliacao=Decimal("1000"))
    total = calcular_caixa_necessario(i, preferencias(), custos()).total
    assert caixa_minimo_da_faixa(preferencias(), custos()) <= total


def test_conta_cada_passo_em_sequencia() -> None:
    d = _diagnosticar(
        [
            imovel(uf="SP"),
            imovel(cidade="CANOAS"),
            imovel(preco=Decimal("300000")),
            imovel(aceita_financiamento=False),
            imovel(preco=Decimal("200000"), avaliacao=Decimal("250000")),  # só a compra cabe
            imovel(desconto=Decimal("5")),  # cabe no caixa e cai pelo desconto
        ]
    )
    assert (d.na_lista, d.no_local, d.na_faixa, d.sem_trava_de_financiamento) == (6, 4, 3, 2)
    assert (d.compra_cabe, d.tudo_cabe) == (2, 1)
    assert d.menor_caixa == Decimal("60300.00")


def test_regra_do_financiamento_desligada_nao_tira_ninguem() -> None:
    ligadas = regras().ligadas - {Regra.NAO_ACEITA_FINANCIAMENTO}
    d = _diagnosticar([imovel(aceita_financiamento=False)], regras_=regras(ligadas=ligadas))
    assert d.sem_trava_de_financiamento == 1


def test_folga_do_perfil_entra_no_limite() -> None:
    pref = preferencias(caixa_disponivel=Decimal("56000"))  # 56.000 x 1,10 = 61.600
    assert _diagnosticar([imovel()], pref).tudo_cabe == 0
    assert _diagnosticar([imovel()], pref, aplicar_perfil(Perfil.AGRESSIVO)).tudo_cabe == 1


def test_aviso_de_impossivel_so_abaixo_do_minimo() -> None:
    no_limite = _diagnosticar([], preferencias(caixa_disponivel=Decimal("28300")))
    abaixo = _diagnosticar([], preferencias(caixa_disponivel=Decimal("28299.99")))
    assert not no_limite.impossivel
    assert abaixo.impossivel
    primeira = explicar(abaixo)[0]
    assert "R$ 28.300,00" in primeira and "R$ 28.299,99" in primeira
    assert "R$ 100.000,00" in primeira


def test_explicacao_para_no_primeiro_zero() -> None:
    frases = explicar(_diagnosticar([imovel(aceita_financiamento=False)]))
    assert frases == (
        "1 na lista → 1 nos estados e cidades escolhidos → 1 na faixa de preço → "
        "0 que passam na regra do financiamento.",
    )


def test_explicacao_diz_quanto_falta_para_o_mais_barato() -> None:
    pref = preferencias(caixa_disponivel=Decimal("50300"))
    frases = explicar(_diagnosticar([imovel()], pref))
    assert frases[0].endswith(
        "1 em que o caixa cobre a compra → 0 em que cobre também as reservas."
    )
    assert "R$ 60.300,00" in frases[1] and "faltam R$ 10.000,00" in frases[1]


def test_explicacao_quando_outra_regra_tira_o_resto() -> None:
    frases = explicar(_diagnosticar([imovel(desconto=Decimal("5"))]))
    assert "outras regras" in frases[-1]


def test_lista_vazia() -> None:
    assert explicar(_diagnosticar([])) == ("0 na lista.",)
