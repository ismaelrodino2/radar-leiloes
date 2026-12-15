from decimal import Decimal
from typing import Any

import pytest

from radar.core import localizacao
from radar.core.localizacao import (
    ATRIBUICAO_MAPAS,
    AVISO_NOTA_PROVISORIA,
    PONTOS_PADRAO,
    ROTULO_FAIXA,
    ROTULO_SINAL,
    TEXTO_ENDERECOS_IPEA,
    AvaliacaoLocalizacao,
    Faixa,
    Medicao,
    Opiniao,
    ParametrosLocalizacao,
    Parcela,
    Ponto,
    PrecisaoEndereco,
    SinaisCidade,
    SinaisLocalizacao,
    Sinal,
    avaliar_localizacao,
    aviso_calibracao,
    conferir_calibracao,
    texto_precisao,
)

CIDADE_PARADA = SinaisCidade(Decimal("0"), Decimal("5"), Decimal("1"))


def sinais(**muda: Any) -> SinaisLocalizacao:
    base: dict[str, Any] = {
        "comercio": 42,
        "renda_relativa": Decimal("0.7"),
        "distancia_vila_m": 80,
        "enchente": True,
        "urbano": True,
        "cidade": CIDADE_PARADA,
    }
    return SinaisLocalizacao(**(base | muda))


def avaliar(**muda: Any) -> AvaliacaoLocalizacao:
    return avaliar_localizacao(
        Medicao(PrecisaoEndereco.NUMERO, Ponto(-51.2, -30.0), sinais(**muda))
    )


def parcela(sinal: Sinal, **muda: Any) -> Parcela:
    return next(p for p in avaliar(**muda).parcelas if p.sinal is sinal)


def test_exemplo_da_spec_soma_menos_tres() -> None:
    a = avaliar()
    assert a.nota == -3
    assert a.fraca
    assert not a.parcial
    assert a.precisao is PrecisaoEndereco.NUMERO
    assert [(p.sinal, p.pontos) for p in a.parcelas] == [
        (Sinal.COMERCIO, 1),
        (Sinal.RENDA, -1),
        (Sinal.VILA, -2),
        (Sinal.ENCHENTE, -1),
        (Sinal.SETOR, 0),
        (Sinal.CIDADE, 0),
    ]
    assert [p.texto for p in a.parcelas] == [
        "42 comércios a até 1 km (OpenStreetMap)",
        "Renda do setor: 0,7 da mediana da cidade (IBGE 2022)",
        "Vila a 80 m (IBGE 2022)",
        "Alagou em maio de 2024 (IPH/UFRGS)",
        "Setor urbano (IBGE 2022)",
        "Cidade sem sinal de procura (IBGE)",
    ]


def test_renda_sem_dado_deixa_nota_parcial_e_nao_soma() -> None:
    a = avaliar_localizacao(Medicao(PrecisaoEndereco.RUA, Ponto(0, 0), sinais(renda_relativa=None)))
    assert a.parcial
    assert a.nota == -2
    # A renda que falta pode tirar até 2 pontos (a pior faixa dela).
    assert a.pior_nota == -4


def test_nota_completa_tem_pior_nota_igual() -> None:
    assert avaliar().pior_nota == avaliar().nota


def test_pior_nota_usa_os_pontos_do_usuario_e_nunca_soma() -> None:
    parametros = ParametrosLocalizacao(pontos={**PONTOS_PADRAO, Faixa.RENDA_MUITO_BAIXA: 0})
    medicao = Medicao(PrecisaoEndereco.NUMERO, Ponto(0, 0), sinais(renda_relativa=None))
    a = avaliar_localizacao(medicao, parametros)
    # Renda: a pior faixa agora é a "baixa" (−1).
    assert a.nota is not None
    assert a.pior_nota == a.nota - 1
    # Cidade que falta nunca tira ponto: a pior nota não sobe nem desce por ela.
    sem_cidade = avaliar_localizacao(
        Medicao(PrecisaoEndereco.NUMERO, Ponto(0, 0), sinais(cidade=None))
    )
    assert sem_cidade.pior_nota == sem_cidade.nota
    assert a.parcelas[1] == Parcela(
        Sinal.RENDA, None, 0, "Renda do setor: não verificado (sem dado publicado)"
    )


