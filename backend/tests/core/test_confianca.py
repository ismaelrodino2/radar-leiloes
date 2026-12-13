from datetime import date
from decimal import Decimal

import pytest

from radar.core.analise import AnaliseMatricula, Onus, TipoOnus
from radar.core.confianca import Confianca, avaliar_confianca
from tests.ia_exemplos import (
    MATRICULA_COM_CERTIDAO,
    MATRICULA_COM_PENHORA,
    MATRICULA_FRACAO_IDEAL,
    MATRICULA_PENHORA_CANCELADA,
    MATRICULA_PENHORA_COM_CNPJ,
    TRECHO_FRACAO,
    TRECHO_PENHORA,
    TRECHO_PENHORA_ANONIMIZADO,
)

HOJE = date(2026, 12, 12)
DATA_NO_TEXTO = date(2026, 8, 28)


def _analise(
    onus: tuple[Onus, ...] = (),
    data: date | None = DATA_NO_TEXTO,
    anonimizado: bool = False,
) -> AnaliseMatricula:
    return AnaliseMatricula(onus, None, data, "x", anonimizado=anonimizado)


def _penhora(trecho: str = TRECHO_PENHORA, ato: str = "R-4") -> Onus:
    return Onus(TipoOnus.PENHORA, ato, False, trecho)


def test_analise_boa_tem_nota_cheia() -> None:
    analise = _analise((_penhora(),))
    assert avaliar_confianca(analise, MATRICULA_COM_CERTIDAO, 85.0, HOJE) == Confianca(
        Decimal("1.00"), ()
    )


def test_cada_problema_tira_pontos() -> None:
    analise = _analise((_penhora("R-9 PENHORA INVENTADA AQUI", "R-9"),), data=date(2030, 1, 1))
    c = avaliar_confianca(analise, MATRICULA_COM_CERTIDAO, 52.0, HOJE)
    assert c.valor == Decimal("0.10")
    assert c.motivos == (
        "trecho do R-9 não encontrado",
        "OCR com confiança 52",
        "data da certidão no futuro",
    )


def test_texto_curto_zera() -> None:
    c = avaliar_confianca(_analise(data=None), "pouco", 90.0, HOJE)
    assert c == Confianca(Decimal("0.00"), ("texto do OCR curto demais",))


def test_nunca_fica_negativa() -> None:
    onus = tuple(_penhora(f"TRECHO INVENTADO NUMERO {i}", f"R-{i}") for i in range(5))
    assert avaliar_confianca(_analise(onus), MATRICULA_COM_CERTIDAO, 90.0, HOJE).valor == Decimal(
        "0.00"
    )


def test_ocr_sem_confianca_conhecida_nao_perde_pontos() -> None:
    assert avaliar_confianca(_analise(), MATRICULA_COM_CERTIDAO, None, HOJE).valor == Decimal(
        "1.00"
    )


def test_data_antes_de_1970_perde_pontos() -> None:
    c = avaliar_confianca(_analise(data=date(1969, 12, 31)), MATRICULA_COM_CERTIDAO, 90.0, HOJE)
    assert c.valor == Decimal("0.80")
    assert c.motivos == ("data da certidão antes de 1970",)


def test_data_que_nao_aparece_no_texto_perde_pontos_uma_vez_so() -> None:
    c = avaliar_confianca(_analise(data=date(2020, 1, 2)), MATRICULA_COM_CERTIDAO, 90.0, HOJE)
    assert c.valor == Decimal("0.80")
    assert c.motivos == ("data da certidão não encontrada no texto",)


def test_sem_data_nao_perde_pontos() -> None:
    assert avaliar_confianca(_analise(data=None), MATRICULA_COM_CERTIDAO, 90.0, HOJE).valor == (
        Decimal("1.00")
    )


def test_cancelamento_nao_encontrado_perde_pontos() -> None:
    onus = Onus(TipoOnus.PENHORA, "R-4", True, TRECHO_PENHORA, "Fica cancelada a penhora inventada")
    c = avaliar_confianca(_analise((onus,)), MATRICULA_COM_CERTIDAO, 90.0, HOJE)
    assert c.valor == Decimal("0.60")
    assert c.motivos == ("cancelamento do R-4 não encontrado",)


def test_cancelamento_que_confere_e_cita_o_ato_nao_perde_pontos() -> None:
    onus = Onus(
        TipoOnus.PENHORA,
        "R-4",
        True,
        TRECHO_PENHORA,
        "AV-5 CANCELAMENTO. Fica cancelada a penhora objeto do R-4",
    )
    texto = MATRICULA_PENHORA_CANCELADA + "\nCERTIDÃO emitida em 28/08/2026.\n"
    assert avaliar_confianca(_analise((onus,)), texto, 90.0, HOJE).valor == Decimal("1.00")


