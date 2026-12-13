from dataclasses import replace
from datetime import date

import pytest

from radar.core.achados import Achado, Fonte, Informativo, ResultadoRegra
from radar.core.achados_ia import (
    achados_da_matricula,
    achados_do_edital,
    achados_ia_que_contam,
    data_certidao_conferida,
    data_confere,
    recortar_edital,
    trecho_confere,
)
from radar.core.analise import AnaliseEdital, AnaliseMatricula, Onus, TipoOnus
from radar.core.anotacoes import Ocupacao
from radar.core.regras import Regra
from tests.fabricas import avaliado
from tests.ia_exemplos import (
    EDITAL_DOIS_LOTES,
    EDITAL_OCUPADO,
    EDITAL_OCUPADO_LONGO,
    MATRICULA_COM_PENHORA,
    MATRICULA_FRACAO_IDEAL,
    MATRICULA_PENHORA_CANCELADA,
    MATRICULA_PENHORA_COM_CNPJ,
    TRECHO_FRACAO,
    TRECHO_IMOVEL_INTEIRO,
    TRECHO_PENHORA,
    TRECHO_PENHORA_ANONIMIZADO,
)

NUMERO = "1000000000001"


def _analise(
    *onus: Onus, fracao: bool | None = None, trecho_fracao: str | None = None
) -> AnaliseMatricula:
    return AnaliseMatricula(tuple(onus), fracao, None, "dublê", trecho_fracao)


def _fracao(analise: AnaliseMatricula, texto: str) -> list[Achado]:
    achados, _ = achados_da_matricula(analise, texto)
    return [a for a in achados if a.regra == Regra.FRACAO_IDEAL]


def test_penhora_ativa_com_trecho_e_red_flag() -> None:
    achados, _ = achados_da_matricula(
        _analise(Onus(TipoOnus.PENHORA, "R-4", False, TRECHO_PENHORA)), MATRICULA_COM_PENHORA
    )
    assert achados == (
        Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.MATRICULA_IA, "R-4: penhora"),
    )


CANCELAMENTO = "AV-5 CANCELAMENTO. Fica cancelada a penhora objeto do R-4"
NOTA_SEM_CANCELAMENTO = "cancelamento não encontrado no texto da matrícula"


def test_penhora_cancelada_com_trecho_do_cancelamento_passa() -> None:
    achados, _ = achados_da_matricula(
        _analise(Onus(TipoOnus.PENHORA, "R-4", True, TRECHO_PENHORA, CANCELAMENTO)),
        MATRICULA_PENHORA_CANCELADA,
    )
    assert achados[0].resultado == ResultadoRegra.PASSOU
    assert achados[0].nota == "confira no PDF"


def test_cancelamento_inventado_com_trecho_real_do_onus_nao_passa() -> None:
    # texto sem cancelamento; o modelo diz cancelado e cita o trecho real do ônus
    achados, _ = achados_da_matricula(
        _analise(Onus(TipoOnus.PENHORA, "R-4", True, TRECHO_PENHORA)), MATRICULA_COM_PENHORA
    )
    assert achados[0].resultado == ResultadoRegra.NAO_VERIFICADO
    assert achados[0].nota == NOTA_SEM_CANCELAMENTO
    achados, _ = achados_da_matricula(
        _analise(Onus(TipoOnus.PENHORA, "R-4", True, TRECHO_PENHORA, TRECHO_PENHORA)),
        MATRICULA_COM_PENHORA,
    )  # trecho existe, mas não fala em cancelamento
    assert achados[0].resultado == ResultadoRegra.NAO_VERIFICADO


def test_trecho_de_cancelamento_inexistente_nao_verificado() -> None:
    achados, _ = achados_da_matricula(
        _analise(
            Onus(TipoOnus.PENHORA, "R-4", True, TRECHO_PENHORA, "AV-8 CANCELAMENTO DA PENHORA")
        ),
        MATRICULA_COM_PENHORA,
    )
    assert achados[0].resultado == ResultadoRegra.NAO_VERIFICADO


