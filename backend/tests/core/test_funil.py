from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest

from radar.core.achados import Achado, Fonte, Informativo, ResultadoRegra
from radar.core.documentos import StatusDocumento
from radar.core.funil import (
    MotivoReprovacao,
    ResultadoEtapa1,
    alertas,
    aplicar_etapa1,
    perto_de_passar,
)
from radar.core.imovel import Imovel, Modalidade
from radar.core.localizacao import (
    PONTOS_PADRAO,
    Faixa,
    Medicao,
    ParametrosLocalizacao,
)
from radar.core.regras import Perfil, Regra, aplicar_perfil
from radar.core.regras_localizacao import DadosLocalizacao, LugarEvitado
from tests.fabricas import (
    CANOAS,
    MEDICAO_FRACA,
    PORTO_ALEGRE,
    SAO_LEOPOLDO,
    custos,
    imovel,
    preferencias,
    regras,
)
from tests.municipios_exemplo import MUNICIPIOS_EXEMPLO


def _um(i: Imovel, **prefs: Any) -> ResultadoEtapa1:
    return aplicar_etapa1([i], preferencias(**prefs), custos(), regras())[0]


def test_imovel_padrao_passa_com_sobra() -> None:
    r = _um(imovel())
    assert r.passou and r.motivos == ()
    assert r.sobra == Decimal("700.00")


def test_cidade_fora_da_lista() -> None:
    assert _um(imovel(cidade="CANOAS")).motivos == (MotivoReprovacao.CIDADE,)


def test_cidade_casa_sem_caixa_acento_ou_espacos() -> None:
    assert _um(imovel(), estados={"RS": frozenset({PORTO_ALEGRE})}).passou
    assert _um(imovel(cidade="SÃO LEOPOLDO"), estados={"RS": frozenset({SAO_LEOPOLDO})}).passou


def test_lista_de_cidades_vazia_aceita_todas() -> None:
    assert _um(imovel(cidade="CANOAS"), estados={"RS": frozenset()}).passou


def test_estado_fora_da_lista() -> None:
    r = _um(imovel(uf="MG", cidade="SAO TESTE"), estados={"RS": frozenset()})
    assert MotivoReprovacao.ESTADO in r.motivos
    assert MotivoReprovacao.CIDADE not in r.motivos


def test_estado_sem_cidades_aceita_todas() -> None:
    r = _um(imovel(uf="SP", cidade="QUALQUER"), estados={"SP": frozenset()})
    assert r.passou


def test_mesmo_nome_outro_estado() -> None:
    vila_rs = MUNICIPIOS_EXEMPLO.por_codigo("4399001")
    serra_sp = MUNICIPIOS_EXEMPLO.por_codigo("3599002")
    r = _um(
        imovel(uf="SP", cidade="VILA AURORA"),
        estados={"RS": frozenset({vila_rs}), "SP": frozenset({serra_sp})},
    )
    assert MotivoReprovacao.CIDADE in r.motivos
    assert MotivoReprovacao.ESTADO not in r.motivos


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
    resultados = aplicar_etapa1([b, a], preferencias(), custos(), regras())
    assert [r.imovel.numero for r in resultados] == ["2", "1"]


def test_regra_ligada_tira_desligada_vira_alerta() -> None:
    im = imovel(aceita_financiamento=False, preco=Decimal("50000"), avaliacao=Decimal("60000"))
    ligada = aplicar_etapa1([im], preferencias(), custos(), regras())[0]
    desligada = aplicar_etapa1([im], preferencias(), custos(), regras(ligadas=frozenset()))[0]
    assert Regra.NAO_ACEITA_FINANCIAMENTO in ligada.motivos
    assert Regra.NAO_ACEITA_FINANCIAMENTO not in desligada.motivos
    achado = Achado(Regra.NAO_ACEITA_FINANCIAMENTO, ResultadoRegra.ACHOU, Fonte.CSV)
    assert achado in desligada.achados


