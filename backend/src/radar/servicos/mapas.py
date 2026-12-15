"""Carrega os mapas baixados no schema `mapas`: converte no container e grava no PostGIS.

O original do IBGE manda quando está na pasta; senão entra a cópia do IPEA, e a fonte fica
registrada em `mapas.fontes` com o arquivo `IPEA: ...` (spec `2026-12-14-ipea-reserva-design.md`).
"""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy import Connection, Engine

from radar.adapters.mapas.carga import (
    COLUNA_CODIGO_MUNICIPIO,
    COLUNA_RENDA_MEDIA,
    NOMES_FONTES,
    PREFIXO_IPEA,
    LinhaRenda,
    carregar_comercio,
    carregar_enchente,
    carregar_enderecos,
    carregar_favelas,
    carregar_favelas_wkb,
    carregar_municipios,
    carregar_renda_setores,
    carregar_setores,
    ler_cnefe,
    ler_renda,
    ler_renda_completa,
    registrar_fonte,
    renda_municipios_pelos_setores,
)
from radar.adapters.mapas.conversao import (
    COMANDO_GDAL_PADRAO,
    CONVERSOES,
    Conversao,
    converter,
)
from radar.adapters.mapas.download import CNEFE_IPEA, FAVELAS_IPEA, RENDA_IPEA, SETORES_IPEA
from radar.adapters.mapas.ipea import ler_cnefe_ipea, ler_favelas_ipea, ler_renda_ipea

Conversor = Callable[[Path, Sequence[Conversao]], list[Path]]

CNEFE = "43_RS.zip"
RENDA_SETORES = "Agregados_por_setores_renda_responsavel_BR_20260508_csv.zip"
RENDA_MUNICIPIOS = "Agregados_por_municipios_renda_responsavel_BR_20260508_csv.zip"
CRESCIMENTO = "ibge_4709_crescimento.json"
OCASIONAL = "ibge_4711_uso_ocasional.json"
SETORES = "RS_setores_CD2022.gpkg"
FAVELAS = ("poligonos_FCUs_shp.zip", "FCUs_nao_setorizadas_shp_20260410.zip")
RENDA_APROXIMADA = "renda aproximada pelos setores"

CONVERSOES_POR_FONTE = {
    "enchente": ("enchente", "enchente_cobertura"),
    "comercio": ("comercio_pontos", "comercio_areas"),
}


class ArquivoDeMapaAusente(Exception):
    """Falta um arquivo baixado; a mensagem já é para o usuário."""


@dataclass(frozen=True)
class FonteCarregada:
    linhas: int
    # O arquivo de origem; `IPEA: ...` quando veio da cópia.
    arquivo: str


def _arquivo(pasta: Path, nome: str) -> Path:
    caminho = pasta / nome
    if not caminho.exists():
        raise ArquivoDeMapaAusente(f"falta {caminho}: rode `radar mapas baixar`.")
    return caminho


def _original_ou_copia(pasta: Path, originais: Sequence[str], copia: str) -> bool:
    """Verdadeiro se é para usar a cópia: o original manda quando está todo na pasta."""
    if all((pasta / o).exists() for o in originais):
        return False
    if (pasta / copia).exists():
        return True
    falta = next(pasta / o for o in originais if not (pasta / o).exists())
    raise ArquivoDeMapaAusente(f"falta {falta}: rode `radar mapas baixar`.")


def _da_copia(arquivo: str) -> str:
    return f"{PREFIXO_IPEA}{arquivo}"


def _converter(pasta: Path, nomes: Sequence[str], conversor: Conversor) -> list[Path]:
    conversoes = [c for c in CONVERSOES if c.nome in nomes]
    for conversao in conversoes:
        _arquivo(pasta, conversao.entrada)
    return conversor(pasta, conversoes)


def _renda_dos_setores(pasta: Path) -> tuple[Iterator[LinhaRenda], str]:
    if _original_ou_copia(pasta, [RENDA_SETORES], RENDA_IPEA):
        return ler_renda_ipea(pasta / RENDA_IPEA), _da_copia(RENDA_IPEA)
    return ler_renda_completa(pasta / RENDA_SETORES), RENDA_SETORES