def test_cancelado_e_nao_cancelado_mistos() -> None:
    cancelado_ok = Onus(TipoOnus.PENHORA, "R-4", True, TRECHO_PENHORA, CANCELAMENTO)
    cancelado_falso = Onus(TipoOnus.HIPOTECA, "R-1", True, "R-1 COMPRA E VENDA. Adquirente")
    achados, _ = achados_da_matricula(
        _analise(cancelado_ok, cancelado_falso), MATRICULA_PENHORA_CANCELADA
    )
    assert achados[0].resultado == ResultadoRegra.NAO_VERIFICADO
    ativo = Onus(TipoOnus.PENHORA, "R-4", False, TRECHO_PENHORA)
    achados, _ = achados_da_matricula(_analise(cancelado_falso, ativo), MATRICULA_PENHORA_CANCELADA)
    assert achados[0].resultado == ResultadoRegra.ACHOU


def test_trecho_inventado_nao_verificado() -> None:
    achados, _ = achados_da_matricula(
        _analise(Onus(TipoOnus.PENHORA, "R-9", False, "R-9 PENHORA EM FAVOR DE NINGUÉM")),
        MATRICULA_COM_PENHORA,
    )
    assert achados[0].resultado == ResultadoRegra.NAO_VERIFICADO
    assert achados[0].nota == "trecho não encontrado no texto da matrícula"


def test_red_flag_vence_trecho_inventado() -> None:
    achados, _ = achados_da_matricula(
        _analise(
            Onus(TipoOnus.PENHORA, "R-9", False, "R-9 PENHORA EM FAVOR DE NINGUÉM"),
            Onus(TipoOnus.PENHORA, "R-4", False, TRECHO_PENHORA),
        ),
        MATRICULA_COM_PENHORA,
    )
    assert achados[0].resultado == ResultadoRegra.ACHOU


def test_alienacao_fiduciaria_e_so_informativa() -> None:
    achados, info = achados_da_matricula(
        _analise(Onus(TipoOnus.ALIENACAO_FIDUCIARIA, "R-2", False, "R-2 ALIENAÇÃO FIDUCIÁRIA")),
        MATRICULA_COM_PENHORA,
    )
    assert achados[0].resultado == ResultadoRegra.PASSOU and info == (
        Informativo.ALIENACAO_FIDUCIARIA,
    )


def test_sem_onus_passa_e_outro_nao_e_red_flag() -> None:
    achados, info = achados_da_matricula(_analise(), MATRICULA_COM_PENHORA)
    assert achados == (
        Achado(Regra.GRAVAME, ResultadoRegra.PASSOU, Fonte.MATRICULA_IA, "confira no PDF"),
    )
    assert info == ()
    achados, _ = achados_da_matricula(
        _analise(Onus(TipoOnus.OUTRO, "AV-3", False, "AV-3 CONSOLIDAÇÃO")), MATRICULA_COM_PENHORA
    )
    assert achados[0].resultado == ResultadoRegra.PASSOU


def test_fracao_ideal_so_conta_com_trecho_que_confere() -> None:
    [fracao] = _fracao(_analise(fracao=True, trecho_fracao=TRECHO_FRACAO), MATRICULA_FRACAO_IDEAL)
    assert fracao.resultado == ResultadoRegra.ACHOU and fracao.fonte == Fonte.MATRICULA_IA
    [inteiro] = _fracao(
        _analise(fracao=False, trecho_fracao=TRECHO_IMOVEL_INTEIRO), MATRICULA_COM_PENHORA
    )
    assert inteiro.resultado == ResultadoRegra.PASSOU
    assert _fracao(_analise(fracao=None), MATRICULA_COM_PENHORA) == []


def test_fracao_ideal_sem_trecho_ou_com_trecho_inventado_nao_e_verificada() -> None:
    nota = "trecho não encontrado no texto da matrícula"
    for analise in (
        _analise(fracao=True),
        _analise(fracao=False),
        _analise(fracao=True, trecho_fracao="o imóvel é fração ideal de um terço"),
    ):
        [fracao] = _fracao(analise, MATRICULA_COM_PENHORA)
        assert (fracao.resultado, fracao.nota) == (ResultadoRegra.NAO_VERIFICADO, nota)


