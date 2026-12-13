from dataclasses import replace
from decimal import Decimal

from radar.core.historico import comparar_listas
from tests.fabricas import imovel


def test_novo_alterado_e_saiu() -> None:
    a, b, c, d = (imovel(numero=n) for n in ("1", "2", "3", "4"))
    b2 = replace(b, preco=Decimal("140000.00"))
    dif = comparar_listas({"1": a, "2": b, "3": c}, set(), [a, b2, d])
    assert (dif.novos, dif.alterados, dif.sairam, dif.voltaram) == ((d,), (b2,), ("3",), ())
    assert dif.entraram == 1
    assert dif.duplicados == 0


def test_quem_estava_fora_da_lista_volta() -> None:
    a = imovel(numero="1")
    dif = comparar_listas({}, {"1"}, [a])
    assert dif.voltaram == (a,)
    assert dif.novos == ()
    assert dif.alterados == ()


def test_numero_repetido_fica_a_primeira_linha() -> None:
    a = imovel(numero="1")
    a2 = replace(a, preco=Decimal("1.00"))
    dif = comparar_listas({}, set(), [a, a2])
    assert dif.novos == (a,)
    assert dif.duplicados == 1


def test_casas_decimais_diferentes_nao_sao_alteracao() -> None:
    a = imovel(numero="1", desconto=Decimal("20.00"))
    dif = comparar_listas({"1": a}, set(), [replace(a, desconto=Decimal("20.0"))])
    assert dif.alterados == ()


def test_sairam_em_ordem_crescente() -> None:
    a, b, c = (imovel(numero=n) for n in ("3", "1", "2"))
    dif = comparar_listas({"3": a, "1": b, "2": c}, set(), [])
    assert dif.sairam == ("1", "2", "3")
