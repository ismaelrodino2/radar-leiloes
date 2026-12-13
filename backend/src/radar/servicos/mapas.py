"""Carrega os mapas baixados no schema `mapas`: converte no container e grava no PostGIS."""

from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path

from sqlalchemy import Connection, Engine

from radar.adapters.mapas.carga import (
    COLUNA_CODIGO_MUNICIPIO,
    COLUNA_CODIGO_SETOR,
    COLUNA_RENDA_MEDIA,
    NOMES_FONTES,
    carregar_comercio,
    carregar_enchente,
    carregar_enderecos,
    carregar_favelas,
    carregar_municipios,
    carregar_renda_setores,
    carregar_setores,
    ler_cnefe,
    ler_renda,
    registrar_fonte,
)
from radar.adapters.mapas.conversao import (
    COMANDO_GDAL_PADRAO,
    CONVERSOES,
    Conversao,
    converter,
)

Conversor = Callable[[Path, Sequence[Conversao]], list[Path]]

CNEFE = "43_RS.zip"
RENDA_SETORES = "Agregados_por_setores_renda_responsavel_BR_20260508_csv.zip"
RENDA_MUNICIPIOS = "Agregados_por_municipios_renda_responsavel_BR_20260508_csv.zip"
CRESCIMENTO = "ibge_4709_crescimento.json"
OCASIONAL = "ibge_4711_uso_ocasional.json"

# Ordem da carga: a mediana da renda dos setores precisa dos municípios e dos setores.
CONVERSOES_POR_FONTE = {
    "setores": ("setores",),
    "favelas": ("favelas", "favelas_nao_setorizadas"),
    "enchente": ("enchente", "enchente_cobertura"),
    "comercio": ("comercio_pontos", "comercio_areas"),
}


class ArquivoDeMapaAusente(Exception):
    """Falta um arquivo baixado; a mensagem já é para o usuário."""


def _arquivo(pasta: Path, nome: str) -> Path:
    caminho = pasta / nome
    if not caminho.exists():
        raise ArquivoDeMapaAusente(f"falta {caminho}: rode `radar mapas baixar`.")
    return caminho


def _converter(pasta: Path, fonte: str, conversor: Conversor) -> list[Path]:
    nomes = CONVERSOES_POR_FONTE[fonte]
    conversoes = [c for c in CONVERSOES if c.nome in nomes]
    for conversao in conversoes:
        _arquivo(pasta, conversao.entrada)
    return conversor(pasta, conversoes)


def _carregar(
    conexao: Connection, pasta: Path, fonte: str, conversor: Conversor
) -> tuple[int, str]:
    """Carrega uma fonte; devolve as linhas gravadas e o arquivo de origem."""
    if fonte == "municipios":
        renda = ler_renda(
            _arquivo(pasta, RENDA_MUNICIPIOS), COLUNA_CODIGO_MUNICIPIO, COLUNA_RENDA_MEDIA
        )
        crescimento, ocasional = _arquivo(pasta, CRESCIMENTO), _arquivo(pasta, OCASIONAL)
        return carregar_municipios(conexao, crescimento, ocasional, renda), CRESCIMENTO
    if fonte == "renda":
        linhas = ler_renda(_arquivo(pasta, RENDA_SETORES), COLUNA_CODIGO_SETOR, COLUNA_RENDA_MEDIA)
        return carregar_renda_setores(conexao, linhas), RENDA_SETORES
    if fonte == "enderecos":
        return carregar_enderecos(conexao, ler_cnefe(_arquivo(pasta, CNEFE))), CNEFE
    csvs = _converter(pasta, fonte, conversor)
    origem = next(c.entrada for c in CONVERSOES if c.nome == CONVERSOES_POR_FONTE[fonte][0])
    if fonte == "setores":
        return carregar_setores(conexao, csvs[0]), origem
    if fonte == "favelas":
        return carregar_favelas(conexao, csvs), origem
    if fonte == "enchente":
        manchas, _ = carregar_enchente(conexao, csvs[0], csvs[1])
        return manchas, origem
    return carregar_comercio(conexao, csvs), origem


ORDEM = ("municipios", "setores", "renda", "enderecos", "favelas", "enchente", "comercio")
assert set(ORDEM) == set(NOMES_FONTES)


def carregar_mapas(
    engine: Engine,
    pasta: Path,
    agora: datetime,
    comando: str = COMANDO_GDAL_PADRAO,
    so: Sequence[str] = (),
    converter: Conversor | None = None,
) -> dict[str, int]:
    """Carrega cada fonte na sua transação e registra a carga em `mapas.fontes`."""
    conversor = converter or (lambda p, c: _converter_no_container(p, c, comando))
    linhas: dict[str, int] = {}
    for fonte in ORDEM:
        if so and fonte not in so:
            continue
        with engine.begin() as conexao:
            gravadas, origem = _carregar(conexao, pasta, fonte, conversor)
            registrar_fonte(conexao, fonte, origem, gravadas, agora)
        linhas[fonte] = gravadas
    return linhas


def _converter_no_container(
    pasta: Path, conversoes: Sequence[Conversao], comando: str
) -> list[Path]:
    return converter(pasta, comando, conversoes)