def test_trecho_confere_ignora_acento_caixa_e_espacos() -> None:
    assert trecho_confere("r-4  penhora.\nPenhora do imovel", MATRICULA_COM_PENHORA)
    assert not trecho_confere("curto", "curto")
    assert not trecho_confere("   ", MATRICULA_COM_PENHORA)


def test_edital_ocupado_desocupado_e_inventado() -> None:
    trecho = "encontra-se ocupado por terceiros"
    texto = EDITAL_OCUPADO_LONGO
    ocupado = achados_do_edital(AnaliseEdital(Ocupacao.OCUPADO, trecho, "dublê"), texto, NUMERO)
    assert ocupado == (
        Achado(Regra.OCUPADO, ResultadoRegra.ACHOU, Fonte.EDITAL_IA, "confira no edital"),
    )
    livre = achados_do_edital(
        AnaliseEdital(Ocupacao.DESOCUPADO, "totalmente desocupado e livre", "dublê"),
        "O imóvel nº 1000000000001 está totalmente desocupado e livre de pessoas.",
        NUMERO,
    )
    assert livre[0].resultado == ResultadoRegra.PASSOU
    falso = achados_do_edital(
        AnaliseEdital(Ocupacao.DESOCUPADO, "imóvel totalmente desocupado e livre", "dublê"),
        texto,
        NUMERO,
    )
    assert falso[0].resultado == ResultadoRegra.NAO_VERIFICADO
    assert achados_do_edital(AnaliseEdital(None, None, "dublê"), texto, NUMERO) == ()


NOTA_SEM_LIGACAO = "não deu para ligar o trecho a este imóvel"


def test_edital_sem_o_numero_do_imovel_nao_liga_o_trecho() -> None:
    analise = AnaliseEdital(Ocupacao.OCUPADO, "encontra-se ocupado por terceiros", "dublê")
    [achado] = achados_do_edital(analise, EDITAL_OCUPADO, NUMERO)
    assert (achado.resultado, achado.nota) == (ResultadoRegra.NAO_VERIFICADO, NOTA_SEM_LIGACAO)


def test_edital_de_varios_lotes_so_vale_o_trecho_perto_do_numero() -> None:
    ocupado = AnaliseEdital(Ocupacao.OCUPADO, "encontra-se ocupado por terceiros", "dublê")
    # O trecho do lote 2 está longe do número do lote 1: não vale para o imóvel ...001.
    [achado] = achados_do_edital(ocupado, EDITAL_DOIS_LOTES, NUMERO)
    assert (achado.resultado, achado.nota) == (ResultadoRegra.NAO_VERIFICADO, NOTA_SEM_LIGACAO)
    [achado] = achados_do_edital(ocupado, EDITAL_DOIS_LOTES, "1000000000002")
    assert achado.resultado == ResultadoRegra.ACHOU
    livre = AnaliseEdital(Ocupacao.DESOCUPADO, "lote 1 encontra-se desocupado e livre", "dublê")
    [achado] = achados_do_edital(livre, EDITAL_DOIS_LOTES, NUMERO)
    assert achado.resultado == ResultadoRegra.PASSOU


def test_numero_do_imovel_ignora_pontuacao_e_zeros_a_esquerda() -> None:
    analise = AnaliseEdital(Ocupacao.OCUPADO, "encontra-se ocupado por terceiros", "dublê")
    for numero in ("1000000000001", "01000000000001", "1.000.0000000-01"):
        [achado] = achados_do_edital(analise, EDITAL_OCUPADO_LONGO, numero)
        assert achado.resultado == ResultadoRegra.ACHOU, numero
    # Outro número, que só tem os mesmos dígitos no meio, não serve.
    [achado] = achados_do_edital(analise, EDITAL_OCUPADO_LONGO, "100000000000")
    assert achado.resultado == ResultadoRegra.NAO_VERIFICADO


def test_trecho_confere_une_hifenizacao_do_ocr() -> None:
    texto = "Penhora do imóvel em ação de exe-\ncução, processo nº 0000000."
    assert trecho_confere("ação de execução, processo", texto)
    assert trecho_confere("ação de exe- cução, processo", "ação de execução, processo nº 1")