def _municipios(conexao: Connection, pasta: Path) -> FonteCarregada:
    crescimento, ocasional = _arquivo(pasta, CRESCIMENTO), _arquivo(pasta, OCASIONAL)
    if (pasta / RENDA_MUNICIPIOS).exists():
        renda = ler_renda(pasta / RENDA_MUNICIPIOS, COLUNA_CODIGO_MUNICIPIO, COLUNA_RENDA_MEDIA)
        arquivo = CRESCIMENTO
    else:
        setores, origem = _renda_dos_setores(pasta)
        renda = renda_municipios_pelos_setores(setores)
        arquivo = f"{CRESCIMENTO}; {RENDA_APROXIMADA} ({origem})"
    return FonteCarregada(carregar_municipios(conexao, crescimento, ocasional, renda), arquivo)


def _carregar(conexao: Connection, pasta: Path, fonte: str, conversor: Conversor) -> FonteCarregada:
    """Carrega uma fonte, do original ou da cópia do IPEA."""
    if fonte == "municipios":
        return _municipios(conexao, pasta)
    if fonte == "renda":
        setores, origem = _renda_dos_setores(pasta)
        linhas = ((s.codigo, s.renda) for s in setores)
        return FonteCarregada(carregar_renda_setores(conexao, linhas), origem)
    if fonte == "enderecos":
        if _original_ou_copia(pasta, [CNEFE], CNEFE_IPEA):
            enderecos = carregar_enderecos(conexao, ler_cnefe_ipea(pasta / CNEFE_IPEA))
            return FonteCarregada(enderecos, _da_copia(CNEFE_IPEA))
        return FonteCarregada(carregar_enderecos(conexao, ler_cnefe(pasta / CNEFE)), CNEFE)
    if fonte == "setores":
        copia = _original_ou_copia(pasta, [SETORES], SETORES_IPEA)
        csvs = _converter(pasta, ["setores_ipea" if copia else "setores"], conversor)
        arquivo = _da_copia(SETORES_IPEA) if copia else SETORES
        return FonteCarregada(carregar_setores(conexao, csvs[0]), arquivo)
    if fonte == "favelas":
        if _original_ou_copia(pasta, FAVELAS, FAVELAS_IPEA):
            favelas = carregar_favelas_wkb(conexao, ler_favelas_ipea(pasta / FAVELAS_IPEA))
            return FonteCarregada(favelas, _da_copia(FAVELAS_IPEA))
        csvs = _converter(pasta, ["favelas", "favelas_nao_setorizadas"], conversor)
        return FonteCarregada(carregar_favelas(conexao, csvs), FAVELAS[0])
    csvs = _converter(pasta, CONVERSOES_POR_FONTE[fonte], conversor)
    origem = next(c.entrada for c in CONVERSOES if c.nome == CONVERSOES_POR_FONTE[fonte][0])
    if fonte == "enchente":
        manchas, _ = carregar_enchente(conexao, csvs[0], csvs[1])
        return FonteCarregada(manchas, origem)
    return FonteCarregada(carregar_comercio(conexao, csvs), origem)


ORDEM = ("municipios", "setores", "renda", "enderecos", "favelas", "enchente", "comercio")
assert set(ORDEM) == set(NOMES_FONTES)


def carregar_mapas(
    engine: Engine,
    pasta: Path,
    agora: datetime,
    comando: str = COMANDO_GDAL_PADRAO,
    so: Sequence[str] = (),
    converter: Conversor | None = None,
) -> dict[str, FonteCarregada]:
    """Carrega cada fonte na sua transação e registra a carga em `mapas.fontes`."""
    conversor = converter or (lambda p, c: _converter_no_container(p, c, comando))
    carregadas: dict[str, FonteCarregada] = {}
    for fonte in ORDEM:
        if so and fonte not in so:
            continue
        with engine.begin() as conexao:
            carregada = _carregar(conexao, pasta, fonte, conversor)
            registrar_fonte(conexao, fonte, carregada.arquivo, carregada.linhas, agora)
        carregadas[fonte] = carregada
    return carregadas


def _converter_no_container(
    pasta: Path, conversoes: Sequence[Conversao], comando: str
) -> list[Path]:
    return converter(pasta, comando, conversoes)
