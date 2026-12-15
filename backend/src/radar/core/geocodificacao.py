"""Acha o ponto de um endereço da Caixa entre os endereços do CNEFE (spec da localização, 6.3).

Tudo aqui é puro: a lista de candidatos vem do banco, e a distância é calculada com a fórmula de
haversine, sem biblioteca de geometria.
"""

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from radar.core.localizacao import Ponto, PrecisaoEndereco
from radar.core.texto import normalizar_texto

RAIO_MAXIMO_M = 300
DIFERENCA_VIZINHO = 100
_RAIO_TERRA_M = 6_371_000

_TIPOS: Mapping[str, str] = MappingProxyType(
    {
        "av": "avenida",
        "r": "rua",
        "rod": "rodovia",
        "est": "estrada",
        "tv": "travessa",
        "trav": "travessa",
        "al": "alameda",
        "pc": "praca",
        "pca": "praca",
        "lg": "largo",
        "bc": "beco",
    }
)
_TITULOS: Mapping[str, str] = MappingProxyType(
    {
        "dr": "doutor",
        "cel": "coronel",
        "gen": "general",
        "gal": "general",
        "mal": "marechal",
        "prof": "professor",
        "sto": "santo",
        "sta": "santa",
        "sen": "senador",
        "dep": "deputado",
        "pres": "presidente",
        "eng": "engenheiro",
        "ver": "vereador",
        "pe": "padre",
        "cap": "capitao",
        "ten": "tenente",
        "maj": "major",
        "des": "desembargador",
        "min": "ministro",
    }
)
_NUMERO = re.compile(r"^n[o]?\s*\.?\s*(\d+)")
_SEM_NUMERO = re.compile(r"^(n[o]?\s*\.?\s*)?s\s*/?\s*n\b")


def _chave(texto: str) -> str:
    sem_apostrofo = re.sub(r"['’`´]", "", normalizar_texto(texto))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", sem_apostrofo).split())


def chave_cidade(nome: str) -> str:
    """Nome de cidade comparável: sem acento, caixa, apóstrofo nem o " - UF" do IBGE."""
    sem_apostrofo = re.sub(r"\s*['’`´]\s*", "", normalizar_texto(nome))
    return _chave(re.sub(r"\s+-\s*[a-z]{2}\s*$", "", sem_apostrofo))


def chave_logradouro(texto: str) -> str:
    """Nome de rua comparável, com o tipo e os títulos abreviados escritos por inteiro."""
    tokens = _chave(texto).split()
    if not tokens:
        return ""
    primeiro = _TIPOS.get(tokens[0], tokens[0])
    return " ".join([primeiro, *(_TITULOS.get(t, t) for t in tokens[1:])])


@dataclass(frozen=True)
class EnderecoLido:
    logradouro: str
    numero: int | None


def ler_endereco(texto: str) -> EnderecoLido | None:
    """Logradouro e número de um endereço do CSV da Caixa; os complementos ficam de fora."""
    partes = [p.strip() for p in texto.split(",")]
    logradouro = chave_logradouro(partes[0]) if partes else ""
    if not logradouro:
        return None
    numero: int | None = None
    for parte in partes[1:]:
        normalizada = normalizar_texto(parte)
        if _SEM_NUMERO.match(normalizada):
            break
        achado = _NUMERO.match(normalizada)
        if achado:
            numero = int(achado.group(1)) or None
            break
    return EnderecoLido(logradouro, numero)


@dataclass(frozen=True)
class Candidato:
    numero: int | None
    localidade: str
    ponto: Ponto


def distancia_m(a: Ponto, b: Ponto) -> float:
    """Distância em linha reta (haversine), em metros."""
    lat1, lat2 = math.radians(a.lat), math.radians(b.lat)
    dlat = lat2 - lat1
    dlon = math.radians(b.lon - a.lon)
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * _RAIO_TERRA_M * math.asin(math.sqrt(h))


def _ponto_medio(candidatos: Sequence[Candidato]) -> Ponto | None:
    """Média dos pontos, se todos cabem num raio de 300 m dela; senão, `None`."""
    medio = Ponto(
        sum(c.ponto.lon for c in candidatos) / len(candidatos),
        sum(c.ponto.lat for c in candidatos) / len(candidatos),
    )
    if any(distancia_m(medio, c.ponto) > RAIO_MAXIMO_M for c in candidatos):
        return None
    return medio


def _resultado(
    precisao: PrecisaoEndereco, candidatos: Sequence[Candidato]
) -> tuple[PrecisaoEndereco, Ponto | None]:
    ponto = _ponto_medio(candidatos)
    if ponto is None:
        return PrecisaoEndereco.NAO_ACHADO, None
    return precisao, ponto


def escolher_ponto(
    numero: int | None, bairro: str, candidatos: Sequence[Candidato]
) -> tuple[PrecisaoEndereco, Ponto | None]:
    """Número exato, número vizinho (mesma paridade, até 100) ou a rua inteira.

    Busca entre os endereços do bairro do CSV; se nenhum é do bairro, na cidade inteira. Os
    pontos usados precisam caber em 300 m, senão o endereço fica "não achado": uma rua com o
    mesmo nome em dois lugares da cidade nunca vira um ponto no lugar errado.
    """
    no_bairro = [c for c in candidatos if c.localidade == chave_cidade(bairro)]
    grupo = no_bairro or list(candidatos)
    if not grupo:
        return PrecisaoEndereco.NAO_ACHADO, None
    if numero is not None:
        exatos = [c for c in grupo if c.numero == numero]
        if exatos:
            return _resultado(PrecisaoEndereco.NUMERO, exatos)
        vizinhos = [
            c
            for c in grupo
            if c.numero is not None
            and c.numero % 2 == numero % 2
            and abs(c.numero - numero) <= DIFERENCA_VIZINHO
        ]
        if vizinhos:
            perto = min(vizinhos, key=lambda c: (abs((c.numero or 0) - numero), c.numero))
            escolhidos = [c for c in vizinhos if c.numero == perto.numero]
            return _resultado(PrecisaoEndereco.NUMERO_VIZINHO, escolhidos)
    return _resultado(PrecisaoEndereco.RUA, grupo)
