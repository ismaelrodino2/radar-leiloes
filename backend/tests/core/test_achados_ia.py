from radar.core.achados import Achado, Fonte, Informativo, ResultadoRegra
from radar.core.achados_ia import achados_da_matricula, achados_do_edital, trecho_confere
from radar.core.analise import AnaliseEdital, AnaliseMatricula, Onus, TipoOnus
from radar.core.anotacoes import Ocupacao
from radar.core.regras import Regra
from tests.ia_exemplos import EDITAL_OCUPADO, MATRICULA_COM_PENHORA, MATRICULA_PENHORA_CANCELADA

TRECHO_PENHORA = "R-4 PENHORA. Penhora do imóvel em ação de execução"


def _analise(*onus: Onus, fracao: bool | None = None) -> AnaliseMatricula:
    return AnaliseMatricula(tuple(onus), fracao, None, "dublê")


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


def test_fracao_ideal() -> None:
    achados, _ = achados_da_matricula(_analise(fracao=True), MATRICULA_COM_PENHORA)
    fracao = [a for a in achados if a.regra == Regra.FRACAO_IDEAL]
    assert fracao[0].resultado == ResultadoRegra.ACHOU
    achados, _ = achados_da_matricula(_analise(fracao=False), MATRICULA_COM_PENHORA)
    assert [a.resultado for a in achados if a.regra == Regra.FRACAO_IDEAL] == [
        ResultadoRegra.PASSOU
    ]
    achados, _ = achados_da_matricula(_analise(fracao=None), MATRICULA_COM_PENHORA)
    assert not [a for a in achados if a.regra == Regra.FRACAO_IDEAL]


def test_trecho_confere_ignora_acento_caixa_e_espacos() -> None:
    assert trecho_confere("r-4  penhora.\nPenhora do imovel", MATRICULA_COM_PENHORA)
    assert not trecho_confere("curto", "curto")
    assert not trecho_confere("   ", MATRICULA_COM_PENHORA)


def test_edital_ocupado_desocupado_e_inventado() -> None:
    trecho = "encontra-se ocupado por terceiros"
    ocupado = achados_do_edital(AnaliseEdital(Ocupacao.OCUPADO, trecho, "dublê"), EDITAL_OCUPADO)
    assert ocupado == (
        Achado(Regra.OCUPADO, ResultadoRegra.ACHOU, Fonte.EDITAL_IA, "confira no edital"),
    )
    livre = achados_do_edital(AnaliseEdital(Ocupacao.DESOCUPADO, trecho, "dublê"), EDITAL_OCUPADO)
    assert livre[0].resultado == ResultadoRegra.PASSOU
    falso = achados_do_edital(
        AnaliseEdital(Ocupacao.DESOCUPADO, "imóvel totalmente desocupado e livre", "dublê"),
        EDITAL_OCUPADO,
    )
    assert falso[0].resultado == ResultadoRegra.NAO_VERIFICADO
    assert achados_do_edital(AnaliseEdital(None, None, "dublê"), EDITAL_OCUPADO) == ()


def test_trecho_confere_une_hifenizacao_do_ocr() -> None:
    texto = "Penhora do imóvel em ação de exe-\ncução, processo nº 0000000."
    assert trecho_confere("ação de execução, processo", texto)
    assert trecho_confere("ação de exe- cução, processo", "ação de execução, processo nº 1")
