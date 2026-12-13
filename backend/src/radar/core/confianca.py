from dataclasses import dataclass
from datetime import date
from decimal import ROUND_DOWN, Decimal

from radar.core.achados_ia import (
    NOTA_CANCELAMENTO_SEM_ATO,
    NOTA_NAO_ENCONTRADO,
    NOTA_SEM_CANCELAMENTO,
    NOTA_SEM_TIPO,
    NOTA_TIPO_DUVIDOSO,
    data_confere,
    fracao_confere,
    problema_do_onus,
    texto_conferido,
)
from radar.core.analise import AnaliseMatricula, Onus

TAMANHO_MINIMO_DO_TEXTO = 500
CONFIANCA_OCR_MINIMA = 60.0
ANO_MINIMO_DA_CERTIDAO = 1970

PENALIDADE_POR_ONUS = Decimal("0.4")
PENALIDADE_DA_FRACAO = Decimal("0.4")
PENALIDADE_DO_OCR = Decimal("0.3")
PENALIDADE_DA_DATA = Decimal("0.2")

# Como cada problema que `problema_do_onus` aponta aparece nos motivos ("o R-9" completa a frase).
_MOTIVO_DO_PROBLEMA = {
    NOTA_NAO_ENCONTRADO: "trecho do {} não encontrado",
    NOTA_SEM_CANCELAMENTO: "cancelamento do {} não encontrado",
    NOTA_CANCELAMENTO_SEM_ATO: "cancelamento do {} não ligado ao ato",
    NOTA_SEM_TIPO: "trecho do {} não mostra o tipo do ônus",
    NOTA_TIPO_DUVIDOSO: "trecho do {} fala de um ônus que pesa (confira o tipo)",
}


@dataclass(frozen=True)
class Confianca:
    valor: Decimal  # de 0 a 1, com 2 casas
    motivos: tuple[str, ...]


def _nome_do_onus(onus: Onus) -> str:
    return onus.ato or f"ônus {onus.tipo.value.replace('_', ' ')}"


def _confianca_do_ocr(valor: float) -> str:
    """Uma casa decimal, sem arredondar para cima: 59,5 nunca aparece como "60"."""
    truncado = Decimal(str(valor)).quantize(Decimal("0.1"), rounding=ROUND_DOWN)
    return str(truncado).removesuffix(".0").replace(".", ",")


def _motivo_da_data(data: date, texto: str, hoje: date) -> str | None:
    if data > hoje:
        return "data da certidão no futuro"
    if data.year < ANO_MINIMO_DA_CERTIDAO:
        return f"data da certidão antes de {ANO_MINIMO_DA_CERTIDAO}"
    if not data_confere(data, texto):
        return "data da certidão não encontrada no texto"
    return None


def avaliar_confianca(
    analise: AnaliseMatricula, texto_ocr: str, confianca_ocr: float | None, hoje: date
) -> Confianca:
    """A nota (0 a 1) de uma análise por IA, dada só pelo texto e pelo OCR, nunca pelo modelo.

    Começa em 1 e perde: 0,4 por ônus que não pode ser verificado contra o texto (os mesmos
    motivos que o tornam "não verificado" nos achados), 0,4 se diz algo da fração ideal sem um
    trecho que confira, 0,3 se o OCR teve confiança média abaixo de 60 e 0,2 se a data da
    certidão é futura, anterior a 1970 ou não aparece no texto.
    Com menos de 500 caracteres de texto, a nota é 0.
    """
    if len(texto_ocr.strip()) < TAMANHO_MINIMO_DO_TEXTO:
        return Confianca(Decimal("0.00"), ("texto do OCR curto demais",))
    texto = texto_conferido(texto_ocr, analise.anonimizado)
    perda = Decimal(0)
    motivos: list[str] = []
    for onus in analise.onus:
        problema = problema_do_onus(onus, texto)
        if problema is not None:
            perda += PENALIDADE_POR_ONUS
            motivos.append(_MOTIVO_DO_PROBLEMA[problema].format(_nome_do_onus(onus)))
    if analise.fracao_ideal is not None and not fracao_confere(analise, texto):
        perda += PENALIDADE_DA_FRACAO
        motivos.append("trecho da fração ideal não encontrado")
    if confianca_ocr is not None and confianca_ocr < CONFIANCA_OCR_MINIMA:
        perda += PENALIDADE_DO_OCR
        motivos.append(f"OCR com confiança {_confianca_do_ocr(confianca_ocr)}")
    if analise.data_certidao is not None:
        motivo = _motivo_da_data(analise.data_certidao, texto, hoje)
        if motivo is not None:
            perda += PENALIDADE_DA_DATA
            motivos.append(motivo)
    valor = max(Decimal(0), Decimal(1) - perda).quantize(Decimal("0.01"))
    return Confianca(valor, tuple(motivos))
