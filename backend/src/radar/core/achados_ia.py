import re
from collections.abc import Sequence
from datetime import date

from radar.core.achados import Achado, Fonte, Informativo, ResultadoRegra
from radar.core.analise import AnaliseEdital, AnaliseMatricula, Onus, TipoOnus
from radar.core.anonimizar import anonimizar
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
NOTA_NAO_ENCONTRADO = "trecho não encontrado no texto da matrícula"
NOTA_SEM_CANCELAMENTO = "cancelamento não encontrado no texto da matrícula"
NOTA_CANCELAMENTO_SEM_ATO = "cancelamento não ligado ao ato"
NOTA_SEM_TIPO = "trecho não mostra o tipo do ônus"
NOTA_TIPO_DUVIDOSO = "o trecho fala de um ônus que pesa (confira o tipo)"
_NOTA_OCUPACAO_NAO_CONFERE = "o trecho não confirma a ocupação informada"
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


# A palavra que o trecho de cada tipo de ônus precisa ter (no texto sem acento e em minúscula).
_PALAVRA_DO_TIPO: dict[TipoOnus, re.Pattern[str]] = {
    TipoOnus.PENHORA: re.compile(r"penhor"),
    TipoOnus.INDISPONIBILIDADE: re.compile(r"indisponib"),
    TipoOnus.ARROLAMENTO: re.compile(r"arrolament"),
    TipoOnus.ACAO_JUDICIAL: re.compile(r"\bac(?:ao|oes)\b|citac|premonit"),
    TipoOnus.HIPOTECA: re.compile(r"hipotec"),
    TipoOnus.USUFRUTO: re.compile(r"usufrut"),
    TipoOnus.ALIENACAO_FIDUCIARIA: re.compile(r"fiduci"),
}
_PALAVRA_DE_RED_FLAG = re.compile(
    "|".join(_PALAVRA_DO_TIPO[tipo].pattern for tipo in TipoOnus if tipo in ONUS_RED_FLAG)
)
# O ato do ônus como o modelo o escreve: "R-4", "AV-7", "R.4", "R4", "R-4/00.000".
_ATO = re.compile(r"\s*(av|averbacao|r|registro)?[\s.\-]*0*(\d+)(?!\d)")
_PREFIXOS_DO_ATO = {
    "av": "(?:av|averbacao)",
    "averbacao": "(?:av|averbacao)",
    "r": "(?:r|registro)",
    "registro": "(?:r|registro)",
}


def texto_conferido(texto: str, anonimizado: bool, numero: str | None = None) -> str:
    """O texto contra o qual os trechos são conferidos: o mesmo que o modelo leu (anonimizado,
    quando foi para um modelo externo; no edital, com o número do imóvel mantido)."""
    return anonimizar(texto, manter=numero).texto if anonimizado else texto


_MESES = (
    "janeiro",
    "fevereiro",
    "marco",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)


def data_confere(data: date, texto: str) -> bool:
    """A data aparece no texto como dd/mm/aaaa, d/m/aaaa, dd.mm.aaaa ou "dd de <mês> de aaaa"
    (sem ligar para acento nem caixa)?"""
    dia, mes, ano = data.day, data.month, data.year
    numerica = rf"(?<!\d)0?{dia}\s?[/.]\s?0?{mes}\s?[/.]\s?{ano}(?!\d)"
    extenso = rf"(?<!\d)0?{dia}o?\s+de\s+{_MESES[mes - 1]}\s+de\s+{ano}(?!\d)"
    return re.search(f"{numerica}|{extenso}", _colapsar(texto)) is not None


def data_certidao_conferida(analise: AnaliseMatricula, texto_ocr: str) -> date | None:
    """A data da certidão, só se ela aparece no texto lido; senão None."""
    data = analise.data_certidao
    if data is None or not data_confere(data, texto_conferido(texto_ocr, analise.anonimizado)):
        return None
    return data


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


def cancelamento_cita_o_ato(onus: Onus) -> bool:
    """O trecho do cancelamento cita o ato do ônus (mesma letra e mesmo número: "R-4", "R.4",
    "registro 4", "AV-4")? Sem o ato, não dá para ligar o cancelamento ao ônus."""
    if onus.ato is None or onus.trecho_cancelamento is None:
        return False
    ato = _ATO.match(normalizar_texto(onus.ato))
    if ato is None:
        return False
    prefixo = _PREFIXOS_DO_ATO.get(ato.group(1) or "", "(?:av|averbacao|r|registro)")
    citado = re.compile(rf"\b{prefixo}(?:\s*n[o°.]*)?\s*[-.]?\s*0*{ato.group(2)}(?!\d)")
    return citado.search(_colapsar(onus.trecho_cancelamento)) is not None


