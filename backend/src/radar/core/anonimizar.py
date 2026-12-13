import re
from dataclasses import dataclass


@dataclass(frozen=True)
class TextoAnonimo:
    texto: str
    substituicoes: int


_CNPJ = re.compile(r"(?<!\d)\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}(?!\d)")
_CPF = re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")
_RG = re.compile(r"((?i:\bRG|identidade)[\s:nº°o.]*)(\d[\d.\-]{4,}[\dxX]?)")

_LETRA_MAIUSCULA = "A-ZÀ-ÖØ-Þ"
# Palavra toda em maiúsculas (2+ letras) que não é código de ato como "AV-7".
_PALAVRA = rf"[{_LETRA_MAIUSCULA}]{{2,}}(?![\w-])"
_MARCADOR = (
    r"\b(?i:proprietári[oa]s?|adquirente|outorgante|outorgad[oa]|devedor[a]?|credor[a]?"
    r"|vendedor[a]?|comprador[a]?|casad[oa]\s+com|filh[oa]\s+de|esp[oó]lio\s+de)"
)
# O espaço pode ser quebra de linha: o OCR quebra linhas no meio do nome.
_NOME = re.compile(rf"({_MARCADOR}[:,]?\s+){_PALAVRA}(?:\s+{_PALAVRA})+")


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
