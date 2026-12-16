"""Carrega os mapas baixados no schema `mapas`, estado por estado: converte no container e grava
no PostGIS.

Cada estado e cada fonte gravam na sua transação, e a carga de um estado só troca as linhas dele:
um estado que falha não apaga os outros (spec `2026-12-16-mapas-por-estado-design.md`). O
original do IBGE manda quando está na pasta; senão entra a cópia do IPEA, e a fonte fica
registrada em `mapas.fontes` com o arquivo `IPEA: ...` (spec `2026-12-14-ipea-reserva-design.md`).
"""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from sqlalchemy import Connection, Engine
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError

from radar.adapters.mapas.carga import (
    COLUNA_CODIGO_MUNICIPIO,
    COLUNA_RENDA_MEDIA,
    NOMES_FONTES,
    PREFIXO_IPEA,
    UF_ENCHENTE,
    LinhaRenda,
    carregar_comercio,
    carregar_enchente,
    carregar_favelas,
    carregar_favelas_wkb,
    carregar_municipios,
    carregar_renda_setores,
    carregar_setores,
    ler_renda,
    ler_renda_completa,
    registrar_fonte,
    renda_municipios_pelos_setores,
)
from radar.adapters.mapas.conversao import (
    COMANDO_GDAL_PADRAO,
    Conversao,
    ConversaoFalhou,
    conversoes_para,
    converter,
)
from radar.adapters.mapas.download import (
    FAVELAS_IPEA,
    RENDA_IPEA,
    arquivo_crescimento,
    arquivo_ocasional,
    arquivo_setores,
    setores_ipea,
)
from radar.adapters.mapas.ipea import ler_favelas_ipea, ler_renda_ipea

Conversor = Callable[[Path, Sequence[Conversao]], list[Path]]

RENDA_SETORES = "Agregados_por_setores_renda_responsavel_BR_20260508_csv.zip"
RENDA_MUNICIPIOS = "Agregados_por_municipios_renda_responsavel_BR_20260508_csv.zip"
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


@dataclass
class CargaMapas:
    """O que cada estado carregou e, para o estado que falhou, o motivo."""

    carregadas: dict[str, dict[str, FonteCarregada]] = field(default_factory=dict)
    # UF -> (fonte em que parou, erro).
    falhas: dict[str, tuple[str, Exception]] = field(default_factory=dict)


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


def _converter(pasta: Path, uf: str, nomes: Sequence[str], conversor: Conversor) -> list[Path]:
    conversoes = [c for c in conversoes_para(uf) if c.nome in nomes]
    for conversao in conversoes:
        _arquivo(pasta, conversao.entrada)
    return conversor(pasta, conversoes)


def _renda_dos_setores(pasta: Path, uf: str) -> tuple[Iterator[LinhaRenda], str]:
    if _original_ou_copia(pasta, [RENDA_SETORES], RENDA_IPEA):
        return ler_renda_ipea(pasta / RENDA_IPEA, uf), _da_copia(RENDA_IPEA)
    return ler_renda_completa(pasta / RENDA_SETORES), RENDA_SETORES


def _municipios(conexao: Connection, pasta: Path, uf: str) -> FonteCarregada:
    crescimento = _arquivo(pasta, arquivo_crescimento(uf))
    ocasional = _arquivo(pasta, arquivo_ocasional(uf))
    if (pasta / RENDA_MUNICIPIOS).exists():
        renda = ler_renda(pasta / RENDA_MUNICIPIOS, COLUNA_CODIGO_MUNICIPIO, COLUNA_RENDA_MEDIA)
        arquivo = crescimento.name
    else:
        setores, origem = _renda_dos_setores(pasta, uf)
        renda = renda_municipios_pelos_setores(setores)
        arquivo = f"{crescimento.name}; {RENDA_APROXIMADA} ({origem})"
    linhas = carregar_municipios(conexao, uf, crescimento, ocasional, renda)
    return FonteCarregada(linhas, arquivo)