def test_cancelamento_sem_ligacao_ao_ato_perde_pontos() -> None:
    onus = Onus(
        TipoOnus.PENHORA,
        "R-4",
        True,
        TRECHO_PENHORA,
        "AV-5 CANCELAMENTO. Fica cancelada a penhora",
    )
    texto = MATRICULA_PENHORA_CANCELADA + "\nCERTIDÃO emitida em 28/08/2026.\n"
    c = avaliar_confianca(_analise((onus,)), texto, 90.0, HOJE)
    assert c.motivos == ("cancelamento do R-4 não ligado ao ato",)
    assert c.valor == Decimal("0.60")


def test_trecho_sem_a_palavra_do_tipo_perde_pontos() -> None:
    onus = Onus(TipoOnus.HIPOTECA, "R-1", False, "R-1 COMPRA E VENDA. Adquirente: FULANO")
    c = avaliar_confianca(_analise((onus,)), MATRICULA_COM_CERTIDAO, 90.0, HOJE)
    assert c.valor == Decimal("0.60")
    assert c.motivos == ("trecho do R-1 não mostra o tipo do ônus",)


def test_outro_com_palavra_de_penhora_perde_pontos() -> None:
    onus = Onus(TipoOnus.OUTRO, "R-4", False, TRECHO_PENHORA)
    c = avaliar_confianca(_analise((onus,)), MATRICULA_COM_CERTIDAO, 90.0, HOJE)
    assert c.valor == Decimal("0.60")
    assert c.motivos == ("trecho do R-4 fala de um ônus que pesa (confira o tipo)",)


def test_analise_anonimizada_e_conferida_contra_o_texto_anonimizado() -> None:
    onus = Onus(TipoOnus.PENHORA, "R-7", False, TRECHO_PENHORA_ANONIMIZADO)
    texto = MATRICULA_PENHORA_COM_CNPJ + "\nCERTIDÃO emitida em 28/08/2026.\n"
    anonimizada = _analise((onus,), anonimizado=True)
    assert avaliar_confianca(anonimizada, texto, 90.0, HOJE).valor == Decimal("1.00")
    # O mesmo trecho, numa análise que não foi anonimizada, não existe no texto original.
    assert avaliar_confianca(_analise((onus,)), texto, 90.0, HOJE).valor == Decimal("0.60")


def test_ato_ausente_usa_o_tipo_no_motivo() -> None:
    onus = Onus(TipoOnus.PENHORA, None, False, "TRECHO INVENTADO SEM ATO")
    c = avaliar_confianca(_analise((onus,)), MATRICULA_COM_PENHORA, 90.0, HOJE)
    assert c.motivos[0] == "trecho do ônus penhora não encontrado"


def test_ocr_logo_abaixo_de_60_nao_aparece_arredondado_para_60() -> None:
    c = avaliar_confianca(_analise(), MATRICULA_COM_CERTIDAO, 59.5, HOJE)
    assert c.valor == Decimal("0.70")
    assert c.motivos == ("OCR com confiança 59,5",)


def test_ocr_inteiro_aparece_sem_casa_decimal() -> None:
    assert avaliar_confianca(_analise(), MATRICULA_COM_CERTIDAO, 52.0, HOJE).motivos == (
        "OCR com confiança 52",
    )


def test_data_de_hoje_nao_perde_pontos() -> None:
    texto = MATRICULA_COM_PENHORA + "\nCERTIDÃO emitida em 12/12/2026, num cartório fictício.\n"
    assert avaliar_confianca(_analise(data=HOJE), texto, 90.0, HOJE).valor == Decimal("1.00")


def test_texto_de_exatamente_500_caracteres_nao_e_curto() -> None:
    texto = (MATRICULA_COM_CERTIDAO * 2)[:500]
    assert len(texto) == 500
    c = avaliar_confianca(_analise(data=None), texto, 90.0, HOJE)
    assert c == Confianca(Decimal("1.00"), ())
    assert avaliar_confianca(_analise(data=None), texto[:499], 90.0, HOJE).valor == Decimal("0.00")


def _fracao(fracao: bool, trecho: str | None) -> AnaliseMatricula:
    return AnaliseMatricula((), fracao, None, "x", trecho_fracao=trecho)


def test_fracao_ideal_com_trecho_que_confere_nao_perde_pontos() -> None:
    texto = MATRICULA_FRACAO_IDEAL + "\nCERTIDÃO emitida em 28/08/2026.\n"
    assert avaliar_confianca(_fracao(True, TRECHO_FRACAO), texto, 90.0, HOJE) == Confianca(
        Decimal("1.00"), ()
    )


@pytest.mark.parametrize("trecho", [None, "detém a fração ideal de 99% inventada aqui"])
@pytest.mark.parametrize("fracao", [True, False])
def test_fracao_ideal_sem_trecho_que_confere_perde_pontos(fracao: bool, trecho: str | None) -> None:
    texto = MATRICULA_FRACAO_IDEAL + "\nCERTIDÃO emitida em 28/08/2026.\n"
    c = avaliar_confianca(_fracao(fracao, trecho), texto, 90.0, HOJE)
    assert c == Confianca(Decimal("0.60"), ("trecho da fração ideal não encontrado",))