def test_sem_mapa_de_enchente_vale_zero_e_aparece_escrito() -> None:
    a = avaliar(enchente=None)
    assert a.parcelas[3].faixa is Faixa.ENCHENTE_SEM_MAPA
    assert a.parcelas[3].pontos == 0
    assert a.parcelas[3].texto == "Sem mapa de enchente para esta cidade"
    assert not a.parcial


def test_fora_da_enchente() -> None:
    p = parcela(Sinal.ENCHENTE, enchente=False)
    assert (p.faixa, p.pontos, p.texto) == (
        Faixa.ENCHENTE_FORA,
        0,
        "Não alagou em maio de 2024 (IPH/UFRGS)",
    )


def test_endereco_nao_achado_nao_tem_nota() -> None:
    a = avaliar_localizacao(Medicao(PrecisaoEndereco.NAO_ACHADO, None, None))
    assert a.nota is None
    assert a.parcelas == ()
    assert not a.fraca
    assert not a.parcial


@pytest.mark.parametrize(
    ("comercio", "faixa", "pontos"),
    [
        (100, Faixa.COMERCIO_MUITO, 2),
        (99, Faixa.COMERCIO_BOM, 1),
        (30, Faixa.COMERCIO_BOM, 1),
        (29, Faixa.COMERCIO_ALGUM, 0),
        (10, Faixa.COMERCIO_ALGUM, 0),
        (9, Faixa.COMERCIO_POUCO, -1),
        (1, Faixa.COMERCIO_POUCO, -1),
        (0, Faixa.COMERCIO_NADA, -1),
    ],
)
def test_faixas_do_comercio(comercio: int, faixa: Faixa, pontos: int) -> None:
    p = parcela(Sinal.COMERCIO, comercio=comercio)
    assert (p.faixa, p.pontos) == (faixa, pontos)


def test_nada_de_comercio_diz_que_e_o_osm() -> None:
    assert parcela(Sinal.COMERCIO, comercio=0).texto == "Nada no OSM a até 1 km (OpenStreetMap)"


def test_um_comercio_no_singular() -> None:
    assert parcela(Sinal.COMERCIO, comercio=1).texto == "1 comércio a até 1 km (OpenStreetMap)"


@pytest.mark.parametrize(
    ("renda", "faixa", "pontos"),
    [
        ("1.5", Faixa.RENDA_MUITO_ALTA, 2),
        ("1.499", Faixa.RENDA_ALTA, 1),
        ("1.1", Faixa.RENDA_ALTA, 1),
        ("1.099", Faixa.RENDA_MEDIA, 0),
        ("0.8", Faixa.RENDA_MEDIA, 0),
        ("0.799", Faixa.RENDA_BAIXA, -1),
        ("0.5", Faixa.RENDA_BAIXA, -1),
        ("0.499", Faixa.RENDA_MUITO_BAIXA, -2),
    ],
)
def test_faixas_da_renda(renda: str, faixa: Faixa, pontos: int) -> None:
    p = parcela(Sinal.RENDA, renda_relativa=Decimal(renda))
    assert (p.faixa, p.pontos) == (faixa, pontos)


@pytest.mark.parametrize(
    ("distancia", "faixa", "pontos", "texto"),
    [
        (0, Faixa.VILA_DENTRO, -3, "Dentro de favela ou comunidade urbana (IBGE 2022)"),
        (100, Faixa.VILA_ATE_100, -2, "Vila a 100 m (IBGE 2022)"),
        (101, Faixa.VILA_ATE_300, -1, "Vila a 101 m (IBGE 2022)"),
        (300, Faixa.VILA_ATE_300, -1, "Vila a 300 m (IBGE 2022)"),
        (301, Faixa.VILA_LONGE, 0, "Vila mais próxima a 301 m (IBGE 2022)"),
        (1250, Faixa.VILA_LONGE, 0, "Vila mais próxima a 1.250 m (IBGE 2022)"),
    ],
)
def test_faixas_da_vila(distancia: int, faixa: Faixa, pontos: int, texto: str) -> None:
    p = parcela(Sinal.VILA, distancia_vila_m=distancia)
    assert (p.faixa, p.pontos, p.texto) == (faixa, pontos, texto)


