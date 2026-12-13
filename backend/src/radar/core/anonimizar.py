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
# "CI nº" (carteira de identidade) também é RG; o OCR costuma ler "Cl".
_RG = re.compile(
    r"((?i:\bRG|identidade|\bC\.?[IL1]\.?(?=[\s:nº°]))[\s:nº°o.]*)(\d[\d.\-]{4,}[\dxX]?)"
)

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
    # "Oficial do Registro de Imóveis: FULANO" (o OCR troca letras no meio: "Ilóveis").
    r"oficial[^:\n]{0,40}(?=:)",
    r"em\s+nome\s+de",
    r"representad[oa]s?\s+por",
    r"dra?\.",
)
_MARCADOR = (
    r"\b(?i:"
    + "|".join((*_MARCADORES_COMPOSTOS, *(m + _FLEXAO for m in _MARCADORES_SIMPLES)))
    + r")(?!\w)"
)
_NOME = re.compile(rf"({_MARCADOR}\s*[:,]?\s*){_NOME_COMPLETO}")
# Nome sem palavra-marca antes, mas seguido da qualificação da pessoa: "VENDEU ... para
# FULANO DE TAL, brasileiro, solteiro" ou "PENHOROU ... de FULANO DE TAL, CPF nº".
_QUALIFICACAO = (
    r"(?i:brasileir[oa]s?|estrangeir[oa]s?|solteir[oa]s?|casad[oa]s?|divorciad[oa]s?"
    r"|separad[oa]s?|vi[uú]v[oa]s?|maior(?:es)?|menor(?:es)?|c\.?p\.?f|inscrit[oa]s?"
    r"|portador(?:a|es)?|nascid[oa]s?|natural|residentes?|domiciliad[oa]s?|rg|oab|c\.?[il1]\.?)(?!\w)"
)
# "FULANO - Oficial Registrador", "FULANO - Escrevente Autorizada": quem assina a certidão.
_PAPEL = r"(?i:oficial|registrador|escrevente|tabeli|substitut|ju[ií]za?)"
_NOME_QUALIFICADO = re.compile(
    rf"(?<![\w-]){_NOME_COMPLETO}(?=[ \t]*,\s*{_QUALIFICACAO}|[ \t]*[-–—][ \t]*{_PAPEL})"
)

# Última rede, mais folgada que as regras acima: qualquer sequência de 11 a 14 dígitos com até 3
# separadores entre eles (um CPF ou CNPJ que o OCR leu com vírgula, barra ou espaço a mais), ou
# dígitos logo depois da palavra CPF ou CNPJ. É a checagem que segura o envio para fora.
_SEPARADOR_FOLGADO = r"[\s.,/\-]{0,3}"
_DIGITOS_SOLTOS = re.compile(rf"(?<!\d)\d(?:{_SEPARADOR_FOLGADO}\d){{10,13}}(?!\d)")
_PALAVRA_CPF_CNPJ = r"(?i:\b(?:c\.?p\.?f|c\.?n\.?p\.?j)\b)\W{0,5}"
_DIGITOS_DEPOIS_DA_PALAVRA = re.compile(rf"{_PALAVRA_CPF_CNPJ}\d")
# Para mascarar, a sequência inteira (mesmo com mais de 14 dígitos), para não deixar pedaços.
_SEQUENCIA_LONGA = re.compile(rf"(?<!\d)\d(?:{_SEPARADOR_FOLGADO}\d){{10,}}")
_DEPOIS_DA_PALAVRA = re.compile(rf"({_PALAVRA_CPF_CNPJ})\d(?:{_SEPARADOR_FOLGADO}\d)*")


def _so_digitos(texto: str) -> str:
    return re.sub(r"\D", "", texto).lstrip("0")


def _e_o_numero(trecho: str, manter: str | None) -> bool:
    """O trecho é o número pedido (só os dígitos, sem zeros à esquerda)?"""
    alvo = _so_digitos(manter or "")
    return bool(alvo) and _so_digitos(trecho) == alvo


def anonimizar(texto: str, manter: str | None = None) -> TextoAnonimo:
    """Troca CPF, CNPJ, RG e os nomes que vêm logo depois de marcadores conhecidos
    ("proprietário", "adquirente", "casado com", "em favor de"...) por rótulos.

    Também troca o nome seguido da qualificação da pessoa ("FULANO, brasileiro", "FULANO, CPF").
    Nome solto, sem marcador antes nem qualificação depois, não é trocado. No fim, o que ainda
    parece CPF ou CNPJ (sequência de 11 ou mais dígitos, ou dígitos logo depois de "CPF" ou
    "CNPJ") vira [NUMERO]: mascarar demais é o lado seguro, e assim o texto anonimizado sempre
    passa em `contem_dado_pessoal`. Datas, atos (R-4) e números curtos ficam. `manter`: o número do
    imóvel na Caixa (não é dado pessoal; a conferência do edital precisa dele), que fica.
    """
    total = 0
    for padrao, troca in (
        (_CNPJ, "[CNPJ]"),
        (_CPF, "[CPF]"),
        (_RG, r"\1[RG]"),
        (_NOME, r"\1[NOME]"),
        (_NOME_QUALIFICADO, "[NOME]"),
    ):
        texto, n = padrao.subn(troca, texto)
        total += n

    def mascarar(achado: re.Match[str]) -> str:
        nonlocal total
        if _e_o_numero(achado.group(), manter):
            return achado.group()
        total += 1
        return "[NUMERO]"

    texto = _SEQUENCIA_LONGA.sub(mascarar, texto)
    texto, n = _DEPOIS_DA_PALAVRA.subn(r"\1[NUMERO]", texto)
    return TextoAnonimo(texto, total + n)


def contem_dado_pessoal(texto: str, manter: str | None = None) -> bool:
    """Ainda parece haver CPF ou CNPJ? Última checagem antes de o texto sair da máquina.

    Independente das regras de `anonimizar` e mais folgada que elas: qualquer sequência de 11 a
    14 dígitos com separadores soltos (menos o número `manter`, do imóvel), ou dígitos logo
    depois da palavra CPF ou CNPJ.
    """
    if any(not _e_o_numero(m.group(), manter) for m in _DIGITOS_SOLTOS.finditer(texto)):
        return True
    return _DIGITOS_DEPOIS_DA_PALAVRA.search(texto) is not None