def problema_do_onus(onus: Onus, texto: str) -> str | None:
    """Por que o ônus não pode ser verificado contra o texto; None se trecho, tipo e
    cancelamento conferem.

    O trecho precisa existir no texto e ter a palavra do tipo. "Outro" ou alienação fiduciária
    cujo trecho fala de penhora, hipoteca etc. fica em dúvida (o modelo pode ter errado o tipo).
    O cancelamento precisa existir no texto, falar em cancelamento e citar o ato do ônus.
    """
    if not trecho_confere(onus.trecho, texto):
        return NOTA_NAO_ENCONTRADO
    trecho = _colapsar(onus.trecho)
    if onus.tipo not in ONUS_RED_FLAG and _PALAVRA_DE_RED_FLAG.search(trecho):
        return NOTA_TIPO_DUVIDOSO
    palavra = _PALAVRA_DO_TIPO.get(onus.tipo)
    if palavra is not None and not palavra.search(trecho):
        return NOTA_SEM_TIPO
    if onus.cancelado:
        if not cancelamento_confere(onus, texto):
            return NOTA_SEM_CANCELAMENTO
        if not cancelamento_cita_o_ato(onus):
            return NOTA_CANCELAMENTO_SEM_ATO
    return None


def _achado_gravame(analise: AnaliseMatricula, texto_ocr: str) -> Achado:
    ativos: list[str] = []
    notas_nao_verificado: list[str] = []
    for onus in analise.onus:
        nota = problema_do_onus(onus, texto_ocr)
        if onus.tipo not in ONUS_RED_FLAG:
            # Alienação fiduciária e "outro" não pesam, a não ser que o trecho fale de um ônus
            # que pesa.
            if nota != NOTA_TIPO_DUVIDOSO:
                continue
        elif nota is None:
            if not onus.cancelado:
                ativos.append(_nota_do_onus(onus))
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


def fracao_confere(analise: AnaliseMatricula, texto: str) -> bool:
    """O trecho da fração ideal (ou do imóvel inteiro) existe no texto já conferido? Sem trecho,
    não confere."""
    trecho = analise.trecho_fracao
    return trecho is not None and trecho_confere(trecho, texto)


def achados_da_matricula(
    analise: AnaliseMatricula, texto_ocr: str
) -> tuple[tuple[Achado, ...], tuple[Informativo, ...]]:
    texto_ocr = texto_conferido(texto_ocr, analise.anonimizado)
    achados = [_achado_gravame(analise, texto_ocr)]
    if analise.fracao_ideal is not None:
        if not fracao_confere(analise, texto_ocr):
            achados.append(
                Achado(
                    Regra.FRACAO_IDEAL,
                    ResultadoRegra.NAO_VERIFICADO,
                    Fonte.MATRICULA_IA,
                    NOTA_NAO_ENCONTRADO,
                )
            )
        else:
            resultado = ResultadoRegra.ACHOU if analise.fracao_ideal else ResultadoRegra.PASSOU
            achados.append(
                Achado(Regra.FRACAO_IDEAL, resultado, Fonte.MATRICULA_IA, _NOTA_CONFIRA_PDF)
            )
    informativos: tuple[Informativo, ...] = ()
    if any(
        o.tipo == TipoOnus.ALIENACAO_FIDUCIARIA
        and not o.cancelado
        and problema_do_onus(o, texto_ocr) is None
        for o in analise.onus
    ):
        informativos = (Informativo.ALIENACAO_FIDUCIARIA,)
    return tuple(achados), informativos


# Num edital de vários lotes, o trecho só vale para o imóvel cujo número aparece perto dele.
DISTANCIA_MAXIMA_DO_NUMERO = 2000
_NOTA_SEM_LIGACAO = "não deu para ligar o trecho a este imóvel"
_NUMERO_NO_TEXTO = re.compile(r"\d(?:[.\-/]?\d)*")


def _so_digitos(numero: str) -> str:
    return re.sub(r"\D", "", numero).lstrip("0")


def numero_perto_do_trecho(trecho: str, texto: str, numero: str) -> bool:
    """O número do imóvel (só os dígitos, sem zeros à esquerda) aparece no texto a até
    `DISTANCIA_MAXIMA_DO_NUMERO` caracteres antes ou depois de alguma ocorrência do trecho?"""
    procurado, colapsado, alvo = _colapsar(trecho), _colapsar(texto), _so_digitos(numero)
    if len(procurado) < _TAMANHO_MINIMO_TRECHO or not alvo:
        return False
    inicio = colapsado.find(procurado)
    while inicio >= 0:
        janela = colapsado[
            max(0, inicio - DISTANCIA_MAXIMA_DO_NUMERO) : inicio
            + len(procurado)
            + DISTANCIA_MAXIMA_DO_NUMERO
        ]
        if any(_so_digitos(m.group()) == alvo for m in _NUMERO_NO_TEXTO.finditer(janela)):
            return True
        inicio = colapsado.find(procurado, inicio + 1)
    return False