# R13: cada afirmação do modelo precisa estar ligada ao seu trecho.
MATRICULA_CANCELA_OUTRO_ATO = (
    MATRICULA_COM_PENHORA
    + """
AV-5 CANCELAMENTO. Fica cancelada a alienação fiduciária objeto do R-2, a pedido da
credora. Data: 05/05/2014.
"""
)
CANCELA_R2 = "AV-5 CANCELAMENTO. Fica cancelada a alienação fiduciária objeto do R-2"


def test_cancelamento_de_outro_ato_nao_cancela_a_penhora() -> None:
    onus = Onus(TipoOnus.PENHORA, "R-4", True, TRECHO_PENHORA, CANCELA_R2)
    achados, _ = achados_da_matricula(_analise(onus), MATRICULA_CANCELA_OUTRO_ATO)
    assert achados[0].resultado == ResultadoRegra.NAO_VERIFICADO
    assert achados[0].nota == "cancelamento não ligado ao ato"


def test_cancelamento_sem_o_ato_do_onus_nao_e_verificado() -> None:
    onus = Onus(TipoOnus.PENHORA, None, True, TRECHO_PENHORA, CANCELAMENTO)
    achados, _ = achados_da_matricula(_analise(onus), MATRICULA_PENHORA_CANCELADA)
    assert (achados[0].resultado, achados[0].nota) == (
        ResultadoRegra.NAO_VERIFICADO,
        "cancelamento não ligado ao ato",
    )


@pytest.mark.parametrize("ato", ["R-4", "R.4", "R4", "R 4", "r-04", "R-4/00.000"])
def test_cancelamento_reconhece_as_formas_do_ato(ato: str) -> None:
    onus = Onus(TipoOnus.PENHORA, ato, True, TRECHO_PENHORA, CANCELAMENTO)
    achados, _ = achados_da_matricula(_analise(onus), MATRICULA_PENHORA_CANCELADA)
    assert achados[0].resultado == ResultadoRegra.PASSOU, ato


@pytest.mark.parametrize(
    ("texto_do_ato", "ato", "confere"),
    [
        ("objeto do registro 4", "R-4", True),
        ("objeto do R.4", "R-4", True),
        ("objeto da AV-4", "AV-4", True),
        ("objeto da AV-4", "R-4", False),
        ("objeto do R-4", "AV-4", False),
        ("objeto do R-14", "R-4", False),
        ("objeto do R-45", "R-4", False),
    ],
)
def test_cancelamento_confere_letra_e_numero_do_ato(
    texto_do_ato: str, ato: str, confere: bool
) -> None:
    cancelamento = f"AV-9 CANCELAMENTO. Fica cancelado o ônus {texto_do_ato}"
    texto = MATRICULA_COM_PENHORA + "\n" + cancelamento + ". Data: 09/09/2019.\n"
    onus = Onus(TipoOnus.PENHORA, ato, True, TRECHO_PENHORA, cancelamento)
    achados, _ = achados_da_matricula(_analise(onus), texto)
    esperado = ResultadoRegra.PASSOU if confere else ResultadoRegra.NAO_VERIFICADO
    assert achados[0].resultado == esperado


TRECHO_ALIENACAO = "R-2 ALIENAÇÃO FIDUCIÁRIA. O adquirente deu o imóvel em alienação fiduciária"


def test_penhora_rotulada_como_outro_nao_passa() -> None:
    onus = Onus(TipoOnus.OUTRO, "R-4", False, TRECHO_PENHORA)
    achados, _ = achados_da_matricula(_analise(onus), MATRICULA_COM_PENHORA)
    assert achados[0].resultado == ResultadoRegra.NAO_VERIFICADO
    assert achados[0].nota == "o trecho fala de um ônus que pesa (confira o tipo)"


def test_penhora_rotulada_como_alienacao_nao_passa_nem_vira_informativo() -> None:
    onus = Onus(TipoOnus.ALIENACAO_FIDUCIARIA, "R-4", False, TRECHO_PENHORA)
    achados, info = achados_da_matricula(_analise(onus), MATRICULA_COM_PENHORA)
    assert achados[0].resultado == ResultadoRegra.NAO_VERIFICADO
    assert info == ()


