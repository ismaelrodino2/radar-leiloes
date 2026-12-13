"""Lê do texto de um edital as datas do 1º e do 2º leilão, o site do leilão e o leiloeiro.

Os padrões foram escritos olhando o texto que o `pypdf` extrai de um edital real de Leilão SFI:
o mesmo dado aparece mais de uma vez (no quadro de resumo, na seção de local e datas e numa
frase de fechamento), com rótulos como "1º LEILÃO" ou "Site do Leiloeiro:", datas em dd/mm/aaaa
ou por extenso e horários como "10:00h".

A regra de ouro é nunca chutar: um campo só é preenchido quando o texto o traz claramente, e
todas as vezes que ele aparece concordam. Se duas passagens discordam, o campo fica `None`.
Uma data sem horário também fica `None`: sem a hora não dá para saber quando o leilão acaba, e
meia-noite faria o radar dar o leilão por encerrado antes de ele acontecer. O site fica como o
edital escreve (com ou sem `https://`), sem completar o endereço.
"""

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from radar.core.texto import normalizar_texto

FUSO = ZoneInfo("America/Sao_Paulo")

_ESPACO = r"[^\S\n]"  # espaço em branco que não quebra a linha

_MESES = {
    "janeiro": 1,
    "fevereiro": 2,
    "marco": 3,
    "abril": 4,
    "maio": 5,
    "junho": 6,
    "julho": 7,
    "agosto": 8,
    "setembro": 9,
    "outubro": 10,
    "novembro": 11,
    "dezembro": 12,
}

# "1º LEILÃO", "2° Leilão", "1o leilão"; depois, até uma quebra de linha sem nenhum dígito, a data
# (dd/mm/aaaa ou "dd de mês de aaaa") e, logo em seguida, o horário opcional ("10:00h", "10h30",
# "9h", "14:00 horas").
_DATA_DO_LEILAO = re.compile(
    rf"(?<![\d.,])(?P<n>[12]){_ESPACO}*[º°o]?{_ESPACO}*leil[aã]o\b"
    r"[^\d\n]{0,60}(?:\n[^\d\n]{0,60})?"
    rf"(?<!\d)(?P<dia>\d{{1,2}})(?:/(?P<mes>\d{{1,2}})/"
    rf"|{_ESPACO}+de{_ESPACO}+(?P<mes_nome>[^\W\d_]+){_ESPACO}+de{_ESPACO}+)(?P<ano>\d{{4}})(?!\d)"
    r"(?:[^\d\n]{0,15}?"
    rf"(?:(?P<hora>\d{{1,2}}){_ESPACO}*[:h]{_ESPACO}*(?P<minuto>\d{{2}})(?!\d)"
    rf"|(?P<hora_cheia>\d{{1,2}}){_ESPACO}*(?:horas|h)\b))?",
    re.IGNORECASE,
)

_URL = r"(?<![@\w.\-/])(?P<url>(?:https?://)?(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/\S*)?)"

# Um endereço logo depois de um rótulo que fala do site do leiloeiro ou do local da sessão do
# leilão, na mesma linha.
_SITE = re.compile(
    rf"(?:site{_ESPACO}+do{_ESPACO}+leiloeir[oa]"
    rf"|local{_ESPACO}+da{_ESPACO}+sess[aã]o{_ESPACO}+do{_ESPACO}+leil[aã]o)"
    rf"[^\n]{{0,40}}?{_URL}",
    re.IGNORECASE,
)

# "LEILOEIRO(A) OFICIAL: <nome>" ou "Leiloeira Oficial: <nome>", até o fim da linha.
_LEILOEIRO = re.compile(
    rf"leiloeir[oa](?:{_ESPACO}*\([ao]\))?{_ESPACO}+oficial{_ESPACO}*:{_ESPACO}*(?P<nome>[^\n]*)",
    re.IGNORECASE,
)
_NOME = re.compile(r"[^\W\d_]+(?:[ .'-]+[^\W\d_]+)*\.?")


@dataclass(frozen=True)
class DadosEdital:
    data_1o_leilao: datetime | None
    data_2o_leilao: datetime | None
    site_leilao: str | None
    leiloeiro: str | None

    def para_json(self) -> dict[str, Any]:
        """Forma guardada no banco: datas em texto ISO (com o fuso)."""
        return {
            "data_1o_leilao": _iso(self.data_1o_leilao),
            "data_2o_leilao": _iso(self.data_2o_leilao),
            "site_leilao": self.site_leilao,
            "leiloeiro": self.leiloeiro,
        }

    @classmethod
    def de_json(cls, guardado: dict[str, Any]) -> "DadosEdital":
        return cls(
            _de_iso(guardado.get("data_1o_leilao")),
            _de_iso(guardado.get("data_2o_leilao")),
            guardado.get("site_leilao"),
            guardado.get("leiloeiro"),
        )


def ler_edital(texto: str) -> DadosEdital:
    datas: dict[str, list[datetime]] = {"1": [], "2": []}
    for achado in _DATA_DO_LEILAO.finditer(texto):
        data = _data_hora(achado)
        if data is not None:
            datas[achado["n"]].append(data)

    sites = [m["url"].rstrip(".,;:)") for m in _SITE.finditer(texto)]
    nomes = [n for n in (_limpar_nome(m["nome"]) for m in _LEILOEIRO.finditer(texto)) if n]

    return DadosEdital(
        data_1o_leilao=_unico(datas["1"], lambda d: d),
        data_2o_leilao=_unico(datas["2"], lambda d: d),
        site_leilao=_unico(sites, _chave_site),
        leiloeiro=_unico(nomes, lambda n: " ".join(n.casefold().split())),
    )


def leilao_encerrado(dados: DadosEdital, agora: datetime) -> bool:
    """As duas datas estão no edital e já passaram; sem uma delas, nunca."""
    if dados.data_1o_leilao is None or dados.data_2o_leilao is None:
        return False
    return max(dados.data_1o_leilao, dados.data_2o_leilao) < agora


def _data_hora(achado: re.Match[str]) -> datetime | None:
    if achado["hora"] is not None:
        hora, minuto = int(achado["hora"]), int(achado["minuto"])
    elif achado["hora_cheia"] is not None:
        hora, minuto = int(achado["hora_cheia"]), 0
    else:
        return None  # data sem horário: não dá para saber quando o leilão acaba
    if achado["mes"] is not None:
        mes: int | None = int(achado["mes"])
    else:
        mes = _MESES.get(normalizar_texto(achado["mes_nome"]))
    if mes is None:
        return None
    try:
        return datetime(int(achado["ano"]), mes, int(achado["dia"]), hora, minuto, tzinfo=FUSO)
    except ValueError:
        return None  # dia, mês, hora ou minuto que não existe


def _chave_site(site: str) -> str:
    chave = site.casefold().removeprefix("https://").removeprefix("http://")
    return chave.removeprefix("www.").rstrip("/")


def _limpar_nome(bruto: str) -> str | None:
    nome = " ".join(bruto.split()).rstrip(" ,;")
    if len(nome) > 100 or not _NOME.fullmatch(nome):
        return None
    return nome


def _unico[T](valores: Iterable[T], chave: Callable[[T], object]) -> T | None:
    """O primeiro valor, se todos concordam pela chave; nenhum valor ou discordância → None."""
    lista = list(valores)
    if not lista or len({chave(v) for v in lista}) > 1:
        return None
    return lista[0]


def _iso(momento: datetime | None) -> str | None:
    return momento.isoformat() if momento is not None else None


def _de_iso(texto: str | None) -> datetime | None:
    return datetime.fromisoformat(texto).astimezone(FUSO) if texto is not None else None