@pytest.mark.parametrize(
    "descricao",
    [
        "Terreno, 360.00 de área total, 0.00 de área privativa.",
        "Gleba, 20000.00 de área total.",
        "  terreno , 300.00 de área total.",
    ],
)
def test_terreno_e_gleba_saem_pela_regra_terreno(descricao: str) -> None:
    im = imovel(descricao=descricao)
    ligada = aplicar_etapa1([im], preferencias(), custos(), regras())[0]
    desligada = aplicar_etapa1([im], preferencias(), custos(), regras(ligadas=frozenset()))[0]
    assert Regra.TERRENO in ligada.motivos
    assert Regra.TERRENO not in desligada.motivos
    assert Achado(Regra.TERRENO, ResultadoRegra.ACHOU, Fonte.CSV) in desligada.achados


@pytest.mark.parametrize(
    "descricao",
    [
        "Apartamento, 50.00 de área privativa.",
        "Casa, 120.00 de área total.",
        "Imóvel rural, 1 qto(s).",
    ],
)
def test_quem_nao_e_terreno_passa_na_regra_terreno(descricao: str) -> None:
    r = aplicar_etapa1([imovel(descricao=descricao)], preferencias(), custos(), regras())[0]
    assert Regra.TERRENO not in r.motivos
    assert Achado(Regra.TERRENO, ResultadoRegra.PASSOU, Fonte.CSV) in r.achados


def test_quem_nao_financia_nunca_acha_financiamento() -> None:
    im = imovel(aceita_financiamento=False)
    prefs = preferencias(financiar=False, caixa_disponivel=Decimal("300000"))
    r = aplicar_etapa1([im], prefs, custos(), regras())[0]
    assert r.passou


def test_folga_do_agressivo() -> None:
    prefs = preferencias(caixa_disponivel=Decimal("56000"))
    agressivo = aplicar_etapa1([imovel()], prefs, custos(), aplicar_perfil(Perfil.AGRESSIVO))[0]
    conservador = aplicar_etapa1([imovel()], prefs, custos(), regras())[0]
    assert agressivo.passou and agressivo.so_pela_folga
    assert agressivo.sobra == Decimal("-4300.00")
    assert conservador.motivos == (MotivoReprovacao.CAIXA,)
    assert not conservador.so_pela_folga


def test_acima_da_folga_reprova_no_agressivo() -> None:
    prefs = preferencias(caixa_disponivel=Decimal("50000"))
    r = aplicar_etapa1([imovel()], prefs, custos(), aplicar_perfil(Perfil.AGRESSIVO))[0]
    assert r.motivos == (MotivoReprovacao.CAIXA,) and not r.so_pela_folga


def test_informativos() -> None:
    im = imovel(
        modalidade=Modalidade.VENDA_ONLINE,
        descricao="Apartamento, 28.00 de área total, 25.00 de área privativa, 1 qto(s).",
    )
    r = aplicar_etapa1([im], preferencias(), custos(), regras())[0]
    assert r.informativos == (
        Informativo.DISPUTA,
        Informativo.AREA_PEQUENA,
        Informativo.VAGA_NAO_INFORMADA,
    )


def test_area_zerada_ou_desconhecida_nao_e_area_pequena() -> None:
    im = imovel(descricao="Casa, 0.00 de área privativa, 2 vaga(s) de garagem.")
    r = aplicar_etapa1([im], preferencias(), custos(), regras())[0]
    assert r.informativos == ()


def test_fracao_ideal_da_descricao_tira_do_funil() -> None:
    im = imovel(descricao="Apartamento, fração ideal de 50%, 1 vaga(s) de garagem.")
    r = aplicar_etapa1([im], preferencias(), custos(), regras())[0]
    assert Regra.FRACAO_IDEAL in r.motivos


def test_fracao_ideal_sem_mencao_nao_gera_achado() -> None:
    r = aplicar_etapa1([imovel()], preferencias(), custos(), regras())[0]
    assert all(a.regra is not Regra.FRACAO_IDEAL for a in r.achados)


def test_motivos_antigos_vem_antes_das_regras() -> None:
    im = imovel(cidade="CANOAS", aceita_financiamento=False)
    r = aplicar_etapa1([im], preferencias(), custos(), regras())[0]
    assert r.motivos == (
        MotivoReprovacao.CIDADE,
        MotivoReprovacao.CAIXA,
        Regra.NAO_ACEITA_FINANCIAMENTO,
    )