def test_alienacao_rotulada_como_penhora_nao_e_verificada() -> None:
    onus = Onus(TipoOnus.PENHORA, "R-2", False, TRECHO_ALIENACAO)
    achados, _ = achados_da_matricula(_analise(onus), MATRICULA_COM_PENHORA)
    assert (achados[0].resultado, achados[0].nota) == (
        ResultadoRegra.NAO_VERIFICADO,
        "trecho não mostra o tipo do ônus",
    )


def test_alienacao_com_trecho_sem_a_palavra_nao_vira_informativo() -> None:
    onus = Onus(TipoOnus.ALIENACAO_FIDUCIARIA, "R-1", False, "R-1 COMPRA E VENDA. Adquirente")
    achados, info = achados_da_matricula(_analise(onus), MATRICULA_COM_PENHORA)
    assert achados[0].resultado == ResultadoRegra.PASSOU and info == ()


@pytest.mark.parametrize(
    ("tipo", "trecho"),
    [
        (TipoOnus.INDISPONIBILIDADE, "AV-7 INDISPONIBILIDADE de bens decretada"),
        (TipoOnus.ARROLAMENTO, "AV-7 ARROLAMENTO de bens pela receita"),
        (TipoOnus.ACAO_JUDICIAL, "AV-7 AVERBAÇÃO PREMONITÓRIA de execução"),
        (TipoOnus.ACAO_JUDICIAL, "AV-7 CITAÇÃO em ação real reipersecutória"),
        (TipoOnus.HIPOTECA, "R-7 HIPOTECA de primeiro grau"),
        (TipoOnus.USUFRUTO, "R-7 USUFRUTO vitalício instituído"),
    ],
)
def test_trecho_com_a_palavra_do_tipo_vira_red_flag(tipo: TipoOnus, trecho: str) -> None:
    texto = MATRICULA_COM_PENHORA + "\n" + trecho + ". Data: 07/07/2017.\n"
    achados, _ = achados_da_matricula(_analise(Onus(tipo, "AV-7", False, trecho)), texto)
    assert achados[0].resultado == ResultadoRegra.ACHOU, tipo


def test_edital_ocupado_com_trecho_que_diz_desocupado_nao_e_verificado() -> None:
    texto = "O imóvel nº 1000000000001 está totalmente desocupado e livre de pessoas."
    analise = AnaliseEdital(Ocupacao.OCUPADO, "totalmente desocupado e livre", "dublê")
    [achado] = achados_do_edital(analise, texto, NUMERO)
    assert (achado.resultado, achado.nota) == (
        ResultadoRegra.NAO_VERIFICADO,
        "o trecho não confirma a ocupação informada",
    )


def test_edital_desocupado_com_trecho_que_diz_ocupado_nao_e_verificado() -> None:
    analise = AnaliseEdital(Ocupacao.DESOCUPADO, "encontra-se ocupado por terceiros", "dublê")
    [achado] = achados_do_edital(analise, EDITAL_OCUPADO_LONGO, NUMERO)
    assert (achado.resultado, achado.nota) == (
        ResultadoRegra.NAO_VERIFICADO,
        "o trecho não confirma a ocupação informada",
    )


@pytest.mark.parametrize("trecho", ["o imóvel está vago", "imóvel livre de pessoas e coisas"])
def test_edital_desocupado_aceita_vago_e_livre(trecho: str) -> None:
    texto = f"Imóvel nº 1000000000001: {trecho}, conforme vistoria."
    [achado] = achados_do_edital(AnaliseEdital(Ocupacao.DESOCUPADO, trecho, "dublê"), texto, NUMERO)
    assert achado.resultado == ResultadoRegra.PASSOU


@pytest.mark.parametrize(
    ("data", "texto"),
    [
        (date(2026, 8, 28), "emitida em 28/08/2026."),
        (date(2026, 8, 28), "emitida em 28/8/2026."),
        (date(2026, 8, 28), "emitida em 28.08.2026."),
        (date(2026, 8, 28), "emitida em 28 de agosto de 2026."),
        (date(2026, 8, 28), "EMITIDA EM 28 DE AGOSTO DE 2026."),
        (date(2025, 2, 3), "emitida em 03/02/2025."),
        (date(2025, 2, 3), "emitida em 3/2/2025."),
        (date(2025, 2, 3), "emitida em 3 de fevereiro de 2025."),
        (date(2024, 3, 1), "emitida em 1º de março de 2024."),
        (date(2024, 3, 1), "emitida em 01 de marco\nde 2024."),
    ],
)
def test_data_confere_nas_formas_comuns(data: date, texto: str) -> None:
    assert data_confere(data, texto)


