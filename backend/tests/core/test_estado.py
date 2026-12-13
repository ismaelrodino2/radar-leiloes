from radar.core.estado import EstadoImovel, estado_etapa1
from radar.core.funil import aplicar_etapa1
from tests.fabricas import custos, imovel, preferencias, regras


def test_estados_da_etapa1() -> None:
    passou = aplicar_etapa1([imovel()], preferencias(), custos(), regras())[0]
    fora = aplicar_etapa1([imovel(cidade="CANOAS")], preferencias(), custos(), regras())[0]
    assert estado_etapa1(passou, saiu_da_lista=False) == EstadoImovel.CABE_NO_CAIXA
    assert estado_etapa1(fora, saiu_da_lista=False) == EstadoImovel.FORA_DO_FUNIL
    assert estado_etapa1(passou, saiu_da_lista=True) == EstadoImovel.SAIU_DA_LISTA
    assert estado_etapa1(fora, saiu_da_lista=True) == EstadoImovel.SAIU_DA_LISTA