def test_so_pela_folga_fica_falso_em_quem_foi_reprovado_por_outro_motivo() -> None:
    prefs = preferencias(caixa_disponivel=Decimal("56000"), estados={"RS": frozenset({CANOAS})})
    r = aplicar_etapa1([imovel()], prefs, custos(), aplicar_perfil(Perfil.AGRESSIVO))[0]
    assert r.motivos == (MotivoReprovacao.CIDADE,)
    assert not r.so_pela_folga


def test_alertas_sao_achados_de_regras_desligadas() -> None:
    r = _um(imovel(aceita_financiamento=False))
    assert r.passou is False  # conservador liga a regra: vira motivo, não alerta
    assert alertas(r, regras().ligadas) == ()
    desligada = regras().ligadas - {Regra.NAO_ACEITA_FINANCIAMENTO}
    assert alertas(r, desligada) == (Regra.NAO_ACEITA_FINANCIAMENTO,)


def test_alertas_incluem_os_achados_da_visita() -> None:
    """Spec 8.3: o achado da página numa regra desligada também aparece como alerta."""
    r = _um(imovel())
    pagina = (
        Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.PAGINA),
        Achado(Regra.CONDOMINIO_TRIBUTOS, ResultadoRegra.NAO_VERIFICADO, Fonte.PAGINA),
    )
    desligadas = regras().ligadas - {Regra.GRAVAME, Regra.CONDOMINIO_TRIBUTOS}
    assert alertas(r, desligadas, pagina) == (Regra.GRAVAME,)
    assert alertas(r, regras().ligadas, pagina) == ()  # ligada: vira estado, não alerta
    assert alertas(r, desligadas) == ()


def test_matricula_indisponivel_tira_do_funil_quando_ligada() -> None:
    r = aplicar_etapa1(
        [imovel()],
        preferencias(),
        custos(),
        regras(),
        {"1000000000001": StatusDocumento.INDISPONIVEL},
    )[0]
    assert Regra.MATRICULA_INDISPONIVEL in r.motivos
    achado = Achado(Regra.MATRICULA_INDISPONIVEL, ResultadoRegra.ACHOU, Fonte.DOWNLOAD)
    assert achado in r.achados


def test_matricula_indisponivel_desligada_so_avisa() -> None:
    r = aplicar_etapa1(
        [imovel()],
        preferencias(),
        custos(),
        regras(ligadas=frozenset()),
        {"1000000000001": StatusDocumento.INDISPONIVEL},
    )[0]
    assert r.passou
    assert alertas(r, frozenset()) == (Regra.MATRICULA_INDISPONIVEL,)


def test_matricula_baixada_passa() -> None:
    r = aplicar_etapa1(
        [imovel()], preferencias(), custos(), regras(), {"1000000000001": StatusDocumento.BAIXADO}
    )[0]
    assert r.passou
    achado = Achado(Regra.MATRICULA_INDISPONIVEL, ResultadoRegra.PASSOU, Fonte.DOWNLOAD)
    assert achado in r.achados


def test_matricula_com_erro_ou_sem_registro_nao_gera_achado() -> None:
    com_erro = aplicar_etapa1(
        [imovel()], preferencias(), custos(), regras(), {"1000000000001": StatusDocumento.ERRO}
    )[0]
    sem = aplicar_etapa1([imovel()], preferencias(), custos(), regras(), {})[0]
    for r in (com_erro, sem):
        assert r.passou
        assert all(a.regra is not Regra.MATRICULA_INDISPONIVEL for a in r.achados)


# Localização (plano 12): as regras lugar_evitado e localizacao_fraca.
_QUANDO = datetime(2026, 12, 13, 15, 0, tzinfo=UTC)


def _dados(
    medicoes: dict[str, Medicao] | None = None,
    lugares: list[LugarEvitado] | None = None,
    parametros: ParametrosLocalizacao | None = None,
) -> DadosLocalizacao:
    return DadosLocalizacao(medicoes or {}, lugares or [], parametros or ParametrosLocalizacao())