def test_setor_rural_tira_dois() -> None:
    p = parcela(Sinal.SETOR, urbano=False)
    assert (p.faixa, p.pontos, p.texto) == (Faixa.SETOR_RURAL, -2, "Setor rural (IBGE 2022)")


def test_cidade_com_dois_criterios_soma_dois() -> None:
    cidade = SinaisCidade(Decimal("0.6"), Decimal("25"), Decimal("1"))
    p = parcela(Sinal.CIDADE, cidade=cidade)
    assert (p.faixa, p.pontos) == (Faixa.CIDADE_DOIS_OU_MAIS, 2)
    assert p.texto == (
        "Cidade procurada: população cresceu acima do RS, muita casa de veraneio (IBGE)"
    )


def test_cidade_com_um_criterio_soma_um() -> None:
    cidade = SinaisCidade(Decimal("0.5"), None, Decimal("1.19"))
    p = parcela(Sinal.CIDADE, cidade=cidade)
    assert (p.faixa, p.pontos) == (Faixa.CIDADE_UM, 1)
    assert p.texto == "Cidade procurada: população cresceu acima do RS (IBGE)"


def test_cidade_de_renda_alta() -> None:
    cidade = SinaisCidade(Decimal("-1"), Decimal("19.9"), Decimal("1.2"))
    p = parcela(Sinal.CIDADE, cidade=cidade)
    assert (p.faixa, p.texto) == (Faixa.CIDADE_UM, "Cidade procurada: renda alta (IBGE)")


def test_cidade_sem_nenhum_dado_e_nao_verificado() -> None:
    a = avaliar(cidade=SinaisCidade(None, None, None))
    assert a.parcelas[5] == Parcela(
        Sinal.CIDADE, None, 0, "Cidade procurada: não verificado (dado não carregado)"
    )
    assert a.parcial


def test_cidade_procurada_nunca_tira_ponto() -> None:
    cidades = [f for f in Faixa if f.name.startswith("CIDADE_")]
    assert all(PONTOS_PADRAO[f] >= 0 for f in cidades)


def test_cada_sinal_sem_dado_e_nao_verificado() -> None:
    a = avaliar(comercio=None, distancia_vila_m=None, urbano=None, cidade=None)
    assert a.parcial
    nao_verificados = {p.sinal for p in a.parcelas if p.faixa is None}
    assert nao_verificados == {Sinal.COMERCIO, Sinal.VILA, Sinal.SETOR, Sinal.CIDADE}
    assert all(p.pontos == 0 for p in a.parcelas if p.faixa is None)


def test_pontos_do_usuario_mudam_a_nota() -> None:
    parametros = ParametrosLocalizacao(pontos={**PONTOS_PADRAO, Faixa.ENCHENTE_DENTRO: 0})
    a = avaliar_localizacao(Medicao(PrecisaoEndereco.NUMERO, Ponto(0, 0), sinais()), parametros)
    assert a.nota == -2


def test_limite_do_usuario_muda_o_que_e_fraco() -> None:
    a = avaliar_localizacao(
        Medicao(PrecisaoEndereco.NUMERO, Ponto(0, 0), sinais()), ParametrosLocalizacao(limite=-4)
    )
    assert not a.fraca


def _avaliacao(nota: int | None) -> AvaliacaoLocalizacao:
    precisao = PrecisaoEndereco.NAO_ACHADO if nota is None else PrecisaoEndereco.NUMERO
    return AvaliacaoLocalizacao(precisao, nota, (), False, nota is not None and nota <= -2)


def test_calibracao_ok() -> None:
    lugares = [
        ("Praça", Opiniao.BOM, _avaliacao(2)),
        ("Esquina", Opiniao.MEDIO, _avaliacao(-3)),
        ("Beco", Opiniao.RUIM, _avaliacao(-1)),
    ]
    assert conferir_calibracao(lugares) == []


