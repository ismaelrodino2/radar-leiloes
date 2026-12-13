from radar.core.achados import Achado, Fonte, Informativo, ResultadoRegra
from radar.core.achados_ia import achados_da_matricula, achados_do_edital, trecho_confere
from radar.core.analise import AnaliseEdital, AnaliseMatricula, Onus, TipoOnus
from radar.core.anotacoes import Ocupacao
from radar.core.regras import Regra
from tests.ia_exemplos import (
    EDITAL_DOIS_LOTES,
    EDITAL_OCUPADO,
    EDITAL_OCUPADO_LONGO,
    MATRICULA_COM_PENHORA,
    MATRICULA_FRACAO_IDEAL,
    MATRICULA_PENHORA_CANCELADA,
    TRECHO_FRACAO,
    TRECHO_IMOVEL_INTEIRO,
    TRECHO_PENHORA,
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
    ativo = Onus(TipoOnus.ARROLAMENTO, "R-6", False, "R-1 COMPRA E VENDA. Adquirente")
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
    livre = achados_do_edital(AnaliseEdital(Ocupacao.DESOCUPADO, trecho, "dublê"), texto, NUMERO)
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
