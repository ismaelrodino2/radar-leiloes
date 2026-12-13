import re
from dataclasses import dataclass


@dataclass(frozen=True)
class TextoAnonimo:
    texto: str
    substituicoes: int


# O OCR espalha espaços, pontos e quebras de linha entre os grupos de dígitos; por isso as
# separações são folgadas.
_CNPJ = re.compile(
    r"(?<!\d)\d{2}[.\s]{0,2}\d{3}[.\s]{0,2}\d{3}[/.\s]{0,2}\d{4}[-.\s]{0,2}\d{2}(?!\d)"
)
_CPF = re.compile(r"(?<!\d)\d{3}[.\s]{0,2}\d{3}[.\s]{0,2}\d{3}[-.\s]{0,2}\d{2}(?!\d)")
_RG = re.compile(r"((?i:\bRG|identidade)[\s:nº°o.]*)(\d[\d.\-]{4,}[\dxX]?)")

_MAIUSCULA = "A-ZÀ-ÖØ-Þ"
# Palavra de nome: começa em maiúscula (TUDO MAIÚSCULO ou Inicial Maiúscula), com apóstrofo
# (D'AVILA) ou hífen (SÁ-FILHO). Código de ato como "AV-7" não é nome.
_PALAVRA = rf"[{_MAIUSCULA}][\w'’]+(?:-[{_MAIUSCULA}][\w'’]+)*(?![\w-])"
# Uma quebra de linha simples pode separar as palavras (o OCR quebra no meio do nome), mas uma
# linha em branco não: ali começa outro ato.
_ESPACO = r"(?:[ \t]+|[ \t]*\r?\n[ \t]*)"
_LIGACAO = rf"(?:(?i:de|da|do|dos|das|e){_ESPACO})"
_NOME_COMPLETO = rf"{_PALAVRA}(?:{_ESPACO}{_LIGACAO}*{_PALAVRA})*"
# Feminino e plural escritos à parte: "proprietário(a)", "devedor(es)", "herdeiro(s)".
_FLEXAO = r"(?:\([ao]\))?(?:s|es|\(s\)|\(es\))?"
_MARCADORES_SIMPLES = (
    r"proprietári[oa]",
    r"outorgad[oa]",
    r"executad[oa]",
    r"cessionári[oa]",
    r"donatári[oa]",
    r"herdeir[oa]",
    r"usufrutuári[oa]",
    r"requerid[oa]",
    r"devedora?",
    r"credora?",
    r"vendedora?",
    r"compradora?",
    r"doadora?",
    r"adquirente",
    r"outorgante",
    r"exequente",
    r"fiduciante",
    r"transmitente",
    r"cedente",
    r"inventariante",
    r"requerente",
    r"c[oô]njuge",
    r"esposa",
    r"marido",
)
# Os de várias palavras vêm antes: "DEVEDOR FIDUCIANTE: FULANO" não pode parar em "DEVEDOR"
# (FIDUCIANTE, em maiúsculas, viraria o nome e FULANO escaparia).
_MARCADORES_COMPOSTOS = (
    rf"devedor(?:a|es|as)?{_FLEXAO}\s+fiduciante{_FLEXAO}",
    rf"credor(?:a|es|as)?{_FLEXAO}\s+fiduciári[oa]{_FLEXAO}",
    r"casad[oa]s?\s+com",
    r"filh[oa]s?\s+de",
    r"esp[oó]lio\s+de",
    r"em\s+favor\s+de",
)
_MARCADOR = (
    r"\b(?i:"
    + "|".join((*_MARCADORES_COMPOSTOS, *(m + _FLEXAO for m in _MARCADORES_SIMPLES)))
    + r")(?!\w)"
)
_NOME = re.compile(rf"({_MARCADOR}\s*[:,]?\s*){_NOME_COMPLETO}")


def anonimizar(texto: str) -> TextoAnonimo:
    """Troca CPF, CNPJ, RG e os nomes que vêm logo depois de marcadores conhecidos
    ("proprietário", "adquirente", "casado com", "em favor de"...) por rótulos.

    Nome solto, sem marcador antes, não é trocado.
    """
    total = 0
    for padrao, troca in (
        (_CNPJ, "[CNPJ]"),
        (_CPF, "[CPF]"),
        (_RG, r"\1[RG]"),
        (_NOME, r"\1[NOME]"),
    ):
        texto, n = padrao.subn(troca, texto)
        total += n
    return TextoAnonimo(texto, total)


def contem_dado_pessoal(texto: str) -> bool:
    """Sobrou algum CPF ou CNPJ (com ou sem pontuação)? Última checagem antes de o texto sair."""
    return _CNPJ.search(texto) is not None or _CPF.search(texto) is not None
