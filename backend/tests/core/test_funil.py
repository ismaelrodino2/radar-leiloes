from decimal import Decimal
from typing import Any

from radar.core.funil import MotivoReprovacao, ResultadoEtapa1, aplicar_etapa1
from radar.core.imovel import Imovel
from tests.fabricas import custos, imovel, preferencias


def _um(i: Imovel, **prefs: Any) -> ResultadoEtapa1:
    return aplicar_etapa1([i], preferencias(**prefs), custos())[0]


def test_imovel_padrao_passa_com_sobra() -> None:
    r = _um(imovel())
    assert r.passou and r.motivos == ()
    assert r.sobra == Decimal("700.00")


def test_cidade_fora_da_lista() -> None:
    assert _um(imovel(cidade="CANOAS")).motivos == (MotivoReprovacao.CIDADE,)


def test_cidade_casa_sem_caixa_acento_ou_espacos() -> None:
    assert _um(imovel(), cidades=frozenset({" porto alegre "})).passou
    assert _um(imovel(cidade="SÃO LEOPOLDO"), cidades=frozenset({"Sao Leopoldo"})).passou


def test_lista_de_cidades_vazia_aceita_todas() -> None:
    assert _um(imovel(cidade="CANOAS"), cidades=frozenset()).passou


def test_limites_de_preco_incluidos() -> None:
    assert _um(imovel(), preco_minimo=Decimal("150000"), preco_maximo=Decimal("150000")).passou
    assert _um(imovel(), preco_maximo=Decimal("149999.99")).motivos == (MotivoReprovacao.PRECO,)


def test_desconto_abaixo_do_minimo() -> None:
    assert _um(imovel(desconto=Decimal("9.99"))).motivos == (MotivoReprovacao.DESCONTO,)


def test_caixa_igual_ao_disponivel_passa_e_um_centavo_a_menos_reprova() -> None:
    assert _um(imovel(), caixa_disponivel=Decimal("60300.00")).passou
    assert _um(imovel(), caixa_disponivel=Decimal("60299.99")).motivos == (MotivoReprovacao.CAIXA,)


def test_junta_todos_os_motivos() -> None:
    r = _um(imovel(cidade="CANOAS", desconto=Decimal("0")), caixa_disponivel=Decimal("1000"))
    assert set(r.motivos) == {
        MotivoReprovacao.CIDADE,
        MotivoReprovacao.DESCONTO,
        MotivoReprovacao.CAIXA,
    }


def test_mantem_a_ordem_de_entrada() -> None:
    a, b = imovel(numero="1"), imovel(numero="2")
    resultados = aplicar_etapa1([b, a], preferencias(), custos())
    assert [r.imovel.numero for r in resultados] == ["2", "1"]
