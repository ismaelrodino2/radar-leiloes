import re

from radar.core.achados import Achado, Fonte, Informativo, ResultadoRegra
from radar.core.analise import AnaliseEdital, AnaliseMatricula, Onus, TipoOnus
from radar.core.anotacoes import Ocupacao
from radar.core.regras import Regra
from radar.core.texto import normalizar_texto

ONUS_RED_FLAG: frozenset[TipoOnus] = frozenset(
    {
        TipoOnus.PENHORA,
        TipoOnus.INDISPONIBILIDADE,
        TipoOnus.ARROLAMENTO,
        TipoOnus.ACAO_JUDICIAL,
        TipoOnus.HIPOTECA,
        TipoOnus.USUFRUTO,
    }
)

_NOME_DO_ONUS = {
    TipoOnus.PENHORA: "penhora",
    TipoOnus.INDISPONIBILIDADE: "indisponibilidade",
    TipoOnus.ARROLAMENTO: "arrolamento",
    TipoOnus.ACAO_JUDICIAL: "ação judicial",
    TipoOnus.HIPOTECA: "hipoteca",
    TipoOnus.USUFRUTO: "usufruto",
}

_TAMANHO_MINIMO_TRECHO = 10
_NOTA_NAO_ENCONTRADO = "trecho não encontrado no texto da matrícula"
_NOTA_SEM_CANCELAMENTO = "cancelamento não encontrado no texto da matrícula"
_NOTA_CONFIRA_PDF = "confira no PDF"
_NOTA_CONFIRA_EDITAL = "confira no edital"


_HIFEN_DE_QUEBRA = re.compile(r"(?<=[a-z])-\s+(?=[a-z])")


def _colapsar(texto: str) -> str:
    # O OCR parte palavras no fim da linha ("exe-\ncução"): junta de volta, nos dois lados.
    sem_hifen = _HIFEN_DE_QUEBRA.sub("", normalizar_texto(texto))
    return " ".join(sem_hifen.split())


def trecho_confere(trecho: str, texto: str) -> bool:
    """O trecho citado pelo modelo existe de fato no texto lido (ignora acento, caixa e espaços)?"""
    procurado = _colapsar(trecho)
    if len(procurado) < _TAMANHO_MINIMO_TRECHO:
        return False
    return procurado in _colapsar(texto)


def _nota_do_onus(onus: Onus) -> str:
    nome = _NOME_DO_ONUS[onus.tipo]
    return f"{onus.ato}: {nome}" if onus.ato else nome


def cancelamento_confere(onus: Onus, texto_ocr: str) -> bool:
    """O trecho do cancelamento existe no texto e fala mesmo em cancelamento?"""
    cancelamento = onus.trecho_cancelamento
    return (
        cancelamento is not None
        and trecho_confere(cancelamento, texto_ocr)
        and "cancel" in normalizar_texto(cancelamento)
    )


def _achado_gravame(analise: AnaliseMatricula, texto_ocr: str) -> Achado:
    ativos: list[str] = []
    notas_nao_verificado: list[str] = []
    for onus in analise.onus:
        if onus.tipo not in ONUS_RED_FLAG:
            continue
        if not trecho_confere(onus.trecho, texto_ocr):
            nota = _NOTA_NAO_ENCONTRADO
        elif not onus.cancelado:
            ativos.append(_nota_do_onus(onus))
            continue
        elif not cancelamento_confere(onus, texto_ocr):
            nota = _NOTA_SEM_CANCELAMENTO
        else:
            continue
        if nota not in notas_nao_verificado:
            notas_nao_verificado.append(nota)
    if ativos:
        return Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.MATRICULA_IA, "; ".join(ativos))
    if notas_nao_verificado:
        return Achado(
            Regra.GRAVAME,
            ResultadoRegra.NAO_VERIFICADO,
            Fonte.MATRICULA_IA,
            "; ".join(notas_nao_verificado),
        )
    return Achado(Regra.GRAVAME, ResultadoRegra.PASSOU, Fonte.MATRICULA_IA, _NOTA_CONFIRA_PDF)


def achados_da_matricula(
    analise: AnaliseMatricula, texto_ocr: str
) -> tuple[tuple[Achado, ...], tuple[Informativo, ...]]:
    achados = [_achado_gravame(analise, texto_ocr)]
    if analise.fracao_ideal is not None:
        resultado = ResultadoRegra.ACHOU if analise.fracao_ideal else ResultadoRegra.PASSOU
        achados.append(Achado(Regra.FRACAO_IDEAL, resultado, Fonte.MATRICULA_IA, _NOTA_CONFIRA_PDF))
    informativos: tuple[Informativo, ...] = ()
    if any(
        o.tipo == TipoOnus.ALIENACAO_FIDUCIARIA
        and not o.cancelado
        and trecho_confere(o.trecho, texto_ocr)
        for o in analise.onus
    ):
        informativos = (Informativo.ALIENACAO_FIDUCIARIA,)
    return tuple(achados), informativos


def achados_do_edital(analise: AnaliseEdital, texto: str) -> tuple[Achado, ...]:
    if analise.ocupacao is None:
        return ()
    if analise.trecho is None or not trecho_confere(analise.trecho, texto):
        return (
            Achado(
                Regra.OCUPADO,
                ResultadoRegra.NAO_VERIFICADO,
                Fonte.EDITAL_IA,
                "trecho não encontrado no texto do edital",
            ),
        )
    resultado = (
        ResultadoRegra.ACHOU if analise.ocupacao == Ocupacao.OCUPADO else ResultadoRegra.PASSOU
    )
    return (Achado(Regra.OCUPADO, resultado, Fonte.EDITAL_IA, _NOTA_CONFIRA_EDITAL),)