_OCUPADO = re.compile(r"\bocupad")
_DESOCUPADO = re.compile(r"desocupad|\bvag[oa]\b|\blivre\b")


def ocupacao_confere(ocupacao: Ocupacao, trecho: str) -> bool:
    """O trecho diz mesmo o que o modelo afirma? "Ocupado" precisa da palavra (e não de
    "desocupado"); "desocupado" precisa de "desocupado", "vago" ou "livre"."""
    colapsado = _colapsar(trecho)
    if ocupacao is Ocupacao.OCUPADO:
        return bool(_OCUPADO.search(colapsado)) and "desocupad" not in colapsado
    return _DESOCUPADO.search(colapsado) is not None


# O modelo lê do edital só as janelas em volta do número do imóvel (um edital de muitos lotes
# não cabe no contexto e confunde o modelo).
JANELA_DO_EDITAL = 3000
_SEPARADOR_DE_RECORTES = "\n\n[...]\n\n"


def recortar_edital(texto: str, numero: str) -> str | None:
    """As janelas de `JANELA_DO_EDITAL` caracteres antes e depois de cada ocorrência do número
    do imóvel (só os dígitos, sem zeros à esquerda, como em `numero_perto_do_trecho`), unidas
    quando se encostam, na ordem do texto; None se o número não aparece."""
    alvo = _so_digitos(numero)
    if not alvo:
        return None
    janelas: list[list[int]] = []
    for achado in _NUMERO_NO_TEXTO.finditer(texto):
        if _so_digitos(achado.group()) != alvo:
            continue
        inicio = max(0, achado.start() - JANELA_DO_EDITAL)
        fim = min(len(texto), achado.end() + JANELA_DO_EDITAL)
        if janelas and inicio <= janelas[-1][1]:
            janelas[-1][1] = max(janelas[-1][1], fim)
        else:
            janelas.append([inicio, fim])
    if not janelas:
        return None
    return _SEPARADOR_DE_RECORTES.join(texto[inicio:fim] for inicio, fim in janelas)


def problema_do_edital(analise: AnaliseEdital, texto: str, numero: str) -> str | None:
    """Por que a ocupação lida no edital não pode ser verificada; None se o trecho existe no
    texto (anonimizado, se o modelo leu assim), diz o que o modelo afirma e fica perto do número
    do imóvel. Sem ocupação, nada a conferir."""
    if analise.ocupacao is None:
        return None
    texto = texto_conferido(texto, analise.anonimizado, numero)
    if analise.trecho is None or not trecho_confere(analise.trecho, texto):
        return "trecho não encontrado no texto do edital"
    if not ocupacao_confere(analise.ocupacao, analise.trecho):
        return _NOTA_OCUPACAO_NAO_CONFERE
    if not numero_perto_do_trecho(analise.trecho, texto, numero):
        return _NOTA_SEM_LIGACAO
    return None


def achados_do_edital(analise: AnaliseEdital, texto: str, numero: str) -> tuple[Achado, ...]:
    if analise.ocupacao is None:
        return ()
    nota = problema_do_edital(analise, texto, numero)
    if nota is None:
        resultado = (
            ResultadoRegra.ACHOU if analise.ocupacao == Ocupacao.OCUPADO else ResultadoRegra.PASSOU
        )
        return (Achado(Regra.OCUPADO, resultado, Fonte.EDITAL_IA, _NOTA_CONFIRA_EDITAL),)
    return (Achado(Regra.OCUPADO, ResultadoRegra.NAO_VERIFICADO, Fonte.EDITAL_IA, nota),)


def achados_ia_que_contam(
    achados_ia: Sequence[Achado], anotacao_ocupacao: Achado | None
) -> tuple[Achado, ...]:
    """O que a leitura por IA põe na decisão do estado (o detalhe mostra tudo, por fonte).

    Na ocupação, a anotação do usuário decide contra qualquer leitura por IA (ele leu o edital ou
    foi ver); sem anotação, um "não verificado" da IA não rebaixa o estado: vira só a nota no
    detalhe e a pendência "ocupação: confira". Os outros achados da IA contam todos (um ônus
    que não deu para verificar não pode passar).
    """

    def conta(achado: Achado) -> bool:
        if achado.regra is not Regra.OCUPADO or achado.fonte is not Fonte.EDITAL_IA:
            return True
        return anotacao_ocupacao is None and achado.resultado is not ResultadoRegra.NAO_VERIFICADO

    return tuple(a for a in achados_ia if conta(a))
