import json
import tomllib
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from radar.core.analise import TipoOnus
from radar.core.avaliacao_ia import ErroPreco, Rotulo


class RotulosInvalidos(Exception):
    """O rotulos.json não tem o formato esperado; a mensagem nomeia o item e o campo."""


def _opcional_bool(item: dict[str, Any], n: int, campo: str) -> bool | None:
    valor = item.get(campo)
    if valor is not None and not isinstance(valor, bool):
        raise RotulosInvalidos(f"item {n}: {campo} deve ser true, false ou null (veio {valor!r})")
    return valor


def _rotulo(n: int, item: object) -> Rotulo:
    if not isinstance(item, dict):
        raise RotulosInvalidos(f"item {n}: deve ser um objeto")
    arquivo = item.get("arquivo")
    if not isinstance(arquivo, str) or not arquivo:
        raise RotulosInvalidos(f"item {n}: arquivo deve ser um texto não vazio")
    lista = item.get("onus")
    if not isinstance(lista, list):
        raise RotulosInvalidos(f"item {n}: onus deve ser uma lista")
    onus: list[tuple[TipoOnus, bool]] = []
    for o in lista:
        try:
            tipo = TipoOnus(o["tipo"])
            cancelado = o["cancelado"]
        except (KeyError, TypeError, ValueError):
            raise RotulosInvalidos(
                f"item {n}: onus inválido {o!r} (use tipo e cancelado; "
                f"tipos: {', '.join(t.value for t in TipoOnus)})"
            ) from None
        if not isinstance(cancelado, bool):
            raise RotulosInvalidos(f"item {n}: onus {o!r}: cancelado deve ser true ou false")
        onus.append((tipo, cancelado))
    fracao = _opcional_bool(item, n, "fracao_ideal")
    bruta = item.get("data_certidao")
    data: date | None = None
    if bruta is not None:
        try:
            data = date.fromisoformat(bruta)
        except (TypeError, ValueError):
            raise RotulosInvalidos(
                f"item {n}: data_certidao deve ser AAAA-MM-DD ou null (veio {bruta!r})"
            ) from None
    return Rotulo(arquivo, tuple(sorted(onus)), fracao, data)


def carregar_rotulos(caminho: Path) -> list[Rotulo]:
    if not caminho.exists():
        raise RotulosInvalidos(f"arquivo de rótulos não encontrado: {caminho}")
    try:
        bruto = json.loads(caminho.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise RotulosInvalidos(f"{caminho}: JSON inválido ({e})") from e
    if not isinstance(bruto, list):
        raise RotulosInvalidos(f"{caminho}: deve ser uma lista de itens")
    return [_rotulo(n, item) for n, item in enumerate(bruto, start=1)]


def carregar_precos(caminho: Path) -> dict[str, tuple[Decimal, Decimal]]:
    """Lê `precos_modelos.toml`: uma tabela por modelo, com `entrada` e `saida` (US$/milhão)."""
    if not caminho.exists():
        raise ErroPreco(f"arquivo de preços não encontrado: {caminho}")
    try:
        bruto = tomllib.loads(caminho.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise ErroPreco(f"{caminho}: TOML inválido ({e})") from e
    precos: dict[str, tuple[Decimal, Decimal]] = {}
    for modelo, tabela in bruto.items():
        if not isinstance(tabela, dict):
            raise ErroPreco(f"{modelo}: deve ser uma tabela com entrada e saida")
        valores = []
        for campo in ("entrada", "saida"):
            valor = tabela.get(campo)
            try:
                if isinstance(valor, bool) or valor is None:
                    raise InvalidOperation
                numero = Decimal(str(valor))
                if not numero.is_finite() or numero < 0:
                    raise InvalidOperation
            except InvalidOperation:
                raise ErroPreco(
                    f"{modelo}: {campo} deve ser um número maior ou igual a zero (veio {valor!r})"
                ) from None
            valores.append(numero)
        precos[modelo] = (valores[0], valores[1])
    return precos
