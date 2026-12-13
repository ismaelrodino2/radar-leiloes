import re
from dataclasses import dataclass


@dataclass(frozen=True)
class TextoAnonimo:
    texto: str
    substituicoes: int


# O OCR espalha espaços e pontos entre os grupos de dígitos; por isso as separações são folgadas.
_CNPJ = re.compile(
    r"(?<!\d)\d{2}[. \t]{0,2}\d{3}[. \t]{0,2}\d{3}[/. \t]{0,2}\d{4}[-. \t]{0,2}\d{2}(?!\d)"
)
_CPF = re.compile(r"(?<!\d)\d{3}[. \t]{0,2}\d{3}[. \t]{0,2}\d{3}[-. \t]{0,2}\d{2}(?!\d)")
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
_MARCADOR = (
    r"\b(?i:proprietári[oa]s?|adquirente|outorgante|outorgad[oa]|devedor(?:a)?|credor(?:a)?"
    r"|vendedor(?:a)?|comprador(?:a)?|casad[oa][ \t]+com|filh[oa][ \t]+de|esp[oó]lio[ \t]+de)"
    r"(?:\(a\))?"
)
_NOME = re.compile(rf"({_MARCADOR}[:,]?{_ESPACO}){_NOME_COMPLETO}")


def anonimizar(texto: str) -> TextoAnonimo:
    """Troca CPF, CNPJ, RG e nomes (depois de marcadores) por rótulos."""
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