def test_calibracao_com_problemas() -> None:
    lugares = [
        ("Prefeitura", Opiniao.BOM, _avaliacao(None)),
        ("Praça", Opiniao.BOM, _avaliacao(-2)),
        ("Parque", Opiniao.BOM, _avaliacao(0)),
        ("Beco", Opiniao.RUIM, _avaliacao(0)),
    ]
    assert conferir_calibracao(lugares) == [
        "Prefeitura: endereço não achado no mapa",
        "Praça (bom) ficou fraca: nota -2",
        "Praça (bom, nota -2) não ficou acima de Beco (ruim, nota 0)",
        "Parque (bom, nota 0) não ficou acima de Beco (ruim, nota 0)",
    ]


def test_aviso_de_nota_provisoria_so_com_nota() -> None:
    assert AVISO_NOTA_PROVISORIA == "Nota provisória, ainda não calibrada."
    assert aviso_calibracao(avaliar()) == AVISO_NOTA_PROVISORIA
    assert aviso_calibracao(None) is None
    nao_achado = avaliar_localizacao(Medicao(PrecisaoEndereco.NAO_ACHADO, None, None))
    assert aviso_calibracao(nao_achado) is None


def test_nota_calibrada_tira_o_aviso(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(localizacao, "NOTA_CALIBRADA", True)
    assert aviso_calibracao(avaliar()) is None


def test_toda_faixa_tem_rotulo_e_todo_sinal_tambem() -> None:
    assert set(ROTULO_FAIXA) == set(Faixa)
    assert set(ROTULO_SINAL) == set(Sinal)
    assert ROTULO_SINAL[Sinal.COMERCIO] == "Comércio a pé"


def test_rotulos_seguem_os_cortes() -> None:
    assert ROTULO_FAIXA[Faixa.COMERCIO_MUITO] == "100 ou mais comércios a até 1 km"
    assert ROTULO_FAIXA[Faixa.COMERCIO_BOM] == "30 a 99 comércios"
    assert ROTULO_FAIXA[Faixa.COMERCIO_POUCO] == "1 a 9 comércios"
    assert ROTULO_FAIXA[Faixa.VILA_ATE_100] == "vila a até 100 m"
    assert ROTULO_FAIXA[Faixa.VILA_ATE_300] == "vila a até 300 m"
    assert ROTULO_FAIXA[Faixa.RENDA_MUITO_ALTA] == "1,5 ou mais da mediana da cidade"
    assert ROTULO_FAIXA[Faixa.RENDA_MEDIA] == "0,8 a 1,1 da mediana"
    assert ROTULO_FAIXA[Faixa.RENDA_MUITO_BAIXA] == "menos de 0,5 da mediana"


def test_endereco_da_copia_do_ipea_avisa_a_precisao_reduzida() -> None:
    medicao = Medicao(PrecisaoEndereco.NUMERO, Ponto(-51.2, -30.0), sinais(), True)
    a = avaliar_localizacao(medicao)
    assert a.enderecos_reserva
    assert texto_precisao(a) == f"Endereço achado pelo número. {TEXTO_ENDERECOS_IPEA}"
    assert TEXTO_ENDERECOS_IPEA == (
        "Endereços da cópia do IPEA (precisão reduzida): o ponto pode ser o da quadra, "
        "não o do número."
    )


def test_endereco_do_ibge_nao_leva_aviso_de_copia() -> None:
    a = avaliar()
    assert not a.enderecos_reserva
    assert texto_precisao(a) == "Endereço achado pelo número."


def test_nao_achado_na_copia_nao_fala_de_precisao_reduzida() -> None:
    a = avaliar_localizacao(Medicao(PrecisaoEndereco.NAO_ACHADO, None, None, True))
    assert texto_precisao(a) == "Não verificado: endereço não achado no mapa."


def test_atribuicao_cita_o_ipea() -> None:
    assert "IPEA" in ATRIBUICAO_MAPAS
    assert "geobr" in ATRIBUICAO_MAPAS


def test_avaliacao_guarda_o_ponto_da_medicao() -> None:
    assert avaliar().ponto == Ponto(-51.2, -30.0)


def test_endereco_nao_achado_nao_tem_ponto() -> None:
    a = avaliar_localizacao(Medicao(PrecisaoEndereco.NAO_ACHADO, None, None))
    assert a.ponto is None
