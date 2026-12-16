"""Geocodificador Nominatim (OpenStreetMap): acha o ponto de um endereço.

Segue a política de uso do serviço público: no máximo 1 consulta por segundo (aqui, 1,1 s entre
consultas), o User-Agent do projeto (sem e-mail nem dado pessoal) e cache no banco, que fica em
`servicos/localizacao.py`. A URL vem de `RADAR_NOMINATIM_URL`, para trocar por um Nominatim
próprio. A decisão da precisão é pura, em `core/geocodificacao.py`.
"""

import time
from collections.abc import Callable
from typing import Any

import httpx

from radar.adapters.download_caixa import USER_AGENT
from radar.core.geocodificacao import ResultadoGeocoder, chave_cidade
from radar.core.localizacao import Ponto
from radar.core.municipios import NOMES_UF

URL_PADRAO = "https://nominatim.openstreetmap.org"
INTERVALO_S = 1.1
LIMITE_RESULTADOS = 5
_CAMPOS_CIDADE = ("city", "town", "village", "municipality")
_CAMPOS_BAIRRO = ("suburb", "neighbourhood", "quarter", "city_district")


class GeocoderFalhou(Exception):
    """O Nominatim não respondeu ou recusou; a mensagem já é para o usuário."""


def criar_cliente_nominatim(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=30.0, transport=transport)


def _texto(valor: Any) -> str:
    return valor if isinstance(valor, str) else ""


def _resultado(item: dict[str, Any]) -> ResultadoGeocoder:
    endereco = item.get("address") or {}
    iso = _texto(endereco.get("ISO3166-2-lvl4"))
    return ResultadoGeocoder(
        Ponto(float(item["lon"]), float(item["lat"])),
        item.get("category") == "highway",
        _texto(endereco.get("house_number")) or None,
        tuple(
            dict.fromkeys(
                chave_cidade(_texto(endereco.get(c))) for c in _CAMPOS_CIDADE if endereco.get(c)
            )
        ),
        iso.removeprefix("BR-") if iso.startswith("BR-") else None,
        tuple(chave_cidade(_texto(endereco.get(c))) for c in _CAMPOS_BAIRRO if endereco.get(c)),
    )


class Nominatim:
    """Consulta estruturada, uma por vez, com o intervalo mínimo entre elas."""

    def __init__(
        self,
        cliente: httpx.Client,
        url: str = URL_PADRAO,
        intervalo_s: float = INTERVALO_S,
        dormir: Callable[[float], None] = time.sleep,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self.cliente, self.url = cliente, url.rstrip("/")
        self.intervalo_s, self.dormir, self.relogio = intervalo_s, dormir, relogio
        self._ultima: float | None = None

    def __enter__(self) -> "Nominatim":
        return self

    def __exit__(self, *_: object) -> None:
        self.cliente.close()

    def _esperar(self) -> None:
        if self._ultima is not None:
            falta = self.intervalo_s - (self.relogio() - self._ultima)
            if falta > 0:
                self.dormir(falta)
        self._ultima = self.relogio()

    def buscar(
        self, numero: int | None, logradouro: str, cidade: str, uf: str
    ) -> list[ResultadoGeocoder]:
        rua = f"{numero} {logradouro}" if numero is not None else logradouro
        parametros = {
            "street": rua,
            "city": cidade,
            "state": NOMES_UF.get(uf.upper(), uf),
            "country": "Brasil",
            "format": "jsonv2",
            "addressdetails": "1",
            "limit": str(LIMITE_RESULTADOS),
        }
        self._esperar()
        try:
            resposta = self.cliente.get(f"{self.url}/search", params=parametros)
        except httpx.HTTPError as erro:
            raise GeocoderFalhou(f"o Nominatim não respondeu: {erro}") from erro
        if resposta.status_code != 200:
            raise GeocoderFalhou(f"o Nominatim respondeu {resposta.status_code}")
        try:
            dados = resposta.json()
            if not isinstance(dados, list):
                raise ValueError("a resposta não é uma lista")
            return [_resultado(item) for item in dados]
        except (ValueError, KeyError, TypeError) as erro:
            raise GeocoderFalhou(f"resposta inesperada do Nominatim: {erro}") from erro
