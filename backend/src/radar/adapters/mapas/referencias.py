"""Lugares de referência do usuário para calibrar a nota (`dados/localizacao/referencias.toml`)."""

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from radar.core.localizacao import Opiniao, Ponto


class ReferenciasInvalidas(Exception):
    """O arquivo de referências não tem o formato esperado; a mensagem já é para o usuário."""


@dataclass(frozen=True)
class Referencia:
    nome: str
    cidade: str
    bairro: str
    endereco: str
    opiniao: Opiniao
    ponto: Ponto | None


def _texto(lugar: dict[str, Any], nome: str, campo: str) -> str:
    valor = lugar.get(campo)
    if not isinstance(valor, str):
        raise ReferenciasInvalidas(f"{nome}: falta {campo} (texto)")
    return valor


def _referencia(n: int, lugar: dict[str, Any]) -> Referencia:
    nome = lugar.get("nome")
    if not isinstance(nome, str) or not nome:
        raise ReferenciasInvalidas(f"lugar {n}: falta nome")
    try:
        opiniao = Opiniao(str(lugar.get("opiniao")))
    except ValueError:
        raise ReferenciasInvalidas(f"opiniao de {nome} precisa ser bom, medio ou ruim") from None
    lat, lon = lugar.get("lat"), lugar.get("lon")
    if (lat is None) != (lon is None):
        raise ReferenciasInvalidas(f"{nome}: lat e lon vão juntos")
    if lat is not None and not (isinstance(lat, float | int) and isinstance(lon, float | int)):
        raise ReferenciasInvalidas(f"{nome}: lat e lon precisam ser números")
    return Referencia(
        nome,
        _texto(lugar, nome, "cidade"),
        _texto(lugar, nome, "bairro"),
        _texto(lugar, nome, "endereco"),
        opiniao,
        None if lat is None or lon is None else Ponto(float(lon), float(lat)),
    )


def ler_referencias(caminho: Path) -> list[Referencia]:
    try:
        dados = tomllib.loads(caminho.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ReferenciasInvalidas(
            f"não achei {caminho}. Copie backend/referencias.exemplo.toml para lá e ajuste."
        ) from None
    except tomllib.TOMLDecodeError as erro:
        raise ReferenciasInvalidas(f"TOML inválido em {caminho}: {erro}") from erro
    lugares = dados.get("lugar")
    if not isinstance(lugares, list) or not lugares:
        raise ReferenciasInvalidas(f"{caminho} não tem nenhum [[lugar]]")
    return [_referencia(n, lugar) for n, lugar in enumerate(lugares, start=1)]
