from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from radar.core.achados import Achado, Fonte, ResultadoRegra
from radar.core.localizacao import (
    AvaliacaoLocalizacao,
    Medicao,
    Ponto,
    PrecisaoEndereco,
    SinaisCidade,
    SinaisLocalizacao,
    avaliar_localizacao,
)
from radar.core.regras import Regra
from radar.core.regras_localizacao import (
    TEXTO_NAO_MEDIDO,
    LugarEvitado,
    achado_localizacao,
    achado_lugar_evitado,
    link_google_maps,
    lugar_evitado_do_imovel,
)
from tests.fabricas import imovel

QUANDO = datetime(2026, 12, 13, 15, 0, tzinfo=UTC)
NUMERO = PrecisaoEndereco.NUMERO
RUA = PrecisaoEndereco.RUA


def _avaliacao(nota: int, precisao: PrecisaoEndereco, parcial: bool) -> AvaliacaoLocalizacao:
    return AvaliacaoLocalizacao(precisao, nota, (), parcial, nota <= -2)


def test_cidade_com_apostrofo_e_reconhecida() -> None:
    lugares = [LugarEvitado(1, "RS", "Sant'Ana do Exemplo", None, QUANDO)]
    a = achado_lugar_evitado(imovel(cidade="SANTANA DO EXEMPLO", bairro="CENTRO"), lugares)
    assert a == Achado(
        Regra.LUGAR_EVITADO,
        ResultadoRegra.ACHOU,
        Fonte.ANOTACAO,
        "cidade inteira, marcada em 13/12/2026",
    )


def test_bairro_com_acento_e_reconhecido() -> None:
    lugares = [LugarEvitado(1, "RS", "Cidade Inventada", "Vila São Tal", QUANDO)]
    a = achado_lugar_evitado(imovel(cidade="CIDADE INVENTADA", bairro="VILA SAO TAL"), lugares)
    assert a.resultado is ResultadoRegra.ACHOU
    assert a.nota == "bairro Vila São Tal, marcado em 13/12/2026"


def test_mesmo_bairro_em_outra_cidade_passa() -> None:
    lugares = [LugarEvitado(1, "RS", "Cidade A", "Centro", QUANDO)]
    a = achado_lugar_evitado(imovel(cidade="CIDADE B", bairro="CENTRO"), lugares)
    assert a == Achado(Regra.LUGAR_EVITADO, ResultadoRegra.PASSOU, Fonte.ANOTACAO)


def test_outro_bairro_da_mesma_cidade_passa() -> None:
    lugares = [LugarEvitado(1, "RS", "Cidade A", "Centro", QUANDO)]
    a = achado_lugar_evitado(imovel(cidade="CIDADE A", bairro="BAIRRO NOVO"), lugares)
    assert a.resultado is ResultadoRegra.PASSOU


def test_lista_vazia_passa() -> None:
    assert achado_lugar_evitado(imovel(), []).resultado is ResultadoRegra.PASSOU


def test_cidade_inteira_vence_o_bairro() -> None:
    bairro = LugarEvitado(1, "RS", "Cidade A", "Centro", QUANDO)
    cidade = LugarEvitado(2, "RS", "Cidade A", None, QUANDO)
    assert lugar_evitado_do_imovel(
        imovel(cidade="CIDADE A", bairro="CENTRO"), [bairro, cidade]
    ) == (cidade)


def test_sem_medicao_nao_verificado() -> None:
    assert achado_localizacao(None, -2) == Achado(
        Regra.LOCALIZACAO_FRACA,
        ResultadoRegra.NAO_VERIFICADO,
        Fonte.MAPAS,
        "localização ainda não medida",
    )


def test_endereco_nao_achado_nao_verificado() -> None:
    a = achado_localizacao(
        avaliar_localizacao(Medicao(PrecisaoEndereco.NAO_ACHADO, None, None)), -2
    )
    assert a.resultado is ResultadoRegra.NAO_VERIFICADO
    assert a.nota == "endereço não achado no mapa"


@pytest.mark.parametrize("precisao", [NUMERO, PrecisaoEndereco.NUMERO_VIZINHO])
def test_fraca_completa_e_precisa_acha(precisao: PrecisaoEndereco) -> None:
    a = achado_localizacao(_avaliacao(-3, precisao, parcial=False), -2)
    assert a == Achado(
        Regra.LOCALIZACAO_FRACA, ResultadoRegra.ACHOU, Fonte.MAPAS, "nota -3 (limite -2)"
    )