@pytest.mark.parametrize(
    "texto",
    [
        "emitida em 28/08/2025.",
        "emitida em 08/28/2026.",
        "emitida em 128/08/2026.",
        "emitida em 28/08/20261.",
        "emitida em 28 de julho de 2026.",
        "sem data nenhuma",
    ],
)
def test_data_que_nao_esta_no_texto_nao_confere(texto: str) -> None:
    assert not data_confere(date(2026, 8, 28), texto)


def test_data_da_certidao_so_vale_se_aparece_no_texto() -> None:
    analise = AnaliseMatricula((), None, date(2026, 8, 28), "dublê")
    assert data_certidao_conferida(analise, MATRICULA_COM_PENHORA) is None
    texto = MATRICULA_COM_PENHORA + "\nCERTIDÃO emitida em 28/08/2026.\n"
    assert data_certidao_conferida(analise, texto) == date(2026, 8, 28)
    assert data_certidao_conferida(_analise(), texto) is None


def test_analise_anonimizada_confere_trecho_contra_o_texto_anonimizado() -> None:
    onus = Onus(TipoOnus.PENHORA, "R-7", False, TRECHO_PENHORA_ANONIMIZADO)
    externa = AnaliseMatricula((onus,), None, None, "anthropic:x", anonimizado=True)
    achados, _ = achados_da_matricula(externa, MATRICULA_PENHORA_COM_CNPJ)
    assert achados[0].resultado == ResultadoRegra.ACHOU
    # Uma leitura local cita o texto original: o rótulo não existe nele.
    local = AnaliseMatricula((onus,), None, None, "ollama:x")
    achados, _ = achados_da_matricula(local, MATRICULA_PENHORA_COM_CNPJ)
    assert achados[0].resultado == ResultadoRegra.NAO_VERIFICADO


def test_data_da_analise_anonimizada_confere_no_texto_anonimizado() -> None:
    texto = "Proprietário: FULANO DE TAL. CERTIDÃO emitida em 28/08/2026."
    analise = AnaliseMatricula((), None, date(2026, 8, 28), "anthropic:x", anonimizado=True)
    assert data_certidao_conferida(analise, texto) == date(2026, 8, 28)


def test_edital_anonimizado_confere_contra_o_texto_anonimizado() -> None:
    texto = (
        "Imóvel nº 1000000000001, de propriedade de quem consta no CNPJ 11.111.111/0001-11, "
        "encontra-se ocupado por terceiros."
    )
    trecho = "CNPJ [CNPJ], encontra-se ocupado por terceiros"
    externa = AnaliseEdital(Ocupacao.OCUPADO, trecho, "anthropic:x", anonimizado=True)
    assert achados_do_edital(externa, texto, NUMERO)[0].resultado == ResultadoRegra.ACHOU
    local = AnaliseEdital(Ocupacao.OCUPADO, trecho, "ollama:x")
    assert achados_do_edital(local, texto, NUMERO)[0].resultado == ResultadoRegra.NAO_VERIFICADO


# R16: o que a leitura por IA põe na decisão do estado.
EDITAL_NAO_VERIFICADO = Achado(
    Regra.OCUPADO, ResultadoRegra.NAO_VERIFICADO, Fonte.EDITAL_IA, NOTA_SEM_LIGACAO
)
EDITAL_OCUPADO_IA = Achado(Regra.OCUPADO, ResultadoRegra.ACHOU, Fonte.EDITAL_IA, "confira")
EDITAL_DESOCUPADO_IA = Achado(Regra.OCUPADO, ResultadoRegra.PASSOU, Fonte.EDITAL_IA, "confira")
GRAVAME_NAO_VERIFICADO = Achado(Regra.GRAVAME, ResultadoRegra.NAO_VERIFICADO, Fonte.MATRICULA_IA)
NOTA_DESOCUPADO = Achado(Regra.OCUPADO, ResultadoRegra.PASSOU, Fonte.ANOTACAO, "anotação")
NOTA_OCUPADO = Achado(Regra.OCUPADO, ResultadoRegra.ACHOU, Fonte.ANOTACAO, "anotação")


