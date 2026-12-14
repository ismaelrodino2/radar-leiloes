import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from radar.core.imovel import Imovel, Modalidade
from radar.core.texto import normalizar_texto

_COLUNAS = 12
_MODALIDADES = (
    ("venda direta online", Modalidade.VENDA_DIRETA_ONLINE),
    ("venda online", Modalidade.VENDA_ONLINE),
    ("licitacao aberta", Modalidade.LICITACAO_ABERTA),
    ("leilao sfi", Modalidade.LEILAO_SFI),
)


class CsvInvalido(Exception):
    pass


@dataclass(frozen=True)
class LeituraCsv:
    imoveis: list[Imovel]
    ignoradas: int
    data_geracao: str | None
    uf: str | None = None


def ler_numero_br(texto: str) -> Decimal:
    limpo = texto.strip().replace(".", "").replace(",", ".")
    try:
        numero = Decimal(limpo)
    except InvalidOperation:
        raise ValueError(f"número inválido: {texto!r}") from None
    if not numero.is_finite():
        raise ValueError(f"número inválido: {texto!r}")
    return numero


def _ler_decimal(texto: str) -> Decimal:
    try:
        numero = Decimal(texto)
    except InvalidOperation:
        raise ValueError(f"número inválido: {texto!r}") from None
    if not numero.is_finite():
        raise ValueError(f"número inválido: {texto!r}")
    return numero


def modalidade_de_texto(texto: str) -> Modalidade:
    normalizado = normalizar_texto(texto)
    for prefixo, modalidade in _MODALIDADES:
        if normalizado.startswith(prefixo):
            return modalidade
    return Modalidade.DESCONHECIDA


def _cabecalho_valido(linha: list[str]) -> bool:
    return len(linha) == _COLUNAS and linha[1].strip() == "UF" and linha[2].strip() == "Cidade"


def _converter(campos: list[str]) -> Imovel:
    c = [campo.strip() for campo in campos]
    return Imovel(
        numero=c[0],
        uf=c[1],
        cidade=c[2],
        bairro=c[3],
        endereco=c[4],
        preco=ler_numero_br(c[5]),
        avaliacao=ler_numero_br(c[6]),
        desconto=_ler_decimal(c[7]),
        aceita_financiamento=c[8] == "Sim",
        descricao=c[9],
        modalidade=modalidade_de_texto(c[10]),
        link=c[11],
    )


def ler_csv_caixa(conteudo: bytes) -> LeituraCsv:
    texto = conteudo.decode("iso-8859-1").lstrip("\r\n")  # o CSV real começa com linha em branco
    linhas = list(csv.reader(texto.splitlines(), delimiter=";"))
    if len(linhas) < 2 or not _cabecalho_valido(linhas[1]):
        raise CsvInvalido("o arquivo não parece o CSV de imóveis da Caixa")

    titulo = linhas[0]
    data_geracao = titulo[3].strip() if len(titulo) > 3 and titulo[3].strip() else None

    imoveis: list[Imovel] = []
    ignoradas = 0
    for campos in linhas[3:]:
        if all(not campo.strip() for campo in campos):
            continue
        if len(campos) != _COLUNAS:
            ignoradas += 1
            continue
        try:
            imoveis.append(_converter(campos))
        except (ValueError, InvalidOperation):
            ignoradas += 1
    ufs = sorted({imovel.uf for imovel in imoveis})
    if len(ufs) > 1:
        raise CsvInvalido(f"o CSV tem mais de um estado: {', '.join(ufs)}")
    return LeituraCsv(
        imoveis=imoveis,
        ignoradas=ignoradas,
        data_geracao=data_geracao,
        uf=ufs[0] if ufs else None,
    )