@pytest.mark.parametrize(("precisao", "parcial"), [(RUA, False), (NUMERO, True)])
def test_fraca_aproximada_nao_verificado(precisao: PrecisaoEndereco, parcial: bool) -> None:
    a = achado_localizacao(_avaliacao(-3, precisao, parcial), -2)
    assert a.resultado is ResultadoRegra.NAO_VERIFICADO
    assert a.nota == "localização fraca, medida aproximada: nota -3"


def test_fraca_com_endereco_da_copia_do_ipea_nao_verificado() -> None:
    avaliacao = replace(_avaliacao(-3, NUMERO, parcial=False), enderecos_reserva=True)
    a = achado_localizacao(avaliacao, -2)
    assert a.resultado is ResultadoRegra.NAO_VERIFICADO
    assert a.nota == "localização fraca, medida aproximada: nota -3"


def test_acima_do_limite_passa() -> None:
    a = achado_localizacao(_avaliacao(1, NUMERO, parcial=False), -2)
    assert a == Achado(Regra.LOCALIZACAO_FRACA, ResultadoRegra.PASSOU, Fonte.MAPAS, "nota 1")


def test_acima_do_limite_parcial_diz_parcial() -> None:
    a = achado_localizacao(_avaliacao(1, RUA, parcial=True), -2)
    assert a.resultado is ResultadoRegra.PASSOU and a.nota == "nota 1 (parcial)"


def test_parcial_que_pode_ficar_fraca_nao_passa() -> None:
    # Nota 0 com a renda faltando: a pior faixa da renda (−2) a levaria ao limite.
    avaliacao = replace(_avaliacao(0, NUMERO, parcial=True), pior_nota=-2)
    a = achado_localizacao(avaliacao, -2)
    assert a == Achado(
        Regra.LOCALIZACAO_FRACA,
        ResultadoRegra.NAO_VERIFICADO,
        Fonte.MAPAS,
        "nota 0, parcial: pode ficar fraca com o sinal que falta",
    )


def test_parcial_que_nunca_fica_fraca_passa() -> None:
    avaliacao = replace(_avaliacao(1, NUMERO, parcial=True), pior_nota=-1)
    a = achado_localizacao(avaliacao, -2)
    assert a.resultado is ResultadoRegra.PASSOU and a.nota == "nota 1 (parcial)"


def test_limite_vem_do_parametro() -> None:
    medicao = Medicao(
        NUMERO,
        Ponto(-51.2, -30.0),
        SinaisLocalizacao(
            comercio=42,
            renda_relativa=Decimal("0.7"),
            distancia_vila_m=80,
            enchente=True,
            urbano=True,
            cidade=SinaisCidade(Decimal(0), Decimal(5), Decimal(1)),
        ),
    )
    avaliacao = avaliar_localizacao(medicao)
    assert avaliacao.nota == -3
    assert achado_localizacao(avaliacao, -4).resultado is ResultadoRegra.PASSOU


def test_link_do_google_maps() -> None:
    i = imovel(endereco="RUA INVENTADA, N. 10", bairro="CENTRO", cidade="CIDADE X", uf="RS")
    assert link_google_maps(i) == (
        "https://www.google.com/maps/search/?api=1&query="
        "RUA%20INVENTADA%2C%20N.%2010%2C%20CENTRO%2C%20CIDADE%20X%2C%20RS"
    )


def test_texto_nao_medido() -> None:
    assert TEXTO_NAO_MEDIDO == "Localização ainda não medida."


def test_data_da_marcacao_no_horario_de_brasilia() -> None:
    # 01:00 UTC do dia 14 ainda é dia 13 em Brasília (a mesma data que a página mostra).
    noite = datetime(2026, 12, 14, 1, 0, tzinfo=UTC)
    lugares = [LugarEvitado(1, "RS", "Cidade Inventada", None, noite)]
    a = achado_lugar_evitado(imovel(cidade="CIDADE INVENTADA"), lugares)
    assert a.nota == "cidade inteira, marcada em 13/12/2026"


def test_evitado_so_na_mesma_uf() -> None:
    lugares = [LugarEvitado(1, "RS", "Vila Aurora", None, QUANDO)]
    assert lugar_evitado_do_imovel(imovel(uf="RS", cidade="VILA AURORA"), lugares) == lugares[0]
    assert lugar_evitado_do_imovel(imovel(uf="SP", cidade="VILA AURORA"), lugares) is None