def test_ocupacao_nao_verificada_pela_ia_nao_entra_na_decisao() -> None:
    lidos = (GRAVAME_NAO_VERIFICADO, EDITAL_NAO_VERIFICADO)
    assert achados_ia_que_contam(lidos, None) == (GRAVAME_NAO_VERIFICADO,)


def test_ocupacao_lida_pela_ia_conta_sem_anotacao() -> None:
    for achado in (EDITAL_OCUPADO_IA, EDITAL_DESOCUPADO_IA):
        assert achados_ia_que_contam((achado,), None) == (achado,)


def test_anotacao_de_ocupacao_decide_contra_a_ia() -> None:
    lidos = (GRAVAME_NAO_VERIFICADO, EDITAL_OCUPADO_IA)
    for nota in (NOTA_DESOCUPADO, NOTA_OCUPADO):
        assert achados_ia_que_contam(lidos, nota) == (GRAVAME_NAO_VERIFICADO,)


def test_imovel_avaliado_combina_so_o_que_conta_e_mostra_tudo_por_fonte() -> None:
    av = replace(avaliado(), achados_ia=(EDITAL_OCUPADO_IA,), achado_ocupacao=NOTA_DESOCUPADO)
    assert av.achados[Regra.OCUPADO] == NOTA_DESOCUPADO
    assert av.red_flags(frozenset(Regra)) == ()
    assert EDITAL_OCUPADO_IA in av.achados_por_fonte
    sem_nota = replace(avaliado(), achados_ia=(EDITAL_NAO_VERIFICADO,))
    assert Regra.OCUPADO not in sem_nota.achados
    assert EDITAL_NAO_VERIFICADO in sem_nota.achados_por_fonte


# R18: o modelo lê só a parte do edital em volta do número do imóvel.
def _enchimento(n: int) -> str:
    return ("Cláusula de exemplo sem número algum. " * (n // 38 + 1))[:n]


def test_edital_curto_vai_inteiro() -> None:
    assert recortar_edital(EDITAL_OCUPADO_LONGO, NUMERO) == EDITAL_OCUPADO_LONGO


def test_edital_longo_e_recortado_em_volta_do_numero() -> None:
    meio = "LOTE 7: imóvel nº 1.000.0000000-01, ocupado."
    texto = _enchimento(5000) + meio + _enchimento(5000)
    recorte = recortar_edital(texto, NUMERO)
    assert recorte is not None and meio in recorte
    inicio = texto.index(meio)
    numero_em = texto.index("1.000.0000000-01")
    assert recorte == texto[numero_em - 3000 : numero_em + len("1.000.0000000-01") + 3000]
    assert inicio > 3000 and len(recorte) < len(texto)


def test_duas_ocorrencias_longe_viram_dois_pedacos_em_ordem() -> None:
    primeira, segunda = "imóvel nº 1000000000001 (lote 1)", "de novo o 01000000000001 (anexo)"
    texto = primeira + _enchimento(9000) + segunda + _enchimento(9000)
    recorte = recortar_edital(texto, NUMERO)
    assert recorte is not None
    assert recorte.index(primeira) < recorte.index(segunda)
    assert len(recorte) < len(texto)


def test_ocorrencias_perto_se_juntam_num_pedaco_so() -> None:
    texto = _enchimento(4000) + "nº 1000000000001 e de novo nº 1000000000001" + _enchimento(4000)
    recorte = recortar_edital(texto, NUMERO)
    assert recorte is not None and recorte in texto


def test_edital_sem_o_numero_nao_tem_recorte() -> None:
    assert recortar_edital(EDITAL_DOIS_LOTES, "1000000000009") is None
    # Só os mesmos dígitos no meio de outro número não contam.
    assert recortar_edital(EDITAL_OCUPADO_LONGO, "100000000000") is None
