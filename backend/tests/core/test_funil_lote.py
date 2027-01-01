"""O funil com os dados que a página do lote traz (Mega)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from radar.core.achados import Achado, Fonte, Informativo, ResultadoRegra
from radar.core.funil import ResultadoEtapa1, aplicar_etapa1
from radar.core.lote import lote_encerrado
from radar.core.regras import Perfil, Regra, aplicar_perfil
from tests.fabricas import custos, lote_mega, preferencias, regras


def _avaliar(campos_lote: dict[str, Any] | None = None, **campos: Any) -> ResultadoEtapa1:
    lote = lote_mega(campos_lote, **campos)
    [resultado] = aplicar_etapa1([lote], preferencias(), custos(), regras())
    return resultado


def _achado(resultado: ResultadoEtapa1, regra: Regra) -> Achado | None:
    return next((a for a in resultado.achados if a.regra is regra), None)


def test_desocupado_que_financia_passa() -> None:
    resultado = _avaliar()
    assert resultado.passou, resultado.motivos
    ocupacao = _achado(resultado, Regra.OCUPADO)
    assert ocupacao == Achado(Regra.OCUPADO, ResultadoRegra.PASSOU, Fonte.PAGINA_LOTE)


def test_ocupado_sai_na_etapa_1_so_com_a_regra_ligada() -> None:
    assert _avaliar({"ocupado": True}).motivos == (Regra.OCUPADO,)
    lote = lote_mega({"ocupado": True})
    [agressivo] = aplicar_etapa1([lote], preferencias(), custos(), aplicar_perfil(Perfil.AGRESSIVO))
    assert agressivo.passou and Informativo.CREDITO_EM_RISCO in agressivo.informativos


def test_ocupacao_que_a_pagina_nao_diz_e_nao_verificada() -> None:
    resultado = _avaliar({"ocupado": None})
    achado = _achado(resultado, Regra.OCUPADO)
    assert resultado.passou and achado is not None
    assert achado.resultado is ResultadoRegra.NAO_VERIFICADO and achado.nota


def test_reserva_de_dividas_zera_so_quando_o_vendedor_quita() -> None:
    assert _avaliar().caixa.reserva_dividas == 0
    assert _avaliar({"vendedor_quita_dividas": False}).caixa.reserva_dividas == Decimal("15500.00")


@pytest.mark.parametrize(
    ("quita", "esperado"), [(True, ResultadoRegra.PASSOU), (False, ResultadoRegra.NAO_VERIFICADO)]
)
def test_condominio_e_tributos(quita: bool, esperado: ResultadoRegra) -> None:
    achado = _achado(_avaliar({"vendedor_quita_dividas": quita}), Regra.CONDOMINIO_TRIBUTOS)
    assert achado is not None and achado.resultado is esperado


def test_caixa_usa_o_valor_alvo_com_comissao() -> None:
    caixa = _avaliar().caixa
    assert caixa.entrada == Decimal("29450.00")  # 20% de 147.250, não do lance de 117.800
    assert caixa.comissao == Decimal("7362.50")


def test_financiado_abaixo_do_minimo_da_pagina_nao_financia() -> None:
    minimo = {"financiamento_minimo": Decimal("120000")}  # 80% de 147.250 = 117.800
    resultado = _avaliar(minimo)
    assert Regra.NAO_ACEITA_FINANCIAMENTO in resultado.motivos
    assert resultado.caixa.entrada == Decimal("147250.00")


def test_acao_judicial() -> None:
    assert Informativo.ACAO_JUDICIAL in _avaliar({"acao_judicial": True}).informativos
    do_comprador = _avaliar({"acao_judicial": True, "acao_por_conta_do_comprador": True})
    assert do_comprador.motivos == (Regra.GRAVAME,)
    assert _achado(_avaliar(), Regra.GRAVAME) is None  # página calada não prova nada


def test_avisos_do_preco() -> None:
    com_alvo = _avaliar({"venda_condicional": True}).informativos
    assert Informativo.VENDA_CONDICIONAL in com_alvo and Informativo.SEM_VALOR_ALVO not in com_alvo
    assert Informativo.SEM_VALOR_ALVO in _avaliar({"valor_alvo": None}).informativos


def test_tipo_area_e_vaga_vem_do_lote() -> None:
    assert Regra.TERRENO in _avaliar({"tipo": "Terreno"}).motivos
    pequeno = _avaliar({"area_privativa": Decimal("20"), "vagas": None}).informativos
    assert {Informativo.AREA_PEQUENA, Informativo.VAGA_NAO_INFORMADA} <= set(pequeno)
    assert Informativo.VAGA_NAO_INFORMADA not in _avaliar({"vagas": 1}).informativos


def test_rotulo_do_preco() -> None:
    assert lote_mega().rotulo_preco == "valor alvo"
    assert lote_mega({"valor_alvo": None}).rotulo_preco == "lance inicial"


def test_leilao_encerrado() -> None:
    agora = datetime(2027, 1, 12, 15, 0, tzinfo=UTC)
    lote = lote_mega({"leilao_em": agora}).lote
    assert not lote_encerrado(lote, agora)
    assert lote_encerrado(lote, agora + timedelta(minutes=1))
    assert not lote_encerrado(lote_mega({"leilao_em": None}).lote, agora)
    assert not lote_encerrado(None, agora)
