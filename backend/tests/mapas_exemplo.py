"""Um pedaço de mapa inventado, perto de lon -51,2 e lat -30,0, para os testes de banco.

Nada aqui é dado real: os municípios, as ruas e as geometrias são inventados.

- `PONTO` fica no setor A (urbano, renda 1.400; a mediana da cidade é 2.000, então 0,7),
  dentro da mancha de enchente e a 0,0008° (89 m) ao sul de uma favela.
- Perto dele há 2 lojas e 1 shopping (peso 10) a menos de 1 km, e mais uma loja a 2 km, fora dos
  setores (não entra: o comércio de cada estado é o que cai nos setores dele).
- `PONTO_SEM_ENCHENTE` fica no setor B, fora da área coberta pelo mapa da enchente.
"""

import json
import struct
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import Engine

from radar.adapters.mapas.carga import (
    NOMES_FONTES,
    UF_ENCHENTE,
    carregar_comercio,
    carregar_enchente,
    carregar_favelas,
    carregar_municipios,
    carregar_renda_setores,
    carregar_setores,
    registrar_fonte,
)
from radar.adapters.nominatim import GeocoderFalhou
from radar.core.geocodificacao import ResultadoGeocoder, chave_cidade
from radar.core.localizacao import Ponto

PONTO = Ponto(-51.2, -30.0)
PONTO_SEM_ENCHENTE = Ponto(-50.99, -30.0)
MUNICIPIO = "4300001"
CIDADE = "CIDADE INVENTADA"
CARREGADO_EM = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


def _quadrado(lon1: float, lat1: float, lon2: float, lat2: float) -> str:
    return f'"POLYGON(({lon1} {lat1},{lon1} {lat2},{lon2} {lat2},{lon2} {lat1},{lon1} {lat1}))"'


def _agregado(caminho: Path, series: Sequence[tuple[str, str, str]]) -> Path:
    dados = [
        {
            "resultados": [
                {
                    "series": [
                        {"localidade": {"id": codigo, "nome": nome}, "serie": {"2022": valor}}
                        for codigo, nome, valor in series
                    ]
                }
            ]
        }
    ]
    caminho.write_text(json.dumps(dados), encoding="utf-8")
    return caminho


def carregar_exemplo(engine: Engine, pasta: Path, sem: Sequence[str] = ()) -> None:
    """Carrega o mapa inventado; as fontes em `sem` ficam de fora de `mapas.fontes`."""
    setores = pasta / "setores.csv"
    setores.write_text(
        "WKT,codigo,municipio,situacao\n"
        f"{_quadrado(-51.21, -30.01, -51.19, -29.99)},430000000000001,{MUNICIPIO},Urbana\n"
        f"{_quadrado(-51.00, -30.01, -50.98, -29.99)},430000000000002,{MUNICIPIO},Urbana\n"
        f"{_quadrado(-51.40, -30.01, -51.38, -29.99)},430000000000003,{MUNICIPIO},Rural\n",
        encoding="utf-8",
    )
    favelas = pasta / "favelas.csv"
    favelas.write_text(f"WKT\n{_quadrado(-51.201, -29.9992, -51.199, -29.998)}\n", encoding="utf-8")
    manchas = pasta / "manchas.csv"
    manchas.write_text(f"WKT\n{_quadrado(-51.205, -30.005, -51.195, -29.995)}\n", encoding="utf-8")
    cobertura = pasta / "cobertura.csv"
    cobertura.write_text(f"WKT\n{_quadrado(-51.3, -30.1, -51.1, -29.9)}\n", encoding="utf-8")
    comercio = pasta / "comercio.csv"
    comercio.write_text(
        "WKT,shop,amenity,leisure\n"
        '"POINT (-51.2 -29.997)",bakery,,\n'
        '"POINT (-51.2 -30.004)",,pharmacy,\n'
        '"POINT (-51.195 -30.0)",mall,,\n'
        '"POINT (-51.2 -30.018)",bakery,,\n',
        encoding="utf-8",
    )
    crescimento = _agregado(
        pasta / "crescimento.json",
        [
            ("43", "Rio Grande do Sul", "0.15"),
            (MUNICIPIO, "Cidade Inventada - RS", "1.20"),
            ("4300002", "Sant'Ana do Inventado - RS", "-0.40"),
        ],
    )
    ocasional = _agregado(
        pasta / "ocasional.json",
        [(MUNICIPIO, "Cidade Inventada - RS", "25.5"), ("4300002", "Sant'Ana do Inventado", "3")],
    )
    with engine.begin() as c:
        carregar_municipios(
            c,
            "RS",
            crescimento,
            ocasional,
            [(MUNICIPIO, Decimal(3000)), ("4300002", Decimal(1000))],
        )
        carregar_setores(c, "RS", setores)
        carregar_renda_setores(
            c,
            "RS",
            [
                ("430000000000001", Decimal(1400)),
                ("430000000000002", Decimal(2000)),
                ("430000000000003", Decimal(2600)),
            ],
        )
        carregar_favelas(c, "RS", [favelas])
        carregar_enchente(c, manchas, cobertura)
        carregar_comercio(c, "RS", [comercio])
        for nome in NOMES_FONTES:
            if nome not in sem:
                uf = UF_ENCHENTE if nome == "enchente" else "RS"
                registrar_fonte(c, nome, uf, f"{nome}.csv", 1, CARREGADO_EM)


def wkb_quadrado(x: float, y: float) -> bytes:
    """Polígono de 0,01 grau em WKB (little endian), como o geobr grava."""
    pontos = [(x, y), (x, y + 0.01), (x + 0.01, y + 0.01), (x + 0.01, y), (x, y)]
    corpo = b"".join(struct.pack("<dd", *p) for p in pontos)
    return struct.pack("<BIII", 1, 3, 1, len(pontos)) + corpo


def _casa(numero: str, ponto: Ponto = PONTO, uf: str = "RS") -> ResultadoGeocoder:
    return ResultadoGeocoder(ponto, False, numero, (chave_cidade(CIDADE),), uf, ("centro",))


def _rua(ponto: Ponto = PONTO) -> ResultadoGeocoder:
    return ResultadoGeocoder(ponto, True, None, (chave_cidade(CIDADE),), "RS", ("centro",))


class GeocoderDuble:
    """Geocodificador dublê do mapa inventado: a casa 10 da rua das flores fica em `PONTO`, os
    outros números dela e a rua dos ipês dão só a rua; o resto não é achado."""

    def __init__(self, falhar: bool = False) -> None:
        self.consultas: list[tuple[int | None, str, str, str]] = []
        self.falhar = falhar

    def __enter__(self) -> "GeocoderDuble":
        return self

    def __exit__(self, *_: object) -> None:
        pass

    def buscar(
        self, numero: int | None, logradouro: str, cidade: str, uf: str
    ) -> list[ResultadoGeocoder]:
        self.consultas.append((numero, logradouro, cidade, uf))
        if self.falhar:
            raise GeocoderFalhou("o Nominatim respondeu 429")
        if logradouro == "rua das flores":
            return [_casa(str(numero))] if numero == 10 else [_rua()]
        if logradouro == "rua dos ipes":
            return [_rua()]
        return []
