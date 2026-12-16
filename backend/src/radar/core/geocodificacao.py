"""Lê o endereço da Caixa e decide a precisão do ponto que o geocodificador devolveu.

Tudo aqui é puro: a consulta ao Nominatim fica no adapter (spec `2026-12-16-mapas-por-estado`).
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from radar.core.localizacao import Ponto, PrecisaoEndereco
from radar.core.texto import normalizar_texto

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
class ResultadoGeocoder:
    """Um resultado do geocodificador (Nominatim), já lido do JSON pelo adapter."""

    ponto: Ponto
    # O resultado é a rua (no OSM, `category` = `highway`), não um prédio nem um bairro.
    rua: bool
    # O `house_number` do resultado, como veio (pode ser "115;117" ou "10-20").
    numero_casa: str | None
    # As chaves (`chave_cidade`) de cidade, vila e município do endereço do resultado.
    cidades: tuple[str, ...]
    # Sigla da UF (de `ISO3166-2-lvl4`, "BR-RS"); `None` se não veio.
    uf: str | None
    # As chaves dos nomes de bairro do resultado.
    bairros: tuple[str, ...] = ()


def _tem_numero(numero: int | None, numero_casa: str | None) -> bool:
    if numero is None or not numero_casa:
        return False
    return numero in {int(n) for n in re.findall(r"\d+", numero_casa)}


def precisao_do_geocoder(
    numero: int | None,
    uf: str,
    cidade: str,
    bairro: str,
    resultados: Sequence[ResultadoGeocoder],
) -> tuple[PrecisaoEndereco, Ponto | None]:
    """Pelo número, pela rua ou não achado, entre os resultados da mesma UF e da mesma cidade.

    O número pedido no `house_number` é "pelo número"; uma rua é "pela rua" (a do bairro do
    imóvel primeiro); prédio com outro número, bairro ou cidade não valem. Nunca se inventa ponto.
    """
    validos = [r for r in resultados if r.uf == uf.upper() and chave_cidade(cidade) in r.cidades]
    casa = next((r for r in validos if _tem_numero(numero, r.numero_casa)), None)
    if casa is not None:
        return PrecisaoEndereco.NUMERO, casa.ponto
    ruas = [r for r in validos if r.rua]
    if not ruas:
        return PrecisaoEndereco.NAO_ACHADO, None
    no_bairro = next((r for r in ruas if chave_cidade(bairro) in r.bairros), ruas[0])
    return PrecisaoEndereco.RUA, no_bairro.ponto