def _carregar(
    conexao: Connection, pasta: Path, uf: str, fonte: str, conversor: Conversor
) -> FonteCarregada:
    """Carrega uma fonte do estado, do original ou da cópia do IPEA."""
    if fonte == "municipios":
        return _municipios(conexao, pasta, uf)
    if fonte == "renda":
        setores, origem = _renda_dos_setores(pasta, uf)
        linhas = ((s.codigo, s.renda) for s in setores)
        return FonteCarregada(carregar_renda_setores(conexao, uf, linhas), origem)
    if fonte == "setores":
        copia = _original_ou_copia(pasta, [arquivo_setores(uf)], setores_ipea(uf))
        csvs = _converter(pasta, uf, ["setores_ipea" if copia else "setores"], conversor)
        arquivo = _da_copia(setores_ipea(uf)) if copia else arquivo_setores(uf)
        return FonteCarregada(carregar_setores(conexao, uf, csvs[0]), arquivo)
    if fonte == "favelas":
        if _original_ou_copia(pasta, FAVELAS, FAVELAS_IPEA):
            favelas = carregar_favelas_wkb(conexao, uf, ler_favelas_ipea(pasta / FAVELAS_IPEA, uf))
            return FonteCarregada(favelas, _da_copia(FAVELAS_IPEA))
        csvs = _converter(pasta, uf, ["favelas", "favelas_nao_setorizadas"], conversor)
        return FonteCarregada(carregar_favelas(conexao, uf, csvs), FAVELAS[0])
    nomes = CONVERSOES_POR_FONTE[fonte]
    csvs = _converter(pasta, uf, nomes, conversor)
    origem = next(c.entrada for c in conversoes_para(uf) if c.nome == nomes[0])
    if fonte == "enchente":
        manchas, _ = carregar_enchente(conexao, csvs[0], csvs[1])
        return FonteCarregada(manchas, origem)
    return FonteCarregada(carregar_comercio(conexao, uf, csvs), origem)


# Os setores vêm antes da renda, das favelas e do comércio: esses só ficam dentro deles.
ORDEM = ("municipios", "setores", "renda", "favelas", "enchente", "comercio")
assert set(ORDEM) == set(NOMES_FONTES)


def _fontes_do_estado(uf: str, so: Sequence[str]) -> list[str]:
    return [f for f in ORDEM if (not so or f in so) and (f != "enchente" or uf == UF_ENCHENTE)]


def carregar_mapas(
    engine: Engine,
    pasta: Path,
    agora: datetime,
    ufs: Sequence[str],
    comando: str = COMANDO_GDAL_PADRAO,
    so: Sequence[str] = (),
    converter: Conversor | None = None,
) -> CargaMapas:
    """Carrega cada estado, fonte por fonte, cada uma na sua transação.

    Se uma fonte de um estado falha (arquivo que falta, conversão ou o banco recusa), o estado
    para ali,
    com o motivo em `falhas`, e a carga segue para o próximo estado. O que estava gravado do
    estado que falhou continua lá.
    """
    conversor = converter or (lambda p, c: _converter_no_container(p, c, comando))
    carga = CargaMapas()
    for uf in (u.upper() for u in ufs):
        carga.carregadas[uf] = {}
        for fonte in _fontes_do_estado(uf, so):
            try:
                with engine.begin() as conexao:
                    carregada = _carregar(conexao, pasta, uf, fonte, conversor)
                    registrar_fonte(conexao, fonte, uf, carregada.arquivo, carregada.linhas, agora)
            except (InterfaceError, OperationalError):
                # Banco fora do ar: nenhum estado carregaria; quem chamou avisa.
                raise
            except (ArquivoDeMapaAusente, ConversaoFalhou, DBAPIError) as erro:
                carga.falhas[uf] = (fonte, erro)
                break
            carga.carregadas[uf][fonte] = carregada
    return carga


def _converter_no_container(
    pasta: Path, conversoes: Sequence[Conversao], comando: str
) -> list[Path]:
    return converter(pasta, comando, conversoes)
