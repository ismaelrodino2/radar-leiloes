from datetime import UTC, datetime

import pytest

from radar.core.achados import Achado, Fonte, ResultadoRegra
from radar.core.estado import (
    EstadoImovel,
    StatusVisita,
    Verificacao,
    decidir_estado,
    estado_etapa1,
)
from radar.core.funil import aplicar_etapa1
from radar.core.regras import Regra
from tests.fabricas import custos, imovel, preferencias, regras

T1 = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)


def test_estados_da_etapa1() -> None:
    passou = aplicar_etapa1([imovel()], preferencias(), custos(), regras())[0]
    fora = aplicar_etapa1([imovel(cidade="CANOAS")], preferencias(), custos(), regras())[0]
    assert estado_etapa1(passou, saiu_da_lista=False) == EstadoImovel.CABE_NO_CAIXA
    assert estado_etapa1(fora, saiu_da_lista=False) == EstadoImovel.FORA_DO_FUNIL
    assert estado_etapa1(passou, saiu_da_lista=True) == EstadoImovel.SAIU_DA_LISTA
    assert estado_etapa1(fora, saiu_da_lista=True) == EstadoImovel.SAIU_DA_LISTA


_GRAVAME = Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.PAGINA)
_CONDOMINIO = Achado(Regra.CONDOMINIO_TRIBUTOS, ResultadoRegra.NAO_VERIFICADO, Fonte.PAGINA)


@pytest.mark.parametrize(
    ("achados", "esperado"),
    [
        ((), EstadoImovel.VERIFICADO),
        ((Achado(Regra.GRAVAME, ResultadoRegra.PASSOU, Fonte.PAGINA),), EstadoImovel.VERIFICADO),
        ((_GRAVAME,), EstadoImovel.RED_FLAG),
        ((_CONDOMINIO,), EstadoImovel.NAO_VERIFICADO),
        ((_GRAVAME, _CONDOMINIO), EstadoImovel.RED_FLAG),
        ((_CONDOMINIO, _GRAVAME), EstadoImovel.RED_FLAG),
    ],
)
def test_mais_grave_vence(achados: tuple[Achado, ...], esperado: EstadoImovel) -> None:
    passou = aplicar_etapa1([imovel()], preferencias(), custos(), regras())[0]
    v = Verificacao(T1, StatusVisita.OK, achados)
    assert decidir_estado(passou, False, v, regras()) == esperado


def test_regra_desligada_nao_tira() -> None:
    sem_regras = regras(ligadas=frozenset())
    passou = aplicar_etapa1([imovel()], preferencias(), custos(), sem_regras)[0]
    v = Verificacao(T1, StatusVisita.OK, (_GRAVAME,))
    assert decidir_estado(passou, False, v, sem_regras) == EstadoImovel.VERIFICADO


def test_so_conta_a_regra_ligada() -> None:
    so_condominio = regras(ligadas=frozenset({Regra.CONDOMINIO_TRIBUTOS}))
    passou = aplicar_etapa1([imovel()], preferencias(), custos(), so_condominio)[0]
    v = Verificacao(T1, StatusVisita.OK, (_GRAVAME, _CONDOMINIO))
    assert decidir_estado(passou, False, v, so_condominio) == EstadoImovel.NAO_VERIFICADO


@pytest.mark.parametrize("status", [StatusVisita.DESAFIO, StatusVisita.ERRO])
def test_visita_que_nao_leu_vira_nao_verificado(status: StatusVisita) -> None:
    passou = aplicar_etapa1([imovel()], preferencias(), custos(), regras())[0]
    v = Verificacao(T1, status, ())
    assert decidir_estado(passou, False, v, regras()) == EstadoImovel.NAO_VERIFICADO


def test_sem_verificacao_saiu_e_fora_do_funil() -> None:
    passou = aplicar_etapa1([imovel()], preferencias(), custos(), regras())[0]
    fora = aplicar_etapa1([imovel(cidade="CANOAS")], preferencias(), custos(), regras())[0]
    v = Verificacao(T1, StatusVisita.OK, (_GRAVAME,))
    assert decidir_estado(passou, False, None, regras()) == EstadoImovel.CABE_NO_CAIXA
    assert decidir_estado(passou, True, v, regras()) == EstadoImovel.SAIU_DA_LISTA
    assert decidir_estado(fora, False, v, regras()) == EstadoImovel.FORA_DO_FUNIL


def test_anotacao_ocupado_tira_mesmo_sem_visita() -> None:
    passou = aplicar_etapa1([imovel()], preferencias(), custos(), regras())[0]
    ocupado = Achado(Regra.OCUPADO, ResultadoRegra.ACHOU, Fonte.ANOTACAO)
    estado = decidir_estado(passou, False, None, regras(), achados_extra=[ocupado])
    assert estado == EstadoImovel.RED_FLAG


def test_anotacao_desocupado_nao_muda_o_estado_sem_visita() -> None:
    passou = aplicar_etapa1([imovel()], preferencias(), custos(), regras())[0]
    livre = Achado(Regra.OCUPADO, ResultadoRegra.PASSOU, Fonte.ANOTACAO)
    estado = decidir_estado(passou, False, None, regras(), achados_extra=[livre])
    assert estado == EstadoImovel.CABE_NO_CAIXA


def test_extra_de_regra_desligada_nao_conta() -> None:
    passou = aplicar_etapa1([imovel()], preferencias(), custos(), regras())[0]
    ocupado = Achado(Regra.OCUPADO, ResultadoRegra.ACHOU, Fonte.ANOTACAO)
    desligada = regras(ligadas=regras().ligadas - {Regra.OCUPADO})
    estado = decidir_estado(passou, False, None, desligada, achados_extra=[ocupado])
    assert estado == EstadoImovel.CABE_NO_CAIXA


@pytest.mark.parametrize("status", [StatusVisita.ERRO, StatusVisita.DESAFIO])
def test_anotacao_ocupado_vale_mesmo_com_visita_que_nao_leu(status: StatusVisita) -> None:
    passou = aplicar_etapa1([imovel()], preferencias(), custos(), regras())[0]
    ocupado = Achado(Regra.OCUPADO, ResultadoRegra.ACHOU, Fonte.ANOTACAO)
    visita = Verificacao(T1, status, ())
    estado = decidir_estado(passou, False, visita, regras(), achados_extra=[ocupado])
    assert estado == EstadoImovel.RED_FLAG