def test_lugar_evitado_ligado_reprova() -> None:
    dados = _dados(lugares=[LugarEvitado(1, "RS", "Porto Alegre", None, _QUANDO)])
    [r] = aplicar_etapa1(
        [imovel()], preferencias(), custos(), aplicar_perfil(Perfil.AGRESSIVO), localizacao=dados
    )
    assert r.motivos == (Regra.LUGAR_EVITADO,)


def test_lugar_evitado_desligado_vira_alerta() -> None:
    dados = _dados(lugares=[LugarEvitado(1, "RS", "Porto Alegre", "Centro", _QUANDO)])
    regras_ = replace(aplicar_perfil(Perfil.AGRESSIVO), ligadas=frozenset())
    [r] = aplicar_etapa1([imovel()], preferencias(), custos(), regras_, localizacao=dados)
    assert r.passou and alertas(r, regras_.ligadas) == (Regra.LUGAR_EVITADO,)


def test_sem_medicao_e_regra_ligada_nao_reprova() -> None:
    regras_ = replace(aplicar_perfil(Perfil.CONSERVADOR), ligadas=frozenset(Regra))
    [r] = aplicar_etapa1([imovel()], preferencias(), custos(), regras_, localizacao=_dados())
    assert r.passou and r.localizacao is None
    [achado] = [a for a in r.achados if a.regra is Regra.LOCALIZACAO_FRACA]
    assert achado.resultado is ResultadoRegra.NAO_VERIFICADO


def test_nota_fraca_com_regra_desligada_vira_alerta() -> None:
    i = imovel()
    regras_ = aplicar_perfil(Perfil.CONSERVADOR)
    dados = _dados(medicoes={i.numero: MEDICAO_FRACA})
    [r] = aplicar_etapa1([i], preferencias(), custos(), regras_, localizacao=dados)
    assert r.passou
    assert r.localizacao is not None and r.localizacao.nota == -3
    assert alertas(r, regras_.ligadas) == (Regra.LOCALIZACAO_FRACA,)


def test_nota_fraca_com_regra_ligada_reprova() -> None:
    i = imovel()
    regras_ = replace(aplicar_perfil(Perfil.CONSERVADOR), ligadas=frozenset(Regra))
    dados = _dados(medicoes={i.numero: MEDICAO_FRACA})
    [r] = aplicar_etapa1([i], preferencias(), custos(), regras_, localizacao=dados)
    assert r.motivos == (Regra.LOCALIZACAO_FRACA,)


def test_pontos_trocados_mudam_a_nota() -> None:
    i = imovel()
    pontos = {**PONTOS_PADRAO, Faixa.ENCHENTE_DENTRO: 0}
    dados = _dados(medicoes={i.numero: MEDICAO_FRACA}, parametros=ParametrosLocalizacao(-2, pontos))
    [r] = aplicar_etapa1([i], preferencias(), custos(), regras(), localizacao=dados)
    assert r.localizacao is not None and r.localizacao.nota == -2


def test_sem_pacote_nao_ha_achado_de_localizacao() -> None:
    r = _um(imovel())
    assert {a.regra for a in r.achados}.isdisjoint({Regra.LUGAR_EVITADO, Regra.LOCALIZACAO_FRACA})
    assert r.localizacao is None


@pytest.mark.parametrize(
    ("motivos", "esperado"),
    [
        ((), True),
        ((MotivoReprovacao.CAIXA,), True),
        ((MotivoReprovacao.CAIXA, MotivoReprovacao.PRECO), False),
        ((Regra.NAO_ACEITA_FINANCIAMENTO, MotivoReprovacao.CAIXA), False),
        ((MotivoReprovacao.CAIXA, Regra.LUGAR_EVITADO, Regra.LOCALIZACAO_FRACA), True),
    ],
)
def test_perto_de_passar_ignora_as_regras_de_localizacao(
    motivos: tuple[Any, ...], esperado: bool
) -> None:
    r = replace(_um(imovel()), motivos=motivos)
    assert perto_de_passar(r) is esperado
